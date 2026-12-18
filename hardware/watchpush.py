"""Opt-in iPhone notifications via the fixed Bark REST endpoint."""
from contextlib import closing
import http.client
import json
import math
import re
from urllib.parse import urlsplit
import bark_net
import socket
import ssl
import threading
import time


_LABELS = ('', 'door_knock', 'doorbell', 'alarm', 'baby_cry')
_TITLES = ('', 'Qapı döyülür', 'Qapı zəngi çalır',
           'Siqnal səslənir', 'Körpə ağlayır')
_SHORT = ('', 'QAPI DÖYÜLÜR', 'QAPI ZƏNGİ', 'ALARM', 'KÖRPƏ AĞLAYIR')
# Keep a short queue age. Slow TLS gets one continuous request budget.
_TTL = 4.0
_LIVE_REQUEST = 10.0
_HEADERS = {'Accept': 'application/json', 'User-Agent': 'HomeSound/3.4.3'}
_MARKS = {
    'emoji': ('', '🚪', '🔔', '🚨', '👶'),
    'symbol': ('', '✊', '♫', '⏰', '☹'),
    'simple': ('', '', '', '', ''),
    'plain': ('', '', '', '', ''),
}
_FORMATS = tuple(_MARKS) + ('emoji_body', 'symbol_body')

def device_key(value):
    """Accept just a key or the official URL shown in Bark. Never visit that URL."""
    if type(value) is not str or len(value)>2048:
        raise ValueError()
    key = value.strip()
    if any(ord(c)<32 or ord(c)==127 for c in key) or chr(92) in key:
        raise ValueError()
    if '://' in key:
        u = urlsplit(key)
        if u.scheme != 'https' or u.netloc.lower() != 'api.day.app' or not u.path.startswith('/'):
            raise ValueError()
        key = u.path[1:].split('/', 1)[0]
    if not re.fullmatch(r'[a-zA-Z0-9_-]{8,128}', key) or re.fullmatch('hs-[0-9a-f]{32}', key):
        raise ValueError()
    return key


def _issue(error):
    # Never expose raw errors, bodies or subscription details.
    if isinstance(error, socket.gaierror):
        return 'BK-DNS'
    if isinstance(error, ssl.SSLCertVerificationError):
        return 'BK-CERT'
    if isinstance(error, ssl.SSLError):
        return 'BK-TLS'
    if isinstance(error, (TimeoutError, socket.timeout)):
        return 'BK-TIME'
    if isinstance(error, PermissionError):
        return 'BK-ACCESS'
    if isinstance(error, (OSError, http.client.RemoteDisconnected)):
        return 'BK-CONNECT'
    if isinstance(error, (http.client.HTTPException, ValueError)):
        return 'BK-REPLY'
    return 'BK-LOCAL'


def _validate(code, raw):
    # A relay acknowledgement does not attest to delivery to a watch.
    if code in (401,403,410):
        return 'BK-KEY'
    if code != 200:
        return 'BK-HTTP-' + str(code) if type(code) is int and 100 <= code <= 599 else 'BK-REPLY'
    if len(raw) > 8192:
        return 'BK-REPLY'
    try:
        obj = json.loads(raw)
    except (ValueError, RecursionError):
        return 'BK-REPLY'
    if type(obj) is not dict or type(obj.get('code')) is not int:
        return 'BK-REPLY'
    if obj['code'] == 200:
        return 'accepted'
    if obj['code'] == 429:
        return 'BK-HTTP-429'
    if obj['code'] in (401,403,410):
        return 'BK-KEY'
    return 'BK-REJECTED'


def valid_choices(choices):
    return (type(choices) is list and len(choices) == 4 and
            all(type(choice) is str and choice in _FORMATS for choice in choices))


def split_icon(kind, choice):
    """Choose one field. Never put a duplicate icon on both lines of a live alert."""
    icon = _MARKS[choice.removesuffix('_body')][kind]
    return ('', icon) if choice.endswith('_body') else (icon, '')


def notification(kind, choices):
    choice = choices[kind-1]
    head, foot = split_icon(kind, choice)
    name = _SHORT[kind] if choice == 'simple' else _TITLES[kind]
    return (head + ' ' + name).strip(), (foot + ' HomeSound').strip()


