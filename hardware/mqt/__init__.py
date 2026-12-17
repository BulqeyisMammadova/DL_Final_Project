"""HomeSound's private MQTT 3.1.1 transport.

Only two clean-session roles, one exact topic, QoS 0, no retained messages,
no offline queue or will. This is not a general MQTT server. The browser
and iPhone never connect to the broker. Each process gets a new secret.
"""
import hmac
import json
import secrets
import socket
import socketserver
import struct
import threading

_HOST = '127.0.0.1'
_TOPIC = b'homesound/events'
_LIMIT = 4096


def _field(value):
    return struct.pack('!H', len(value)) + value


_PREFIX = _field(_TOPIC)
_SUB = _PREFIX + b'\x00'


def _read(sock, n):
    out = bytearray()
    while len(out) < n:
        chunk = sock.recv(n - len(out))
        if not chunk:
            raise EOFError
        out.extend(chunk)
    return bytes(out)


def _frame(sock):
    # Two bytes suffice for the bounded MQTT remaining length.
    tag, size = _read(sock, 2)
    if size & 128:
        extra = _read(sock, 1)[0]
        if not 0 < extra < 128:
            raise ValueError('Bad remaining length')
        size = (size & 127) + (extra << 7)
    if size > _LIMIT:
        raise ValueError('Oversized MQTT packet')
    return tag, _read(sock, size)


