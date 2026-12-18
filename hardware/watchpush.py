"""Opt-in iPhone relay. bridge.py stores the subscription name outside the project."""
from contextlib import closing
import http.client
import json
import math
import re
import socket
import ssl
import threading
import time


_LABELS = ('', 'door_knock', 'doorbell', 'alarm', 'baby_cry')
_TITLES = ('SINAQ · HomeSound', 'Qapı döyülür', 'Qapı zəngi çalır',
           'Siqnal səslənir', 'Körpə ağlayır')
_SHORT = ('', 'QAPI DÖYÜLÜR', 'QAPI ZƏNGİ', 'ALARM', 'KÖRPƏ AĞLAYIR')
_TTL = 4.0
_TEST_TTL = 11.0
_HEADERS = {'Accept': 'application/json', 'User-Agent': 'HomeSound/3.2'}
_MARKS = {
    'emoji': ('', '🚪', '🔔', '🚨', '👶'),
    'symbol': ('', '✊', '♫', '⏰', '☹'),
    'simple': ('', '', '', '', ''),
    'plain': ('', '', '', '', ''),
}
_FORMATS = tuple(_MARKS) + ('emoji_body', 'symbol_body')
_ORDER = (2, 1, 3, 4)
_PROBE = ' '.join(_MARKS['symbol'][i] for i in _ORDER)


def _issue(error):
    # Never expose raw errors, bodies or subscription details.
    if isinstance(error, socket.gaierror):
        return 'NT-DNS'
    if isinstance(error, ssl.SSLCertVerificationError):
        return 'NT-CERT'
    if isinstance(error, ssl.SSLError):
        return 'NT-TLS'
    if isinstance(error, (TimeoutError, socket.timeout)):
        return 'NT-TIME'
    if isinstance(error, PermissionError):
        return 'NT-ACCESS'
    if isinstance(error, (OSError, http.client.RemoteDisconnected)):
        return 'NT-CONNECT'
    if isinstance(error, (http.client.HTTPException, ValueError)):
        return 'NT-REPLY'
    return 'NT-LOCAL'


def _response(response, topic=None):
    code = response.status
    if code != 200:
        if type(code) is int and 100 <= code <= 599:
            return 'NT-HTTP-' + str(code)
        return 'NT-REPLY'
    raw = response.read(8193)
    if len(raw) > 8192:
        return 'NT-REPLY'
    obj = json.loads(raw)
    if isinstance(obj, dict):
        if topic is None and obj.get('healthy') is True:
            return 'ok'
        if topic and obj.get('topic') == topic and obj.get('event') == 'message':
            return 'accepted'
    return 'NT-REPLY'


def valid_choices(choices):
    return (type(choices) is list and len(choices) == 4 and
            all(type(choice) is str and choice in _FORMATS for choice in choices))


def split_icon(kind, choice):
    """Choose one field. Never put a duplicate icon on both lines of a live alert."""
    icon = _MARKS[choice.removesuffix('_body')][kind]
    return ('', icon) if choice.endswith('_body') else (icon, '')


def notification(kind, choices, sample=0, probe=False):
    """Only the explicit display test repeats its symbols in both fields."""
    if probe:
        return 'SINAQ ' + _PROBE, 'TEST ' + _PROBE
    if kind or sample:
        label = kind or sample
        choice = choices[label-1]
        head, foot = split_icon(label, choice)
        name = _SHORT[label] if choice == 'simple' else _TITLES[label]
        if not kind:
            name = 'SINAQ · ' + name
        return (head + ' ' + name).strip(), (foot + ' HomeSound').strip()
    if all(choice in ('simple', 'plain') for choice in choices):
        return notification(0, choices, sample=2)
    pairs = [split_icon(i, choices[i-1]) for i in _ORDER]
    head = ' '.join(a for a, _ in pairs if a)
    foot = ' '.join(b for _, b in pairs if b)
    return ('SINAQ · ' + head if head else _TITLES[0]), (foot + ' HomeSound').strip()