class WatchPush:
    """Each sound has a bounded queue. Network waits never stall local MQTT."""
    def __init__(self, curl_exe=None):
        self._exe = curl_exe
        self._cancel = threading.Event()
        self._cv = threading.Condition()
        self._workers = []
        self._busy = set()
        self._stagger_until = 0.
        self._last_send = None
        self._serial = 0
        self._closed = False
        self._key = None
        self._generation = 0
        self._choices = ('plain',) * 4
        self._pending = {}
        self._next = {}
        self._retry_after = 0.
        self._issue = ''
        self._submitted = False
        self._status, self._label = 'off', 0

    def status(self):
        with self._cv:
            state = dict(enabled=self._key is not None, status=self._status, label=self._label)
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
                        lastSend=dict(self._last_send) if self._last_send else None,
                        transport='Windows HTTPS' if self._exe else 'Python HTTPS',
                        serverWait=max(0, math.ceil(self._retry_after-now)),
                        titles=[''] + [title for title, _ in alerts],
                        texts=[''] + [text for _, text in alerts],
                        marks=[''] + [head for head, _ in icons],
                        bodyMarks=[''] + [foot for _, foot in icons])

    def _reset(self, key=None):
        self._cancel.set()
        self._cancel = threading.Event()
        self._generation += 1
        self._last_send = None
        self._issue, self._submitted = '', False
        self._key = key
        self._pending.clear()
        self._status, self._label = ('ready' if key else 'off'), 0
        self._cv.notify_all()

    def _current(self, generation):
        return not self._closed and generation == self._generation and bool(self._key)

    def enable(self, key):
        key = device_key(key)
        with self._cv:
            if self._closed:
                raise ValueError('Sessiya bağlanıb.')
            if not self._workers:
                # One bounded slot per target sound.
                for slot in range(1,5):
                    worker = threading.Thread(target=self._run, args=(slot,),
                                              name=f'watchpush-{slot}', daemon=True)
                    worker.start()
                    self._workers.append(worker)
            if key != self._key:
                self._reset(key)

    def disable(self):
        with self._cv:
            self._reset()

    def close(self):
        with self._cv:
            self._closed = True
            self._reset()
        end = time.monotonic()+.3
        for worker in self._workers:
            worker.join(timeout=max(0, end-time.monotonic()))

    def send(self, event):
        # A connection check, a WAV preview or arbitrary text must never be relayed.
        if (type(event) is not dict or event.get('test', False) is not False
                or 'type' in event or event.get('live', True) is not True):
            return False
        kind = event.get('label_id')
        if (type(kind) is not int or not 1 <= kind <= 4
                or event.get('label') != _LABELS[kind]):
            return False
        with self._cv:
            if not self._key or self._closed:
                return False
            now = time.monotonic()
            if now < max(self._next.get(kind, 0.), self._retry_after):
                self._status, self._label = 'limited', kind
                return False
            self._next[kind] = now + 5
            title, text = notification(kind, self._choices)
            text += ' · ' + time.strftime('%H:%M:%S')
            self._serial += 1
            self._pending[kind] = (now, now + _TTL, self._serial, text, title)
            self._status, self._label = 'queued', kind
            self._cv.notify_all()
            return True

    def _available(self, kind):
        return bool(self._pending) and next(iter(self._pending)) == kind

    def _run(self, kind):
        while True:
            with self._cv:
                self._cv.wait_for(lambda: self._closed or self._available(kind))
                if self._closed:
                    return
                # Nearby events normally leave in order. A slow connection
                # cannot hold up another class for more than 150 ms.
                wait = self._stagger_until-time.monotonic()
                if kind and any(self._busy) and wait > 0:
                    self._cv.wait(timeout=wait)
                    continue
                generation = self._generation
                started, expiry, ticket, text, title = self._pending.pop(kind)
                self._busy.add(kind)
                if kind:
                    self._stagger_until=time.monotonic()+.15
                self._cv.notify_all()
            try:
                if time.monotonic() >= expiry:
                    result, submitted = 'expired', False
                else:
                    result, submitted = self._post(generation, title, started + _LIVE_REQUEST, text)
            except Exception:
                result, submitted = 'BK-LOCAL', True
            outcome = 'limited' if result == 'BK-HTTP-429' else result
            if outcome.startswith('BK-'):
                outcome = 'failed'
            with self._cv:
                self._busy.discard(kind)
                self._cv.notify_all()
                if generation != self._generation:
                    continue
                if outcome == 'limited':
                    self._retry_after = time.monotonic() + 60
                    self._pending.clear()
                if ticket != self._serial and outcome != 'limited':
                    continue
                self._status, self._label = outcome, kind
                self._issue, self._submitted = result, submitted
                stage = outcome
                if outcome == 'failed':
                    if result.startswith('BK-HTTP-') or result in ('BK-KEY','BK-REJECTED'):
                        stage = 'rejected'
                    else:
                        stage = 'uncertain' if submitted else 'no_upload'
                self._last_send = dict(stage=stage, time=time.strftime('%H:%M:%S'),
                                       label=kind, issue=result if result.startswith('BK-') else '',
                                       ms=round(1000*(time.monotonic()-started)))

    def _post(self, generation, title, deadline, text):
        with self._cv:
            remaining = deadline - time.monotonic()
            if remaining < .1 or not self._current(generation):
                return 'expired', False
            if time.monotonic() < self._retry_after:
                return 'limited', False
            cancel = self._cancel
            body = json.dumps(dict(device_key=self._key, title=title, body=text,
                                   level='active', group='HomeSound'),
                              ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        if self._exe:
            code, raw, submitted, err = bark_net.exchange(self._exe, body, remaining, cancel)
            if not err:
                return _validate(code, raw), submitted
            if err != 'BK-LOCAL' or submitted:
                return err, submitted

        # Use standard HTTPS if the Windows binary was unavailable. Never
        # replay a message after an upload or an ambiguous acknowledgement.
        submitted = False
        try:
            remaining = deadline - time.monotonic()
            if remaining < .1 or cancel.is_set():
                return 'expired', False
            with closing(http.client.HTTPSConnection('api.day.app', timeout=min(8, remaining),
                                                     context=ssl.create_default_context())) as conn:
                conn.connect()
                with self._cv:
                    remaining = deadline - time.monotonic()
                    if remaining < .1 or not self._current(generation):
                        return 'expired', False
                    if time.monotonic() < self._retry_after:
                        return 'limited', False
                conn.sock.settimeout(remaining)
                submitted = True
                conn.request('POST', '/push', body=body,
                             headers={**_HEADERS, 'Content-Type':'application/json; charset=utf-8'})
                res = conn.getresponse()
                return _validate(res.status, res.read(8193) if res.status==200 else b''), True
        except Exception as exc:
            return _issue(exc), submitted
