"""Loopback-only integration check. No user keys, USB, real device, or OS notification tests.

Run from anywhere with python3 -B test_air_path.py. Requires Playwright, Chromium
(/tmp/chromium by default), cryptography, PIL and libzbar.
"""
import ctypes
import hmac
import io
import ipaddress
import os
from pathlib import Path
import secrets
import select
import socket
import struct
import sys
import tempfile
import time
import wave

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
HOST = '127.0.0.1'


def scan_qr(image):
    from ctypes import c_char_p, c_int, c_uint, c_ulong, c_void_p
    from PIL import Image
    if sys.platform == 'win32':
        import zxingcpp
        result = zxingcpp.read_barcode(Image.open(io.BytesIO(image)).convert('L'))
        assert result is not None
        return result.text
    z = ctypes.CDLL('libzbar.so.0')

    def api(name, result, *args):
        fn = getattr(z, 'zbar_' + name)
        fn.argtypes = args
        fn.restype = result
        return fn

    handle = api('image_create', c_void_p)()
    scanner = api('image_scanner_create', c_void_p)()
    try:
        gray = Image.open(io.BytesIO(image)).convert('L')
        buf = gray.tobytes()
        api('image_set_size', None, c_void_p, c_uint, c_uint)(handle, *gray.size)
        api('image_set_format', None, c_void_p, c_ulong)(handle, int.from_bytes(b'Y800','little'))
        api('image_set_data', None, c_void_p, c_char_p, c_ulong, c_void_p)(handle, buf, len(buf), None)
        assert api('scan_image', c_int, c_void_p, c_void_p)(scanner, handle) > 0
        symbol = api('image_first_symbol', c_void_p, c_void_p)(handle)
        return api('symbol_get_data', c_char_p, c_void_p)(symbol).decode()
    finally:
        api('image_destroy', None, c_void_p)(handle)
        api('image_scanner_destroy', None, c_void_p)(scanner)


