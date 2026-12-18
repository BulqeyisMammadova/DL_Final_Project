"""HomeSound · PC-only Balans+Fon D0 + loopback MQTT + private Wi-Fi receiver."""
import argparse
import collections
import datetime as dt
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from mqt import Bus
from instance import Instance
import win_access
from air import Air, _default_keyfile, _write_key
from watchpush import WatchPush, valid_choices, device_key
from bark_net import system_curl
from bark_vault import Vault, VaultError
from qrencoder import QRCode, QRErrorCorrectLevel

BARK_STORE='https://apps.apple.com/az/app/bark-custom-notifications/id1403753865'
class WatchError(ValueError):
    """Only safe, fixed user messages may go to the UI."""


HOME=Path(__file__).resolve().parent
PRIVATE=[ipaddress.ip_network(i) for i in ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8')]
NAMES=('other','door_knock','doorbell','alarm','baby_cry')
# Winning-class floors, checked again on the PC before MQTT and rounding.
PROFILES={
    'validation': ((0,.50,.60,.85,0), 'D0-243-BalansFon-validation'),
    'live': ((0,.50,.90,.85,.90), 'D0-243-BalansFon-live'),
}
TYPES={'.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8','.html':'text/html; charset=utf-8','.woff':'font/woff','.woff2':'font/woff2','.webp':'image/webp','.png':'image/png','.svg':'image/svg+xml'}
FLOW_CSP="default-src 'none';connect-src 'self';img-src 'self';script-src 'self';style-src 'self';font-src 'self';base-uri 'none';form-action 'none';frame-ancestors 'none'"

def confirmed_knock(evidence):
    """Check the browser's local timing summary before creating an MQTT event."""
    if type(evidence) is not dict or set(evidence) != {'hits', 'spanMs', 'maxGapMs', 'supportMs'}:
        return False
    if any(type(value) is not int for value in evidence.values()):
        return False
    gaps = evidence['hits'] - 1
    span, longest, support = evidence['spanMs'], evidence['maxGapMs'], evidence['supportMs']
    # One gap must actually equal the reported maximum. All others are >=150 ms.
    return (gaps >= 2 and 150 <= longest <= 1500 and span <= 2500
            and longest + (gaps - 1) * 150 <= span <= gaps * longest
            and 480 <= support <= 1440)


def local(ip):
    try: return any(ipaddress.IPv4Address(ip) in n for n in PRIVATE)
    except ValueError: return False

def addresses():
    values=[]
    if os.name=='nt':
        try:
            ps=Path(os.environ['SystemRoot'])/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
            script=("$a=Get-NetIPConfiguration -ErrorAction SilentlyContinue | "
                    "Where-Object {$_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up'}; "
                    "$a | Sort-Object { if ($_.InterfaceAlias -match 'Wi-Fi|Wireless|WLAN') {0} else {1} } | "
                    "ForEach-Object {$_.IPv4Address.IPAddress}")
            values.extend(subprocess.check_output([str(ps),'-NoProfile','-NonInteractive','-Command',script],
                            stderr=subprocess.DEVNULL,timeout=7).decode('ascii','ignore').split())
        except (KeyError, OSError, subprocess.SubprocessError):pass
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            # Only ask Windows which source address it would choose. No datagram is sent.
            s.connect(('192.0.2.1',9));values.append(s.getsockname()[0])
    except OSError:pass
    try:values.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:pass
    valid=[]
    for ip in dict.fromkeys(v for v in values if local(v)):
        try:
            with socket.socket() as check:check.bind((ip,0))
            valid.append(ip)
        except OSError:pass
    return valid

def qrsvg(text):
    q=QRCode(None,QRErrorCorrectLevel.M);q.addData(text);q.make()
    width=len(q.modules)+8
    path=''.join(f'M{x+4} {y+4}h1v1h-1z' for y,row in enumerate(q.modules) for x,on in enumerate(row) if on)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {width}" width="{width*6}" height="{width*6}" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="white"/><path fill="#082535" d="{path}"/></svg>').encode()

def compact(d):
    return json.dumps(d,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')

class Link:
    def __init__(self, curl_exe=None):
        self.lock=threading.Lock()
        self.queue=collections.deque(maxlen=40)
        self.usb=self.phone=-100.
        self.cooldowns={}
        self.cursor=time.time_ns()//1_000_000
        self.last=self.seen=self.ping_sent=self.ping_seen=0
        self.stream_lock=threading.Lock()
        self.stream_id=None
        self.air_error=''
        self.net_note=''
        self.net_ok=False
        self.air=None
        self.last_label=0
        self.last_check=-100.
        self.pending={}
        self.send_lock=threading.Lock()
        self.vault=Vault(_default_keyfile().with_name('bark.dpapi'))
        self.watch=WatchPush(curl_exe)
        self.symbol_file=_default_keyfile().with_name('bark-symbols.json')
        choices=None
        try:
            with self.symbol_file.open('rb') as f:
                choices=json.loads(f.read(200))
        except (OSError,ValueError,RecursionError):
            pass
        self.watch.set_choices(choices if valid_choices(choices) else ['plain']*4)
        self.watch_lock=threading.Lock()
        self.bus=Bus(self.receive)

    def watch_status(self):
        return dict(**self.watch.status(),saved=self.vault.saved,canSave=self.vault.available)

    def watch_action(self,msg):
        # Only available on the PC loopback interface. Never publish a key to
        # the event bus, browser state, a QR, the URL or diagnostics.
        with self.watch_lock:
            if (msg.get('action')=='enable' and msg.get('consent') is True
                    and set(msg)=={'action','key','consent','remember'}
                    and type(msg['key']) is str and type(msg['remember']) is bool):
                if self.watch.status()['enabled']:
                    raise WatchError('Açarı dəyişmək üçün əvvəlcə Bark-ı söndür.')
                entered=msg['key'].strip()
                if entered:
                    try:key=device_key(entered)
                    except ValueError:
                        raise WatchError('Bark açarını və ya https://api.day.app/ ilə başlayan tam keçidi daxil et.') from None
                    if self.vault.saved:
                        raise WatchError('Əvvəlcə saxlanmış açarı sil.')
                    if msg['remember']:
                        try:self.vault.save(key)
                        except (VaultError,OSError):
                            raise WatchError('Açar saxlanmadı. Yadda saxlama seçimini söndürüb yenidən aktiv et.') from None
                else:
                    try:key=device_key(self.vault.load())
                    except (ValueError,VaultError,OSError):
                        raise WatchError('Bark açarı oxunmadı. Saxlanmış açarı sil və yenidən daxil et.') from None
                self.watch.enable(key)
            elif msg=={'action':'disable'}:
                self.watch.disable()
            elif msg=={'action':'forget'}:
                self.watch.disable()
                try:self.vault.forget()
                except (VaultError,OSError):
                    raise WatchError('Göndəriş dayandı, amma saxlanmış açarı silmək alınmadı.') from None
            elif ((set(msg)=={'action','style'} and msg['action']=='style') or
                  (set(msg)=={'action','choices'} and msg['action']=='symbols')):
                choices=[msg['style']]*4 if 'style' in msg else msg['choices']
                if not valid_choices(choices):
                    raise ValueError()
                _write_key(self.symbol_file,compact(choices))
                self.watch.set_choices(choices)
            else:
                raise WatchError('Bildiriş seçimi qəbul edilmədi.')
            return dict(**self.watch.layout(),**self.watch_status())

    def receive(self,event):
        # Only an event returned by the MQTT subscription reaches the phone.
        with self.lock:
            old=self.pending.pop(event.get('event_id'),None)
            if not old or old[1]!=event or time.monotonic()-old[0]>3.0 or event['seq']<=self.cursor:return
            self.cursor=event['seq']
            if event.get('type')=='connection_check':self.ping_sent=self.cursor
            else:self.last=self.cursor;self.last_label=event['label_id']
            self.queue.append((old[0],event))
            print('MQTT  homesound/events  '+event.get('label','connection_check')+'  '+str(event['seq']),flush=True)

        if not event.get('test'):
            self.watch.send(event)

    def ping(self):
        with self.send_lock:
            now=time.monotonic()
            with self.lock:
                if now-self.last_check<1:raise ValueError()
                self.last_check=now
                self.pending={k:v for k,v in self.pending.items() if now-v[0]<3.0}
                event=dict(seq=max(time.time_ns()//1_000_000,self.cursor+1,max((v[1]['seq']+1 for v in self.pending.values()),default=0)),
                           event_id=uuid.uuid4().hex,type='connection_check',test=True,
                           timestamp_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z'))
                self.pending[event['event_id']]=(now,event.copy())
            try:self.bus.publish(event)
            except Exception as exc:raise RuntimeError('MQTT sınağı alınmadı.') from exc
            return {'seq':event['seq']}

    def air_state(self):
        return {**(self.air.status() if self.air else {}),'error':self.air_error}

    def stop(self,stream_id):
        with self.stream_lock:
            if stream_id and stream_id==self.stream_id:
                self.stream_id=None
                if self.air:self.air.end()

    def publish(self,label,score,knock=None,profile='live'):
        if type(label) is not int or not 1<=label<=4:raise ValueError()
        if type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=1:raise ValueError()
        if type(profile) is not str or profile not in PROFILES:raise ValueError()
        limits,version=PROFILES[profile]
        if label==1 and score<limits[label]:raise ValueError()
        if score<limits[label]:return
        if label==1 and profile=='live' and not confirmed_knock(knock):return
        with self.send_lock:
            now=time.monotonic()
            with self.lock:
                self.usb=now
                if now-self.cooldowns.get(label,-100)<5:return
                self.pending={k:v for k,v in self.pending.items() if now-v[0]<3.0}
                event=dict(seq=max(time.time_ns()//1_000_000,self.cursor+1, max((v[1]['seq']+1 for v in self.pending.values()),default=0)),
                    event_id=uuid.uuid4().hex,label=NAMES[label],label_id=label,score=round(score,6),
                    timestamp_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z'),
                    model_version=version,class_map_version='5class-v1')
                self.pending[event['event_id']]=(now,event.copy())
            try:self.bus.publish(event)
            except Exception as exc:
                with self.lock:self.pending.pop(event['event_id'],None)
                raise RuntimeError('MQTT bağlantısı kəsildi.') from exc
            with self.lock:self.cooldowns[label]=now

    def pc(self,msg):
        if type(msg)!=dict or type(msg.get('live'))!=bool:raise ValueError()
        if msg['live'] and {'label','score'}<=msg.keys() and msg.keys()<={'live','label','score','profile','knock'}:
            # Apply the live safeguards to untagged events.
            profile=msg.get('profile','live')
            if 'knock' in msg and (msg['label']!=1 or profile=='validation'):raise ValueError()
            self.publish(msg['label'],msg['score'],msg.get('knock'),profile)
        elif set(msg)=={'live'}:
            with self.lock:self.usb=time.monotonic() if msg['live'] else -100
        else:raise ValueError()
        mqtt=self.bus.ready
        with self.lock:
            return dict(mqtt=mqtt,phone=time.monotonic()-self.phone<3,seen=self.seen,last=self.last,
                        label=self.last_label,ping=self.ping_sent,checked=self.ping_seen,air=self.air_state(),access=dict(note=self.net_note,ok=self.net_ok),watch=self.watch_status(),watchLayout=self.watch.layout())

    def snapshot(self,after=None,seen=None,checked=None):
        now=time.monotonic()
        mqtt=self.bus.ready
        with self.lock:
            self.phone=now
            if seen is not None and after is not None and seen<=after and seen>self.seen and any(e['seq']==seen and not e.get('test') for _,e in self.queue):
                self.seen=seen
                print('Telefon təsdiqlədi  '+str(seen),flush=True)
            if checked and checked==self.ping_sent and after is not None and checked<=after:self.ping_seen=checked
            return dict(cursor=self.cursor,mqtt=mqtt,online=mqtt and (now-self.usb<2.5),
                    events=[] if after is None else [e for t,e in self.queue if now-t<3 and e['seq']>after])

class LocalHTTP(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=12
    allow_reuse_address=False
    def server_bind(self):
        if os.name=='nt':self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        self.socket.bind(self.server_address)
        self.server_address=self.socket.getsockname()
        self.server_name,self.server_port=self.server_address
    def get_request(self):
        conn,addr=super().get_request();conn.settimeout(6)
        return conn,addr
    def verify_request(self,request,addr):
        return local(addr[0]) if self.server_name!='127.0.0.1' else addr[0]=='127.0.0.1'
    def handle_error(self,request,addr):
        if not isinstance(sys.exc_info()[1],(BrokenPipeError,ConnectionResetError,TimeoutError,ConnectionAbortedError)):
            print('Sorğu alınmadı. Səhifəni yenilə.',flush=True)

def handler(link,base,files,pc=False):
    class Handler(BaseHTTPRequestHandler):
        server_version='HomeSound'
        sys_version=''
        def log_message(self,*_):pass
        def send(self,status,body=b'',mime='text/plain; charset=utf-8'):
            self.send_response(status)
            for k,v in [('Content-Type',mime),('Content-Length',str(len(body))),('Cache-Control','no-store'),
                    ('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer'),
                    ('Cross-Origin-Resource-Policy','same-origin'),('Content-Security-Policy',"frame-ancestors 'none'" if pc else FLOW_CSP)]:
                self.send_header(k,v)
            self.end_headers();self.wfile.write(body)
        def route(self):
            host=f'{self.server.server_name}:{self.server.server_port}'
            if self.headers.get_all('Host')!=[host] or len(self.path)>400:return None
            page=urlsplit(self.path)
            if page.netloc or page.scheme or not page.path.startswith(base):return None
            return page.path[len(base):],page.query
        def do_GET(self):
            route=self.route()
            if route is None:return self.send(404)
            name,query=route
            if pc and name=='screen' and not query:
                with link.lock:
                    active=time.monotonic()-link.usb < 2.5
                    opts=link.watch.layout()
                    data={'last':link.last,'label':link.last_label,'online':active,
                          'titles':opts['titles'],'texts':opts['texts']}
                return self.send(200,compact(data),'application/json')
            if pc and name=='watch.svg' and not query:
                return self.send(200,qrsvg(BARK_STORE),'image/svg+xml')
            if not pc and name=='events':
                try:
                    args=parse_qs(query,keep_blank_values=True,max_num_fields=3)
                    if set(args)-{'after','seen','checked'} or any(len(v)!=1 or not re.fullmatch(r'[0-9]{1,16}',v[0]) for v in args.values()):raise ValueError()
                    data=link.snapshot(**{k:int(v[0]) for k,v in args.items()})
                    return self.send(200,compact(data),'application/json')
                except ValueError:return self.send(400)
            if not name:name='index.html'
            if name not in files:return self.send(404)
            return self.send(200,files[name],TYPES[Path(name).suffix])
        def stream(self,ident):
            if not link.air or link.air_error:return self.send(503)
            with link.stream_lock:
                if link.stream_id is not None:return self.send(409)
                link.air.begin()
                link.stream_id=ident
            try:
                self.send_response(200)
                self.send_header('Content-Type','application/octet-stream')
                self.send_header('Cache-Control','no-store, no-transform')
                self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Connection','close')
                self.end_headers()
                self.connection.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                while link.stream_id==ident:
                    packet=link.air.read(timeout=.45)
                    if link.stream_id!=ident:break
                    # Empty heartbeat carries connection status only. Never use it as PCM.
                    if not packet:self.wfile.write(bytes(716));continue
                    if len(packet)==716:self.wfile.write(packet)
            except (BrokenPipeError,ConnectionError,TimeoutError,OSError):pass
            finally:link.stop(ident)
        def do_POST(self):
            route=self.route()
            if not pc or not route or route[1] or route[0] not in ('state','pair','forget','stream','stop','ping','watch'):return self.send(404)
            op=route[0]
            origin='http://'+self.headers['Host']
            if self.headers.get('Origin')!=origin or self.headers.get('Content-Type')!='application/json' or self.headers.get('Transfer-Encoding'):return self.send(403)
            try:
                n=int(self.headers['Content-Length'])
                if not 1<=n<=(4096 if op=='watch' else 160):return self.send(413)
                msg=json.loads(self.rfile.read(n))
                if type(msg)!=dict:raise ValueError()
                if op=='state':data=link.pc(msg)
                elif op=='ping' and not msg:data=link.ping()
                elif op=='watch':
                    data=link.watch_action(msg)
                elif op in ('stream','stop') and re.fullmatch('[0-9a-f]{32}',str(msg.get('id',''))):
                    if op=='stream':return self.stream(msg['id'])
                    link.stop(msg['id']);data={'ok':True}
                elif op in ('pair','forget') and link.air:
                    with link.stream_lock:
                        if link.stream_id:return self.send(409)
                        if op=='pair' and type(msg.get('key'))==str and re.fullmatch('[0-9a-fA-F]{64}',msg['key']):
                            link.air.set_key(bytes.fromhex(msg['key']))
                        elif op=='forget' and not msg:link.air.forget()
                        else:raise ValueError()
                    data={'ok':True}
                else:raise ValueError()
                return self.send(200,compact(data),'application/json')
            except WatchError as exc:
                return self.send(400,compact({'error':str(exc)}),'application/json')
            except (ValueError,TypeError,OverflowError,RecursionError):return self.send(400)
            except (RuntimeError,OSError):return self.send(503)
    return Handler

def reserve_phone(ip,handler_class):
    # Bind first to avoid a race with another program taking the QR port.
    # Never open a firewall rule for an unbound fallback port.
    for port in (*win_access.PHONE_PORTS,0):
        server=LocalHTTP((ip,port),handler_class,bind_and_activate=False)
        try:
            server.server_bind()
            return server
        except OSError:
            server.server_close()
            if port==0:raise

def check_access(link,ip,port,udp):
    if port not in win_access.PHONE_PORTS:
        link.net_note='Standart telefon portları məşğuldur. Yeni QR kodu sına. Firewall dəyişmədi.'
        link.net_ok=False
        return
    print(f'Windows Firewall yoxlanılır • telefon TCP {port}',flush=True)
    link.net_note,link.net_ok=win_access.check(ip,port,udp)
    if link.net_note:print(link.net_note,flush=True)

PORT_BUSY='UDP 4210 məşğuldur. Əvvəlki HomeSound terminalını bağla. Bağlantı avtomatik yoxlanacaq.'

def retry_receiver(link,ip,port):
    if not link.air or link.air_error!=PORT_BUSY:return
    try:link.air.reserve()
    except OSError:return
    # Do not prompt again after cancellation, a policy failure or a public network.
    if link.net_ok:check_access(link,ip,port,True)
    link.air.start()
    link.air_error=''
    print('UDP 4210 hazırdır. Wi-Fi ilə başlaya bilərsən.',flush=True)

def start(ip,configure=False):
    if not local(ip):raise ValueError('Ev şəbəkəsinin IPv4 ünvanı lazımdır.')
    link=Link(system_curl() if configure else None)
    lan_base='/p/'+secrets.token_urlsafe(16)+'/'
    desk_base='/c/'+secrets.token_urlsafe(20)+'/'
    public={p.name:p.read_bytes() for p in (HOME/'flow').iterdir() if p.is_file() and p.suffix in TYPES}
    assert 'index.html' in public
    html=(HOME/'pc'/'app.html').read_bytes()
    lan=desk=None
    try:
        link.bus.start()
        lan=reserve_phone(ip,handler(link,lan_base,public))
        if configure:print(f'Kompüter {ip} • iPhone TCP {lan.server_port}',flush=True)
        try:
            link.air=Air(ip)
        except (RuntimeError,OSError,ValueError):
            link.air_error='Wi-Fi açarı oxunmadı. Eyni Windows hesabında proqramı aç.'
        if configure and link.air:
            try:link.air.reserve()
            except OSError:link.air_error=PORT_BUSY
        if configure:check_access(link,ip,lan.server_port,not link.air_error)
        if link.air and not link.air_error:
            try:link.air.start()
            except OSError:link.air_error=PORT_BUSY
        if link.air_error:print(link.air_error,flush=True)
        lan.server_activate()
        url=f'http://{ip}:{lan.server_port}{lan_base}'
        private={'setup.html':(HOME/'pc'/'setup.html').read_bytes(),'index.html':html.replace(b'__LANADDR__',f'{ip}:{lan.server_port}'.encode()),'pair.svg':qrsvg(url)}
        private['display.html']=(HOME/'ONIZLEME.html').read_bytes()
        report = HOME / 'results.html'
        if report.is_file() and not report.is_symlink() and report.stat().st_size <= 2_000_000:
            from hashlib import sha256
            from import_release import REPORTS
            payload = report.read_bytes()
            if sha256(payload).hexdigest() in REPORTS:
                csp = (b'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
                       b'script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data: blob:; '
                       b'font-src data:; base-uri \'none\'; form-action \'none\'">')
                private['results.html'] = payload.replace(b'<head>', b'<head>' + csp, 1)
                anchor = b'<div class="tags">Balans+Fon'
                button='''<a id="hsResults" href="results.html" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" style="text-decoration:none;display:inline-flex;align-items:center;gap:8px;border:1px solid #b0cfc9;background:#fff;color:#00695e;padding:8px 14px;border-radius:12px;font-weight:650;line-height:1.3" aria-label="Nəticələri yeni vərəqdə aç"><svg aria-hidden="true" width="18" height="18" viewBox="0 0 20 20" stroke="currentColor" stroke-linecap="round" stroke-width="2" fill="none"><path d="M3 3v14h14M7 13v-3m4 3V5m4 8V8"/></svg>Nəticələr<svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.75" fill="none"><path d="m3 13 10-10M4 3h9v9"/></svg></a>'''.encode()
                private['index.html'] = private['index.html'].replace(anchor, button + anchor, 1)
        desk=LocalHTTP(('127.0.0.1',0),handler(link,desk_base,private,True))
        pc=f'http://127.0.0.1:{desk.server_port}{desk_base}'
        for srv in (lan,desk):threading.Thread(target=srv.serve_forever,daemon=True).start()
        return link,lan,desk,pc,url
    except BaseException:
        for srv in (desk,lan):
            if srv is not None:srv.server_close()
        if link.air:link.air.close()
        link.watch.close()
        link.bus.close()
        raise

def chrome(url):
    paths=[Path(os.environ.get(k,''))/'Google'/'Chrome'/'Application'/'chrome.exe' for k in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA') if os.environ.get(k)]
    for exe in paths:
        if exe.is_file():
            try:subprocess.Popen([str(exe),url]);return
            except OSError:pass
    webbrowser.open_new_tab(url)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--choose',action='store_true')
    p.add_argument('--remove-access',action='store_true')
    args=p.parse_args()
    with Instance() as app:
        if app.secondary:
            if args.remove_access:
                raise RuntimeError('İcazələri silməzdən əvvəl HomeSound terminalını bağla.')
            print('HomeSound artıq işləyir. Mövcud səhifə açılır.')
            return
        if args.remove_access:
            message,ok=win_access.check('192.168.0.1',8765,False,remove=True)
            print(message,flush=True)
            if not ok:sys.exit(1)
            return
        launch(app,args.choose)

def check_dashboard():
    from bf_weights import MODEL_SHA
    dashboard=HOME/'pc'/'app.html'
    if not dashboard.is_file():
        raise RuntimeError('HomeSound paneli tapılmadı. HomeSound_Bark_90.zip faylını ayrıca qovluğa çıxar.')
    data=dashboard.read_bytes()
    if MODEL_SHA.encode('ascii') not in data:
        raise RuntimeError('Balans+Fon modeli tapılmadı. HomeSound_Bark_90.zip faylını ayrıca qovluğa çıxar.')
    if (b'id="wsKey"' not in data or b'id="wsEnable"' not in data
            or b'live:[0,.5,.9,.85,.75]' in data):
        from import_release import upgrade_dashboard
        upgrade_dashboard(dashboard, data)


def launch(app,choose):
    check_dashboard()
    print('HomeSound 3.4.3   /   Wi-Fi + MQTT + Bark\nŞəbəkə yoxlanılır…',flush=True)
    ips=addresses()
    if not ips:raise RuntimeError('Wi-Fi tapılmadı. Kompüteri və iPhone-u eyni ev Wi-Fi şəbəkəsinə qoş və yenidən başlat.')
    ip=ips[0]
    if choose and len(ips)>1:
        for i,v in enumerate(ips,1):print(str(i)+'. '+v)
        choice=input('Wi-Fi ünvanının nömrəsini yaz  ').strip()
        if choice not in [str(i) for i in range(1,len(ips)+1)]:
            raise ValueError('Siyahıdan düzgün nömrəni seç.')
        ip=ips[int(choice)-1]
    link,lan,desk,pc,url=start(ip,configure=(os.name=='nt'))
    try:
        print('\nKompüterdə Chrome ilə aç\n'+pc+'\n\niPhone-da Safari üçün ünvan\n'+url+'\n')
        print('Bu pəncərəni bağlama. Bitirəndə Ctrl+C bas. Ünvanları yalnız öz cihazlarında aç.',flush=True)
        if len(ips)>1:print('Yanlış şəbəkə seçilibsə, Ctrl+C bas və SEBEKE.cmd ilə IP seç.')
        app.requested()
        chrome(pc)
        retry_at=time.monotonic()+3
        while True:
            time.sleep(.5)
            if app.requested():chrome(pc)
            if link.air_error==PORT_BUSY and time.monotonic()>=retry_at:
                retry_receiver(link,ip,lan.server_port)
                retry_at=time.monotonic()+3
    finally:
        for srv in [desk,lan]:srv.shutdown();srv.server_close()
        if link.air:link.air.close()
        link.watch.close()
        link.bus.close()

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:pass
    except Exception as e:
        print('HomeSound başlaya bilmədi.',str(e));sys.exit(1)
