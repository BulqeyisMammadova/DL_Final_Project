"""HomeSound · PC-only W3 + loopback MQTT + private Wi-Fi receiver."""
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
from air import Air
from qrencoder import QRCode, QRErrorCorrectLevel

HOME=Path(__file__).resolve().parent
PRIVATE=[ipaddress.ip_network(i) for i in ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8')]
NAMES=('other','door_knock','doorbell','alarm','baby_cry')
TYPES={'.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8','.html':'text/html; charset=utf-8','.woff':'font/woff','.woff2':'font/woff2','.webp':'image/webp','.png':'image/png','.svg':'image/svg+xml'}
FLOW_CSP="default-src 'none';connect-src 'self';img-src 'self';script-src 'self';style-src 'self';font-src 'self';base-uri 'none';form-action 'none';frame-ancestors 'none'"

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
    def __init__(self):
        self.lock=threading.Lock()
        self.queue=collections.deque(maxlen=40)
        self.usb=self.phone=-100.
        self.cooldowns={}
        self.cursor=time.time_ns()//1_000_000
        self.last=self.seen=self.ping_sent=self.ping_seen=0
        self.stream_lock=threading.Lock()
        self.stream_id=None
        self.air_error=''
        self.air=None
        self.last_label=0
        self.last_check=-100.
        self.pending={}
        self.send_lock=threading.Lock()
        self.bus=Bus(self.receive)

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

    def publish(self,label,score):
        if type(label) is not int or not 1<=label<=4:raise ValueError()
        if type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=1:raise ValueError()
        if label==1 and score<.70:raise ValueError()
        with self.send_lock:
            now=time.monotonic()
            with self.lock:
                self.usb=now
                if now-self.cooldowns.get(label,-100)<5:return
                self.pending={k:v for k,v in self.pending.items() if now-v[0]<3.0}
                event=dict(seq=max(time.time_ns()//1_000_000,self.cursor+1, max((v[1]['seq']+1 for v in self.pending.values()),default=0)),
                    event_id=uuid.uuid4().hex,label=NAMES[label],label_id=label,score=round(score,6),
                    timestamp_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z'),
                    model_version='W3-215-D0D1-knock-Lite',class_map_version='5class-v1')
                self.pending[event['event_id']]=(now,event.copy())
            try:self.bus.publish(event)
            except Exception as exc:
                with self.lock:self.pending.pop(event['event_id'],None)
                raise RuntimeError('MQTT bağlantısı kəsildi.') from exc
            with self.lock:self.cooldowns[label]=now

    def pc(self,msg):
        if type(msg)!=dict or type(msg.get('live'))!=bool:raise ValueError()
        if set(msg)=={'live','label','score'} and msg['live']:
            self.publish(msg['label'],msg['score'])
        elif set(msg)=={'live'}:
            with self.lock:self.usb=time.monotonic() if msg['live'] else -100
        else:raise ValueError()
        mqtt=self.bus.ready
        with self.lock:
            return dict(mqtt=mqtt,phone=time.monotonic()-self.phone<3,seen=self.seen,last=self.last,
                        label=self.last_label,ping=self.ping_sent,checked=self.ping_seen,air=self.air_state())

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
            if not pc or not route or route[1] or route[0] not in ('state','pair','forget','stream','stop','ping'):return self.send(404)
            op=route[0]
            origin='http://'+self.headers['Host']
            if self.headers.get('Origin')!=origin or self.headers.get('Content-Type')!='application/json' or self.headers.get('Transfer-Encoding'):return self.send(403)
            try:
                n=int(self.headers['Content-Length'])
                if not 1<=n<=160:return self.send(413)
                msg=json.loads(self.rfile.read(n))
                if type(msg)!=dict:raise ValueError()
                if op=='state':data=link.pc(msg)
                elif op=='ping' and not msg:data=link.ping()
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
            except (ValueError,TypeError,OverflowError):return self.send(400)
            except (RuntimeError,OSError):return self.send(503)
    return Handler

def start(ip):
    if not local(ip):raise ValueError('Ev şəbəkəsinin IPv4 ünvanı lazımdır.')
    link=Link()
    lan_base='/p/'+secrets.token_urlsafe(16)+'/'
    desk_base='/c/'+secrets.token_urlsafe(20)+'/'
    public={p.name:p.read_bytes() for p in (HOME/'flow').iterdir() if p.is_file() and p.suffix in TYPES}
    assert 'index.html' in public
    html=(HOME/'pc'/'app.html').read_bytes()
    link.bus.start()
    try:
        link.air=Air(ip)
        link.air.start()
    except (RuntimeError,OSError,ValueError):
        link.air_error='Wi-Fi qəbuledicisi açılmadı. 4210 UDP portunu və proqramın başqa pəncərəsini yoxla.'
        print(link.air_error)
    try:
        try:lan=LocalHTTP((ip,8765),handler(link,lan_base,public))
        except OSError:lan=LocalHTTP((ip,0),handler(link,lan_base,public))
        url=f'http://{ip}:{lan.server_port}{lan_base}'
        private={'setup.html':(HOME/'pc'/'setup.html').read_bytes(),'index.html':html.replace(b'__LANADDR__',f'{ip}:{lan.server_port}'.encode()),'pair.svg':qrsvg(url)}
        desk=LocalHTTP(('127.0.0.1',0),handler(link,desk_base,private,True))
        pc=f'http://127.0.0.1:{desk.server_port}{desk_base}'
        for srv in (lan,desk):threading.Thread(target=srv.serve_forever,daemon=True).start()
        return link,lan,desk,pc,url
    except BaseException:
        if link.air:link.air.close()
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
    args=p.parse_args()
    print('HomeSound   /   Wi-Fi + MQTT + iPhone\nŞəbəkə yoxlanılır…',flush=True)
    ips=addresses()
    if not ips:raise RuntimeError('Wi-Fi tapılmadı. Kompüteri və iPhone-u eyni ev Wi-Fi şəbəkəsinə qoş və yenidən başlat.')
    ip=ips[0]
    if args.choose and len(ips)>1:
        for i,v in enumerate(ips,1):print(str(i)+'. '+v)
        ip=ips[int(input('Wi-Fi ünvanının nömrəsini yaz  '))-1]
    link,lan,desk,pc,url=start(ip)
    try:
        print('\nKompüterdə Chrome ilə aç\n'+pc+'\n\niPhone-da Safari üçün ünvan\n'+url+'\n')
        print('Bu pəncərəni bağlama. Bitirəndə Ctrl+C bas. Ünvanları yalnız öz cihazlarında aç.',flush=True)
        if len(ips)>1:print('Yanlış şəbəkə seçilibsə, Ctrl+C bas və SEBEKE.cmd ilə IP seç.')
        chrome(pc)
        while True:time.sleep(.5)
    finally:
        for srv in [desk,lan]:srv.shutdown();srv.server_close()
        if link.air:link.air.close()
        link.bus.close()

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:pass
    except Exception as e:
        print('HomeSound başlaya bilmədi.',str(e));sys.exit(1)
