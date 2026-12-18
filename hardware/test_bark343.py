"""Offline tests. Every outbound request terminates at a fake."""
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit
import bridge
from watchpush import WatchPush, device_key, _validate

KEY = 'BarkQASample0123456789'
URL = 'https://api.day.app/' + KEY + '/Xəbər/Title?url=https://invalid.invalid/'
ALERT = {'label':'doorbell','label_id':2}
ENABLE = dict(action='enable', key=URL, remember=False, consent=True)

class Receiver(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        with patch.object(bridge, '_default_keyfile', return_value=self.path/'pair.key'):
            self.link=bridge.Link('mock')
        self.addCleanup(self.link.watch.close)
        self.watch=self.link.watch
        self.transport=patch('watchpush.bark_net.exchange',return_value=(200,b'{"code":200}',True,''))
        self.exchange=self.transport.start()
        self.addCleanup(self.transport.stop)
        self.tls=patch('watchpush.http.client.HTTPSConnection')
        self.fallback=self.tls.start()
        self.addCleanup(self.tls.stop)

    def wait(self, expected):
        limit=time.monotonic()+3
        while self.watch.status()['status'] != expected and time.monotonic()<limit:
            time.sleep(.01)
        self.assertEqual(self.watch.status()['status'],expected)
        self.assertNotIn(KEY,str((self.watch.status(),self.watch.layout())))

    def test_accept_only_key_or_official(self):
        for val in [KEY, ' '+URL+' ', 'https://api.day.app/'+KEY, 'https://API.DAY.APP/'+KEY+'/hi']:
            self.assertEqual(device_key(val), KEY)
        for val in [None,True,123,'','https://api.day.app/', 'https://api.day.app.evil/'+KEY,
                    'http://api.day.app/'+KEY,'https://api.day.app@evil/'+KEY,
                    'x://api.day.app/'+KEY,'/'+KEY,'hs-'+'a'*32,KEY+'\na',KEY+'%20','a'*2049]:
            with self.assertRaises(ValueError):device_key(val)

    def test_consent_required(self):
        for m in [{**ENABLE,'consent':a} for a in (False,0,1,'True',None)]+[dict(action='enable',key=KEY), {**ENABLE,'key':''},
                  {**ENABLE,'extra':'x'},{**ENABLE,'remember':1},{'action':'phone_test'},{'action':'probe'},{'action':'rotate'}]:
            with self.assertRaises(ValueError):self.link.watch_action(m)
        self.assertFalse(self.watch.send(ALERT))
        self.exchange.assert_not_called()
        self.fallback.assert_not_called()

    def test_live_only(self):
        st=self.link.watch_action(ENABLE)
        self.assertTrue(st['enabled'])
        self.assertNotIn(KEY,repr(st))
        for event in ({**ALERT,'test':True},{**ALERT,'type':'connection_check'}, {**ALERT,'live':False},
                      {**ALERT,'label_id':True}, {'label_id':0,'label':'other'}):
            self.assertFalse(self.watch.send(event))
        self.exchange.assert_not_called()
        self.assertTrue(self.watch.send({**ALERT,'note':'hidden','score':.94,'audio':'no'}))
        self.wait('accepted')
        self.assertFalse(self.watch.send(ALERT))
        self.exchange.assert_called_once()
        payload=json.loads(self.exchange.call_args.args[1])
        self.assertEqual(set(payload),{'device_key','title','body','group','level'})
        self.assertEqual(payload['device_key'],KEY)
        self.assertEqual(payload['title'],'Qapı zəngi çalır')
        self.assertEqual(payload['level'],'active')
        self.assertNotIn('hidden',repr(payload))
        self.link.watch_action(dict(action='disable'))
        self.assertFalse(self.watch.send({'label':'alarm','label_id':3}))
        self.assertEqual(list(self.path.iterdir()),[])

    def test_vault_consent_forget(self):
        v=Mock(available=True,saved=False)
        self.link.vault=v
        self.link.watch_action({**ENABLE,'remember':True})
        v.save.assert_called_once_with(KEY)
        self.link.watch_action({'action':'disable'})
        v.saved=True
        v.load.return_value=KEY
        self.assertTrue(self.link.watch_action({**ENABLE,'key':''})['enabled'])
        v.load.assert_called_once()
        self.assertFalse(self.link.watch_action({'action':'forget'})['enabled'])
        v.forget.assert_called_once()
        self.exchange.assert_not_called()

    def test_errors_without_key(self):
        for code,body,expected in [(401,b'','BK-KEY'),(410,b'','BK-KEY'),(429,b'','BK-HTTP-429'),
                (200,b'{}','BK-REPLY'),(200,b'{"code":400}','BK-REJECTED'),(200,b'{"code":200}','accepted'),
                (200,b'{"code":200}' + b' '*8192,'BK-REPLY'),(200,b'text','BK-REPLY'),(503,b'','BK-HTTP-503')]:
            self.assertEqual(_validate(code,body),expected)
        self.exchange.return_value=(403,KEY.encode(),True,'')
        self.watch.enable(KEY)
        self.watch.send(ALERT)
        self.wait('failed')
        self.assertEqual(self.watch.layout()['lastSend']['stage'],'rejected')

    def test_disable_cancels_pending(self):
        called=threading.Event()
        released=threading.Event()
        def send(exe,body,timeout,cancel):
            called.set()
            if cancel.wait(1):released.set()
            return 200,b'{"code":200}',True,''
        self.exchange.side_effect=send
        self.watch.enable(KEY)
        self.watch.send(ALERT)
        self.assertTrue(called.wait(1))
        self.watch.disable()
        self.assertTrue(released.wait(1))
        self.wait('off')
        self.assertIsNone(self.watch.layout()['lastSend'])

    def test_post_never_replayed(self):
        self.exchange.return_value=(0,b'',True,'BK-TIME')
        self.watch.enable(KEY)
        self.watch.send(ALERT)
        self.wait('failed')
        self.assertEqual(self.watch.layout()['lastSend']['stage'],'uncertain')
        self.exchange.assert_called_once()
        self.fallback.assert_not_called()

    def test_standard_library(self):
        self.watch._exe=None
        conn=self.fallback.return_value
        conn.getresponse.return_value.status=200
        conn.getresponse.return_value.read.return_value=b'{"code":200}'
        self.watch.enable(KEY)
        self.watch.send(ALERT)
        self.wait('accepted')
        self.assertEqual(self.fallback.call_args.args[0],'api.day.app')
        self.assertEqual(conn.request.call_args.args,('POST','/push'))
        self.assertEqual(json.loads(conn.request.call_args.kwargs['body'])['device_key'],KEY)
        conn.close.assert_called_once()

    def test_scope(self):
        for pc in (True,False):
            srv=bridge.LocalHTTP(('127.0.0.1',0),bridge.handler(self.link,'/r/',{},pc))
            th=threading.Thread(target=srv.serve_forever,daemon=True)
            th.start()
            try:
                def post(data,origin=None):
                    c=http.client.HTTPConnection('127.0.0.1',srv.server_port,timeout=2)
                    try:
                        c.request('POST','/r/watch',json.dumps(data),
                            {'Content-Type':'application/json','Origin':origin or 'http://127.0.0.1:'+str(srv.server_port)})
                        r=c.getresponse()
                        self.assertNotIn(KEY.encode(),r.read())
                        return r.status
                    finally:c.close()
                self.assertEqual(post(ENABLE,'http://untrusted.invalid'),403 if pc else 404)
                self.assertEqual(post({**ENABLE,'key':'bad'}),400 if pc else 404)
                self.assertEqual(post({**ENABLE,'key':URL+'a'*400}),200 if pc else 404)
                self.assertEqual(post(dict(action='disable')),200 if pc else 404)
            finally:
                srv.shutdown()
                srv.server_close()
        self.exchange.assert_not_called()

if __name__=='__main__':unittest.main()
