"""HomeSound Wi-Fi. Only the authenticated localhost desk may consume read().
Its private output is AES key (16 bytes) + encrypted HSA1 datagram (700).
Chrome verifies the GCM tag and the inner frame before using any samples.
"""
from collections import deque
import hmac
import ipaddress
import os
from pathlib import Path
import secrets
import socket
import tempfile
import threading
import time

PRIVATE = [ipaddress.ip_network(net) for net in
           ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')]
PORT, BOARD_PORT = 4210, 4211
MAX_AGE = 0.30


def _private(ip):
    return any(ipaddress.IPv4Address(ip) in network for network in PRIVATE)


def _default_keyfile():
    root = os.environ.get('LOCALAPPDATA') if os.name == 'nt' else None
    folder = Path(root) / 'HomeSoundWiFi' if root else Path.home() / '.homesound-wifi'
    return folder / 'pair.key'


def _write_key(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # mkstemp is owner-only on Unix and inherits the private user folder on Windows.
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


class Air:
    def __init__(self, ip, keyfile=None):
        if not _private(ip):
            raise ValueError('Yerli Wi-Fi ünvanı lazımdır.')
        self.ip = ip
        self._file = Path(keyfile) if keyfile is not None else _default_keyfile()
        self._condition = threading.Condition()
        self._running = False
        self._thread = self._socket = None
        try:
            with self._file.open('rb') as f:
                data = f.read(33)
            self._key = data if len(data) == 32 else None
        except FileNotFoundError:
            self._key = None
        self._generation = 0
        self._frames = deque(maxlen=16)
        self._recent = {}
        self._board, self._last = '', None
        self._unverified_at = self._route_at = float('-inf')
        self._reset()

    def _reset(self):
        self._generation += 1
        self._nonce = None
        self._frames.clear()
        self._session = None
        self._candidates = {}
        self._packets = self._sessions = self._discarded = 0
        self._seq = -1
        self._last_reply = None

    def set_key(self, key):
        if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
            raise ValueError('Cütləşdirmə açarı yanlışdır.')
        key = bytes(key)
        with self._condition:
            _write_key(self._file, key)
            self._change(key)

    def forget(self):
        with self._condition:
            self._file.unlink(missing_ok=True)
            self._change(None)

    def _change(self, key):
        self._key = key
        self._reset()
        self._recent.clear()
        self._board, self._last = '', None
        self._unverified_at = self._route_at = float('-inf')
        self._condition.notify_all()

    def reserve(self):
        """Reserve the broadcast port before starting the Windows access check."""
        with self._condition:
            if self._socket is not None:
                return self._socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                if os.name == 'nt':
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 131072)
                sock.settimeout(0.2)
                # Broadcast discovery needs a wildcard bind, even on multihomed PCs.
                sock.bind(('0.0.0.0', PORT))
            except OSError as exc:
                sock.close()
                raise OSError('UDP 4210 açılmadı. Əvvəlki HomeSound pəncərəsini bağla.') from exc
            self._socket = sock
            return sock

    def start(self):
        with self._condition:
            if self._running:
                return self
            sock = self.reserve()
            self._running = True
            self._thread = threading.Thread(target=self._run, args=(sock,),
                                            name='HomeSound-WiFi', daemon=True)
            self._thread.start()
            return self

    def close(self):
        with self._condition:
            self._running = False
            self._reset()
            sock, thread = self._socket, self._thread
            self._socket = self._thread = None
            self._condition.notify_all()
            if sock is not None:
                sock.close()
        if thread:
            thread.join(1)

    def begin(self):
        with self._condition:
            if not self._running:
                raise RuntimeError('Wi-Fi qəbuledicisi bağlıdır.')
            if self._key is None:
                raise RuntimeError('Əvvəlcə lövhəni USB ilə cütləşdir.')
            self._reset()
            self._nonce = secrets.token_bytes(16)
            self._condition.notify_all()

    def end(self):
        with self._condition:
            self._reset()
            self._condition.notify_all()

    def status(self):
        with self._condition:
            now = time.monotonic()
            age = -1 if self._last is None else int((now - self._last) * 1000)
            board = self._board if 0 <= age < 5000 else ''
            diagnosis = ''
            if not board:
                if now - self._route_at < 5:
                    diagnosis = 'route'
                elif now - self._unverified_at < 5:
                    diagnosis = 'unverified'
            return dict(paired=self._key is not None, active=self._nonce is not None,
                        board=board, diagnosis=diagnosis,
                        last_ms=age, packets=self._packets, session=self._sessions,
                        discarded=self._discarded)

    def read(self, timeout=1.0):
        end = time.monotonic() + timeout
        with self._condition:
            generation = self._generation
            while self._nonce is not None and self._generation == generation:
                now = time.monotonic()
                while self._frames:
                    timestamp, data = self._frames.popleft()
                    if now - timestamp <= MAX_AGE:
                        return data
                    self._discarded += 1
                if now >= end:
                    break
                self._condition.wait(end - now)
        return None

    def _run(self, sock):
        while self._socket is sock:
            try:
                packet, peer = sock.recvfrom(701)
                if peer[1] != BOARD_PORT or len(packet) not in (52, 700):
                    continue
                with self._condition:
                    if self._socket is not sock or not self._key:
                        continue
                    now = time.monotonic()
                    if len(packet) == 52 and packet[:4] == b'HSB1':
                        self._beacon(sock, packet, peer, now)
                    elif len(packet) == 700 and packet[:4] == b'HSA1' and self._nonce:
                        self._frame(packet, peer, now)
            except socket.timeout:
                continue
            except OSError:  # Includes a peer dropping off Wi-Fi mid-reply.
                if self._socket is not sock:
                    break
                time.sleep(0.01)

    def _beacon(self, sock, packet, peer, now):
        challenge = packet[4:20]
        if challenge in self._recent or not _private(peer[0]):
            return
        if not hmac.compare_digest(hmac.digest(self._key, packet[:20], 'sha256'), packet[20:]):
            self._unverified_at = now
            return
        # Ask the OS which local interface would actually reply. No probe is sent.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect(peer)
            if route.getsockname()[0] != self.ip:
                self._route_at = now
                return
        if len(self._recent) >= 4096:
            self._recent.pop(next(iter(self._recent)))
        self._recent[challenge] = None
        self._board, self._last = peer[0], now
        self._unverified_at = self._route_at = float('-inf')
        if self._nonce is None:
            return
        head = b'HSR1' + challenge + self._nonce
        sock.sendto(head + hmac.digest(self._key, head, 'sha256'), peer)
        self._last_reply = now
        self._candidates = {c: v for c, v in self._candidates.items() if now - v[0] < 5}
        if len(self._candidates) >= 8:
            self._candidates.pop(next(iter(self._candidates)))
        key = hmac.digest(self._key, b'HSK1' + head[4:], 'sha256')[:16]
        self._candidates[challenge] = (now, peer, key)

    def _frame(self, packet, peer, now):
        # A new challenge only starts a session when it appears in a frame.
        # Normal heartbeats keep using the original key, even after hours.
        if self._last_reply is None or now - self._last_reply > 4.5:
            return
        challenge = packet[4:20]
        seq = int.from_bytes(packet[20:24], 'little')
        if self._session is None or challenge != self._session[0]:
            candidate = self._candidates.get(challenge)
            if not candidate or candidate[1] != peer or now - candidate[0] >= 5:
                return
            self._candidates = {c: v for c, v in self._candidates.items() if v[0] > candidate[0]}
            self._session = (challenge, peer, candidate[2])
            self._sessions += 1
            self._seq = -1
            self._frames.clear()
        if self._session[1] != peer or seq <= self._seq:
            return
        self._seq = seq
        self._packets += 1
        self._discarded += int(len(self._frames) == self._frames.maxlen)
        self._frames.append((now, self._session[2] + packet))
        self._condition.notify()