class Sender:
    def __init__(self, sock, secret, receiver_port):
        import air
        self.sock = sock
        self.sock.bind((HOST, 0))
        air.BOARD_PORT = self.sock.getsockname()[1]
        self.sock.connect((HOST, receiver_port))
        self.secret = secret
        self.nonce = None
        self.challenge = None
        self.seq = 0
        self.session = secrets.randbits(32)
        self.refresh = 0.

    def beacon(self, mode='live'):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        challenge = secrets.token_bytes(16)
        body = b'HSB1' + challenge
        key = secrets.token_bytes(32) if mode == 'corrupt' else self.secret
        self.sock.send(body + hmac.digest(key, body, 'sha256'))
        if mode != 'live':
            assert not select.select([self.sock], [], [], .2)[0], 'Invalid or idle beacon accepted'
            return
        assert select.select([self.sock], [], [], 1.5)[0], 'No handshake from UDP server'
        reply = self.sock.recv(1024)
        assert len(reply) == 68 and reply[:20] == b'HSR1' + challenge
        assert hmac.compare_digest(reply[36:], hmac.digest(self.secret, reply[:36], 'sha256'))
        if self.nonce is None:
            self.nonce = reply[20:36]
            self.challenge = challenge
            self.cipher = AESGCM(hmac.digest(self.secret, b'HSK1' + challenge + self.nonce, 'sha256')[:16])
        else:
            assert self.nonce == reply[20:36], 'PC nonce changed during a live session'
        self.refresh = time.monotonic() + .96

    def transmit(self, pcm, corrupt=False):
        start = time.monotonic()
        for n in range(len(pcm)//640):
            wait = start + n * .02 - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            if time.monotonic() >= self.refresh:
                self.beacon()
            seq = struct.pack('<I', self.seq)
            aad = b'HSA1' + self.challenge + seq
            hs04 = struct.pack('<4sIIIHH', b'HS04', self.session, self.seq,
                               1000 + 20*self.seq, 16000, 1) + pcm[n*640:(n+1)*640]
            packet = aad + self.cipher.encrypt(self.challenge[:8]+seq, hs04, aad)
            assert len(packet) == 700
            if corrupt:
                packet = packet[:-1] + bytes([packet[-1] ^ 1])
            self.sock.send(packet)
            self.seq += 1


def wait_text(page, selector, text):
    page.wait_for_function('([sel,txt])=>document.querySelector(sel)?.textContent.includes(txt)',
                           arg=[selector, text])


def run(link, pc, phone, sock):
    from playwright.sync_api import sync_playwright
    with wave.open(str(HERE/'pc'/'doorbell.wav'), 'rb') as w:
        assert (w.getnchannels(), w.getframerate(), w.getsampwidth()) == (1, 16000, 2)
        pcm = w.readframes(w.getnframes())
    key = secrets.token_bytes(32)
    sender = Sender(sock, key, link.air._socket.getsockname()[1])
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM','/tmp/chromium'),
                                    headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
        desktop = browser.new_page(viewport={'width':1360,'height':970}, device_scale_factor=1)
        mobile = browser.new_page(viewport={'width':393,'height':820}, device_scale_factor=1,
                                  is_mobile=True,has_touch=True)
        errors = []
        external = []
        usb = []
        for page in [desktop, mobile]:
            page.set_default_timeout(10000)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('console',lambda m: print('Console',m.type,m.text[:120]) if m.type == 'error' else None)
            page.on('request',lambda r: external.append(r.url.split(':')[0])
                    if not r.url.startswith((pc,phone,'blob:','data:')) else None)
        desktop.on('filechooser',lambda _:usb.append('file'))
        desktop.add_init_script("if(navigator.serial)navigator.serial.requestPort=()=>{throw Error('Unexpected USB request')}")
        try:
            desktop.goto(pc)
            desktop.wait_for_selector('#qr')
            assert scan_qr(desktop.locator('#qr').screenshot()) == phone
            print('Rendered QR decodes to phone URL.')
            mobile.goto(phone)
            wait_text(desktop, '#phoneState', 'Telefon qoşulub')
            desktop.click('#ping')
            mobile.wait_for_selector('#pingResult', state='visible')
            wait_text(mobile, '#pingResult', 'MQTT')
            wait_text(desktop, '#testResult', 'təsdiqlədi')
            assert not mobile.locator('#ack').count()
            print('MQTT ping and phone receipt passed before pairing.')
            pair = desktop.evaluate("""async key=>{
                const r=await fetch('pair',{method:'POST',headers:{'Content-Type':'application/json'},
                body:JSON.stringify({key})});return r.status;}""",key.hex())
            assert pair == 200 and link.air.status()['paired']
            desktop.reload()
            sender.beacon('idle')
            desktop.wait_for_selector('#wifi:enabled')
            desktop.click('#wifi')
            for i in range(80):
                if link.air.status()['active']:
                    break
                desktop.wait_for_timeout(50)
            assert link.air.status()['active'], 'Wi-Fi did not start'
            for option in ('#liveMode','#validationMode'):
                assert desktop.is_disabled(option)
            sender.beacon('corrupt')
            sender.beacon()
            prev = link.last
            sender.transmit(pcm, corrupt=True)
            desktop.wait_for_timeout(650)
            assert link.last == prev and mobile.locator('#ack').count() == 0
            assert 'Dinləyir' not in mobile.inner_text('#state')
            print('Invalid beacon rejected, no events from 160 corrupted GCM packets.')
            sender.transmit(pcm)
            wait_text(desktop, '#state', 'Canlı Wi-Fi')
            wait_text(mobile, '#state', 'Dinləyir')
            wait_text(mobile, '#alarm h1', 'Qapı zəngi çalır')
            wait_text(desktop, '#receipt', 'Telefon ekranında göstərildi')
            assert link.last != prev and link.last == link.seen
            assert link.queue[-1][1]['model_version']=='D0-243-BalansFon-live'
            print('Valid encrypted Wi-Fi audio, Balans+Fon doorbell, MQTT, phone render, and receipt passed.')
            mobile.click('#ack')
            desktop.click('#wifi')
            for i in range(80):
                if not link.air.status()['active']:
                    break
                desktop.wait_for_timeout(50)
            assert not link.air.status()['active']
            sender.beacon('idle')
            assert not (errors or external or usb), (errors,external,usb)
            print('Stop passed. No external requests or JS errors.')
        except BaseException:
            print('Server status:',link.air.status(),'page errors:',errors)
            for page,selectors in [(desktop,'#state,#phoneState,#hint,#testResult,#meta,#receipt,#alert'),
                                   (mobile,'#state,#alarm h1,#pingResult')]:
                print(page.locator(selectors).all_text_contents())
            raise
        finally:
            browser.close()


def main():
    with tempfile.TemporaryDirectory(prefix='hs-air-qa-') as tmp:
        os.environ.update(LOCALAPPDATA=tmp,HOME=tmp,USERPROFILE=tmp)
        import air, bridge
        for module in (air,bridge):
            module.PRIVATE.append(ipaddress.ip_network('127.0.0.0/8'))
        air.PORT = 0
        bridge.win_access.PHONE_PORTS = ()
        # Restrict the test receiver to loopback even when another LAN is active.
        from types import SimpleNamespace
        class LocalSocket(socket.socket):
            def bind(self, address):
                return super().bind((HOST, address[1]))
        air.socket = SimpleNamespace(**dict(vars(socket), socket=LocalSocket))
        link,lan,desk,pc,phone = bridge.start(HOST)
        try:
            assert not link.air.status()['paired']
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                run(link,pc,phone,sock)
        finally:
            for server in (desk,lan):
                server.shutdown()
                server.server_close()
            link.air.close()
            link.watch.close()
            link.bus.close()


if __name__ == '__main__':
    main()