def _send(sock, tag, payload=b''):
    size = len(payload)
    if size > _LIMIT:
        raise ValueError('MQTT paketi çox böyükdür.')
    head = bytes((tag, size)) if size < 128 else bytes((tag, size % 128 + 128, size // 128))
    sock.sendall(head + payload)


def _drop(sock):
    if sock is None:
        return
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    sock.close()


def _split(data):
    if len(data) < 2:
        raise ValueError
    n = int.from_bytes(data[:2], 'big') + 2
    if n > len(data):
        raise ValueError
    return data[2:n], data[n:]


class _Peer(socketserver.BaseRequestHandler):
    def handle(self):
        s, broker = self.request, self.server
        role = None
        try:
            s.settimeout(2)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            tag, body = _frame(s)
            if tag != 0x10 or body[:8] != b'\x00\x04MQTT\x04\xc2':
                if tag == 0x10:
                    _send(s, 0x20, b'\0\x05')
                return
            # CONNECT v4, username+password, clean session, no will.
            keepalive = int.from_bytes(body[8:10], 'big')
            client, tail = _split(body[10:])
            role, tail = _split(tail)
            password, tail = _split(tail)
            if (not client or len(client) > 64 or tail or
                    role not in (b'pub', b'sub') or
                    not hmac.compare_digest(password, broker.secret)):
                _send(s, 0x20, b'\0\x05')
                return
            with broker.lock:
                if role in broker.peers or broker.stopping:
                    _send(s, 0x20, b'\0\x05')
                    return
                broker.peers[role] = s
            s.settimeout(1.5 * keepalive if keepalive else None)
            _send(s, 0x20, b'\0\0')
            while True:
                tag, body = _frame(s)
                if tag == 0xC0 and not body:
                    with broker.lock:
                        _send(s, 0xD0)
                elif tag == 0x82 and role == b'sub' and len(body) > 2 and body[:2] != b'\0\0':
                    match = body[2:] == _SUB
                    with broker.lock:
                        if match:
                            broker.subscribed = True
                        _send(s, 0x90, body[:2] + (b'\0' if match else b'\x80'))
                elif tag == 0x30 and role == b'pub' and body.startswith(_PREFIX):
                    with broker.lock:
                        if broker.subscribed:
                            _send(broker.peers[b'sub'], 0x30, body)
                else:
                    # Includes DISCONNECT and all unsupported flags.
                    return
        except (OSError, EOFError, ValueError):
            return
        finally:
            with broker.lock:
                if broker.peers.get(role) is s:
                    del broker.peers[role]
                    if role == b'sub':
                        broker.subscribed = False


class _Broker(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self):
        self.secret = secrets.token_hex(32).encode('ascii')
        self.lock = threading.RLock()
        self.subscribed = self.stopping = False
        self.peers = {}
        self.slots = threading.BoundedSemaphore(4)
        super().__init__((_HOST, 0), _Peer)
        self.worker = threading.Thread(
            target=self.serve_forever, args=(0.08,), name='MQTT-broker', daemon=True)
        self.worker.start()

    def verify_request(self, request, client_address):
        return (client_address[0] == _HOST and not self.stopping
                and self.slots.acquire(blocking=False))

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def close(self):
        self.stopping = True
        self.shutdown()
        self.server_close()
        with self.lock:
            peers = list(self.peers.values())
        for peer in peers:
            _drop(peer)
        self.worker.join(1)


def _connect(broker, role):
    s = socket.create_connection(broker.server_address, timeout=1.5)
    try:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        _send(s, 0x10, b'\x00\x04MQTT\x04\xc2\0\0'
              + _field(b'HomeSound' + role) + _field(role) + _field(broker.secret))
        if _frame(s) != (0x20, b'\0\0'):
            raise ConnectionError('MQTT qoşulmadı.')
        if role == b'sub':
            _send(s, 0x82, b'\0\1' + _SUB)
            if _frame(s) != (0x90, b'\0\1\0'):
                raise ConnectionError('MQTT abunəliyi alınmadı.')
            s.settimeout(None)
        return s
    except BaseException:
        _drop(s)
        raise


class Bus:
    """Call start() once. publish() sends without waiting for the callback."""

    def __init__(self, callback):
        self._callback = callback
        self._broker = self._publisher = self._subscriber = self._reader = None
        self._write = threading.Lock()
        self._stopped = threading.Event()
        self.port = 0

    @property
    def ready(self):
        broker = self._broker
        if self._stopped.is_set() or broker is None or self._reader is None:
            return False
        with broker.lock:
            return (self._reader.is_alive() and not broker.stopping and
                    broker.subscribed and b'pub' in broker.peers)

    def start(self):
        if self._broker is not None or self._stopped.is_set():
            raise RuntimeError('Yeni MQTT sessiyası lazımdır.')
        try:
            self._broker = _Broker()
            self.port = self._broker.server_address[1]
            self._subscriber = _connect(self._broker, b'sub')
            self._publisher = _connect(self._broker, b'pub')
            self._reader = threading.Thread(target=self._receive, name='MQTT-sub', daemon=True)
            self._reader.start()
            if not self.ready:
                raise ConnectionError('MQTT hazır deyil.')
        except BaseException:
            self.close()
            raise
        return self

    def _receive(self):
        try:
            while not self._stopped.is_set():
                tag, body = _frame(self._subscriber)
                if tag != 0x30 or not body.startswith(_PREFIX):
                    return
                event = json.loads(body[len(_PREFIX):].decode('utf-8'))
                if isinstance(event, dict) and not self._stopped.is_set():
                    self._callback(event)
        except (OSError, EOFError, ValueError):
            return
        finally:
            self._stopped.set()

    def publish(self, event):
        if not isinstance(event, dict):
            raise TypeError('MQTT hadisəsi obyekt olmalıdır.')
        data = json.dumps(event, ensure_ascii=False, allow_nan=False,
                          separators=(',', ':')).encode('utf-8')
        with self._write:
            if not self.ready:
                raise ConnectionError('MQTT hazır deyil.')
            try:
                _send(self._publisher, 0x30, _PREFIX + data)
            except OSError:
                self._stopped.set()
                raise

    def close(self):
        self._stopped.set()
        with self._write:
            _drop(self._publisher)
            _drop(self._subscriber)
        if self._broker is not None:
            self._broker.close()
        if self._reader is not None and self._reader is not threading.current_thread():
            self._reader.join(1)