def heading(kind, style, sample=0):
    return notification(kind, [style]*4, sample)[0]


class WatchPush:
    """One worker, at most one pending item per sound. Never block the MQTT loop."""
    def __init__(self):
        self._cv = threading.Condition()
        self._worker = None
        self._closed = False
        self._topic = None
        self._generation = 0
        self._choices = ('emoji',) * 4
        self._pending = {}
        self._next = {}
        self._retry_after = 0.
        self._check_after = 0.
        self._checking = False
        self._health = ''
        self._issue = ''
        self._submitted = False
        self._status, self._label = 'off', 0

    def status(self):
        with self._cv:
            state = dict(enabled=self._topic is not None, status=self._status, label=self._label)
            if self._status == 'failed':
                state.update(issue=self._issue, submitted=self._submitted)
            return state

    def set_style(self, style):
        self.set_choices([style] * 4)

    def set_choices(self, choices):
        if not valid_choices(choices):
            raise ValueError('Yanlış işarə seçimi.')
        with self._cv:
            self._choices = tuple(choices)

    def layout(self):
        with self._cv:
            choices = list(self._choices)
            style = choices[0] if len(set(choices)) == 1 else 'mixed'
            icons = [split_icon(i, item) for i, item in enumerate(choices, 1)]
            alerts = [notification(i, choices) for i in range(1, 5)]
            now = time.monotonic()
            return dict(style=style, choices=choices,
                        health=self._health, checking=self._checking,
                        checkWait=max(0, math.ceil(self._check_after-now)),
                        serverWait=max(0, math.ceil(self._retry_after-now)),
                        testWait=max(0, math.ceil(max(self._next.get(0, 0.), self._retry_after)-now)),
                        titles=[''] + [title for title, _ in alerts],
                        texts=[''] + [text for _, text in alerts],
                        marks=[''] + [head for head, _ in icons],
                        bodyMarks=[''] + [foot for _, foot in icons])

    def _reset(self, topic=None):
        self._generation += 1
        self._health, self._issue, self._submitted = '', '', False
        self._topic = topic
        self._pending.clear()
        self._status, self._label = ('ready' if topic else 'off'), 0
        self._cv.notify_all()

    def enable(self, topic):
        if type(topic) is not str or not re.fullmatch(r'hs-[a-f0-9]{32}', topic):
            raise ValueError('Yanlış kanal adı.')
        with self._cv:
            if self._closed:
                raise ValueError('Sessiya bağlanıb.')
            if not self._worker:
                self._worker = threading.Thread(target=self._run, name='watchpush', daemon=True)
                self._worker.start()
            if topic != self._topic:
                self._reset(topic)

    def disable(self):
        with self._cv:
            self._reset()

    def close(self):
        with self._cv:
            self._closed = True
            self._reset()
        if self._worker:
            self._worker.join(timeout=.3)

    def test(self, sample=0):
        # All icon tests share a cooldown separate from actual events.
        if type(sample) is not int or not 0 <= sample <= 4:
            raise ValueError('Yanlış sınaq növü.')
        return self._enqueue(0, sample)

    def probe(self):
        return self._enqueue(0, probe=True)

    def check_server(self):
        """Manual reachability check without a topic, message or notification."""
        with self._cv:
            if not self._topic or self._closed:
                raise ValueError()
            now = time.monotonic()
            if self._checking or now < max(self._check_after, self._retry_after):
                return False
            self._checking, self._health = True, ''
            self._check_after = now + 10
            threading.Thread(target=self._check_server, args=(self._generation,),
                             name='ntfy-health', daemon=True).start()
            return True

    def _check_server(self, generation):
        result = 'NT-LOCAL'
        try:
            with closing(http.client.HTTPSConnection('ntfy.sh', timeout=6,
                                                     context=ssl.create_default_context())) as conn:
                conn.connect()
                with self._cv:
                    if generation != self._generation:
                        return
                conn.request('GET', '/v1/health', headers=dict(_HEADERS))
                result = _response(conn.getresponse())
        except Exception as exc:
            result = _issue(exc)
        finally:
            with self._cv:
                self._checking = False
                if generation == self._generation:
                    self._health = result
                    if result == 'NT-HTTP-429':
                        self._retry_after = max(self._retry_after, time.monotonic() + 60)

    def send(self, event):
        # A connection check, a WAV preview or arbitrary text must never be relayed.
        if (type(event) is not dict or event.get('test', False) is not False
                or 'type' in event or event.get('live', True) is not True):
            return False
        kind = event.get('label_id')
        if (type(kind) is not int or not 1 <= kind <= 4
                or event.get('label') != _LABELS[kind]):
            return False
        return self._enqueue(kind)

    def _enqueue(self, kind, sample=0, probe=False):
        with self._cv:
            if not self._topic:
                return False
            now = time.monotonic()
            if now < max(self._next.get(kind, 0.), self._retry_after):
                self._status, self._label = 'limited', kind
                return False
            self._next[kind] = now + (5 if kind else 15)
            title, text = notification(kind, self._choices, sample, probe)
            if not probe:
                text += ' · ' + time.strftime('%H:%M:%S')
            self._pending[kind] = (now + (_TTL if kind else _TEST_TTL), text, title)
            self._status, self._label = 'queued', kind
            self._cv.notify()
            return True

    def _run(self):
        while True:
            with self._cv:
                self._cv.wait_for(lambda: self._pending or self._closed)
                if self._closed:
                    return
                generation = self._generation
                # Live events take precedence over the optional connection test.
                kind = next((k for k in self._pending if k), 0)
                deadline, text, title = self._pending.pop(kind)
            try:
                result, submitted = self._post(generation, title, deadline, text, kind == 0)
            except Exception:
                result, submitted = 'NT-LOCAL', True
            outcome = 'limited' if result == 'NT-HTTP-429' else result
            if outcome.startswith('NT-'):
                outcome = 'failed'
            with self._cv:
                if generation != self._generation:
                    continue
                if outcome == 'limited':
                    self._retry_after = time.monotonic() + 60
                    self._pending.clear()
                if not self._pending:
                    self._status, self._label = outcome, kind
                    self._issue, self._submitted = result, submitted

    def _post(self, generation, title, deadline, text, manual):
        # Only a manual test can retry a transient failure before a single POST.
        # A missing acknowledgement must never trigger a duplicate notification.
        for attempt in range(2):
            submitted = False
            with self._cv:
                remaining = deadline - time.monotonic()
                if generation != self._generation or remaining <= 0:
                    return 'expired', False
                if time.monotonic() < self._retry_after:
                    return 'limited', False
            try:
                ctx = ssl.create_default_context()
                conn = http.client.HTTPSConnection('ntfy.sh', timeout=min(5 if manual else 3, remaining),
                                                   context=ctx)
                try:
                    conn.connect()
                    with self._cv:
                        remaining = deadline - time.monotonic()
                        if generation != self._generation or remaining <= 0:
                            return 'expired', False
                        if time.monotonic() < self._retry_after:
                            return 'limited', False
                        topic = self._topic
                    body = json.dumps(dict(topic=topic, title=title, priority=4,
                                           message=text), ensure_ascii=False).encode('utf-8')
                    conn.sock.settimeout(min(6 if manual else 3, remaining))
                    submitted = True
                    conn.request('POST', '/', body=body,
                                 headers={**_HEADERS, 'Content-Type': 'application/json', 'Cache': 'no'})
                    return _response(conn.getresponse(), topic), True
                finally:
                    conn.close()
            except Exception as exc:
                issue = _issue(exc)
                if (submitted or attempt or not manual or issue not in ('NT-DNS', 'NT-TIME', 'NT-CONNECT')
                        or time.monotonic() + .35 >= deadline):
                    return issue, submitted
                with self._cv:
                    self._cv.wait_for(lambda: generation != self._generation or bool(self._pending), .25)
                    if self._pending or generation != self._generation:
                        return 'expired', False
