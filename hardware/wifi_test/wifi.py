"""HomeSound Wi-Fi only. Local setup and passive, authenticated discovery."""
import ipaddress,json,os,re,secrets,socket,subprocess,sys,threading,webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from air import Air
HOME=Path(__file__).resolve().parent
PRIVATE=[ipaddress.ip_network(i) for i in ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8')]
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

def chrome(url):
    paths=[Path(os.environ.get(k,''))/'Google'/'Chrome'/'Application'/'chrome.exe' for k in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA') if os.environ.get(k)]
    for exe in paths:
        if exe.is_file():
            try:subprocess.Popen([str(exe),url]);return
            except OSError:pass
    webbrowser.open_new_tab(url)


def server(air):
    page=(HOME/'setup.html').read_bytes()
    base='/'+secrets.token_urlsafe(24)+'/'
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,status,body=b'',mime='application/json'):
            self.send_response(status)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Cross-Origin-Resource-Policy','same-origin')
            self.end_headers()
            self.wfile.write(body)
        def valid(self):
            return self.headers.get_all('Host')==[host] and self.path.startswith(base)
        def do_GET(self):
            if not self.valid():return self.send(404)
            if self.path==base:return self.send(200,page,'text/html; charset=utf-8')
            if self.path==base+'wifi':
                info=air.status()
                return self.send(200,json.dumps({'board':info['board'],'paired':info['paired']}).encode())
            return self.send(404)
        def do_POST(self):
            if not self.valid() or self.path not in (base+'pair',base+'forget'):return self.send(404)
            if self.headers.get('Origin')!='http://'+host or self.headers.get('Content-Type')!='application/json' or self.headers.get('Transfer-Encoding'): return self.send(403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 1<=size<=160:return self.send(413)
                msg=json.loads(self.rfile.read(size))
                if self.path==base+'forget' and msg=={}:air.forget()
                elif self.path==base+'pair' and isinstance(msg,dict) and re.fullmatch('[a-fA-F0-9]{64}',msg.get('key','')):
                    air.set_key(bytes.fromhex(msg['key']))
                else:return self.send(400)
                self.send(200,b'{"ok":true}')
            except (TypeError,ValueError):self.send(400)
            except OSError:self.send(503)
    http=LocalHTTP(('127.0.0.1',0),Handler)
    host='127.0.0.1:'+str(http.server_port)
    return http,'http://'+host+base

def main():
    ips=addresses()
    if not ips:raise RuntimeError('Kompüteri ev Wi-Fi şəbəkəsinə qoşub təkrar aç.')
    print('HomeSound / Wi-Fi     PC  '+ips[0])
    air=Air(ips[0]).start()
    try:
        http,url=server(air)
        with http:
            print('Chrome-da açılır. Bu pəncərəni açıq saxla. Bitirəndə Ctrl+C bas.',flush=True)
            print(url,flush=True)
            chrome(url)
            http.serve_forever()
    finally:air.close()
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:pass
    except Exception as exc:
        print('Dayandı.',str(exc))
        sys.exit(1)
