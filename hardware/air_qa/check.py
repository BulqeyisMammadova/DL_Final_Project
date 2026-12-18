"""Independent encrypted UDP peer against the actual receiver. No real data or board credentials."""
from pathlib import Path
import sys, tempfile, ipaddress, os, secrets, socket, hashlib, hmac, time, struct, threading, json
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import air


def run():
    host = '127.0.0.1'
    air.PRIVATE.append(ipaddress.ip_network('127.0.0.0/8'))
    air.PORT = 0
    def peer(address, port=0):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind((address,port))
        s.settimeout(.15)
        return s
    def digest(data):
        return hmac.new(auth, data, hashlib.sha256).digest()
    def no_reply(s):
        try: s.recv(2000)
        except socket.timeout: return
        raise AssertionError('unexpected reply')
    def connect(s, challenge):
        hello=b'HSB1'+challenge
        s.sendto(hello+digest(hello), dest)
        rep, src = s.recvfrom(2000)
        assert src==dest and len(rep)==68 and rep.startswith(b'HSR1'+challenge)
        assert hmac.compare_digest(rep[-32:],digest(rep[:36]))
        nonce=rep[20:36]
        return nonce,digest(b'HSK1'+challenge+nonce)[:16]
    def audio(challenge, key, seq):
        hd=b'HSA1'+challenge+struct.pack('<I',seq)
        iv=challenge[:8]+hd[20:]
        pcm=struct.pack('<4sIIIHH',b'HS04',12345,seq,20*seq,16000,1)+secrets.token_bytes(640)
        return hd+AESGCM(key).encrypt(iv,pcm,hd),pcm
    with peer(host) as a, tempfile.TemporaryDirectory() as tmp:
        air.BOARD_PORT=a.getsockname()[1]
        filename=Path(tmp) / 'config' / 'test.key'
        auth=secrets.token_bytes(32)
        channel=air.Air(host, filename).start()
        dest=(host,channel._socket.getsockname()[1])
        try:
            assert not channel.status()['paired']
            try:channel.begin()
            except RuntimeError:pass
            else:raise AssertionError('no key')
            channel.set_key(auth)
            assert filename.read_bytes()==auth
            # Windows ACLs are not represented by POSIX group/other mode bits.
            if os.name == 'posix':
                assert not (filename.stat().st_mode & 0o077)
            assert air.Air(host,filename).status()['paired']
            h=b'HSB1'+secrets.token_bytes(16)
            a.sendto(h+digest(h),dest)
            no_reply(a)
            assert channel.status()['board']==host
            channel.begin()
            a.sendto(b'HSB1'+secrets.token_bytes(48),dest)
            a.sendto(h+digest(h),dest)
            no_reply(a)
            ch=secrets.token_bytes(16)
            n,k=connect(a,ch)
            data,plain=audio(ch,k,7)
            a.sendto(data,dest)
            buf=channel.read()
            assert buf==k+data and len(buf)==716
            assert AESGCM(buf[:16]).decrypt(buf[20:28]+buf[36:40],buf[40:],buf[16:40])==plain
            assert channel.status()['packets']==1
            print('Independent HMAC and AES-GCM test passed')
            a.sendto(data,dest)
            a.sendto(data[:-1],dest)
            a.sendto(data+bytes(200),dest)
            a.sendto(audio(ch,k,5)[0],dest)
            a.sendto(audio(secrets.token_bytes(16),k,6)[0],dest)
            with peer(host) as wrong:wrong.sendto(audio(ch,k,8)[0],dest)
            assert channel.read(.08) is None
            for i in range(10):
                assert connect(a,secrets.token_bytes(16))[0]==n
            following=audio(ch,k,15)[0]
            a.sendto(following,dest)
            assert channel.read()==k+following
            assert channel.status()['session']==1
            print('Replays, wrong source, wrong sizes, other session, late packet and refresh passed')
            with peer('127.0.0.2',air.BOARD_PORT) as b:
                ch2=secrets.token_bytes(16)
                n2,k2=connect(b,ch2)
                assert n2==n and k!=k2
                first=audio(ch2,k2,0)[0];b.sendto(first,dest)
                assert channel.read()==k2+first and channel.status()['session']==2
                assert channel.status()['board']=='127.0.0.2'
                a.sendto(audio(ch,k,16)[0],dest)
                assert channel.read(.05) is None
                for i in range(1,40):
                    b.sendto(audio(ch2,k2,i)[0],dest)
                time.sleep(.05)
                assert channel.status()['discarded']>=23
                time.sleep(.31)
                assert channel.read(.005) is None
                assert channel.status()['discarded']==39
            print('Changing IP, rekeying, dropping stale backlog passed')
            observed=[]
            t=threading.Thread(target=lambda:observed.append(channel.read(5)))
            t.start();time.sleep(.03);channel.end();t.join(.2)
            assert observed==[None]
            a.sendto(audio(ch,k,17)[0],dest)
            assert channel.read(.05) is None
            channel.begin()
            ch3=secrets.token_bytes(16)
            n3,k3=connect(a,ch3)
            assert n3!=n
            a.sendto(audio(ch,k,18)[0],dest)
            assert channel.read(.05) is None
            a.sendto(audio(ch3,k3,0)[0],dest)
            assert channel.read()[:16]==k3
            channel.forget()
            assert not filename.exists() and not channel.status()['paired'] and channel.read() is None
            assert not channel.status()['active']
            print('Stop, wakeup, restart, unpair passed')
        finally:
            channel.close()
            channel.close()
if __name__=='__main__':run()
