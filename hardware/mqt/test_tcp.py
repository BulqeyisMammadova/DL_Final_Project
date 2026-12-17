"""HomeSound tests. Direct execution also runs optional independent Paho 2.x checks."""
import concurrent.futures
import json
import pathlib
import queue
import socket
import sys
import threading
import time
import unittest

if __package__:
    from . import Bus, _Broker
else:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    from mqt import Bus, _Broker

try:
    import paho.mqtt.client as mqtt
except ImportError:
    mqtt = None


class LocalTCP(unittest.TestCase):
    def test_roundtrip(self):
        q = queue.Queue()
        b = Bus(q.put)
        self.addCleanup(b.close)
        self.assertFalse(b.ready)
        with self.assertRaises(ConnectionError):
            b.publish({})
        b.start()
        self.assertTrue(b.ready)
        self.assertEqual(b._broker.socket.getsockname(), ('127.0.0.1', b.port))
        for f in [b._subscriber, b._publisher]:
            self.assertEqual(f.getpeername(), ('127.0.0.1', b.port))
        self.assertNotEqual(b._subscriber.getsockname(), b._publisher.getsockname())
        event = dict(label='doorbell', description='Qapı zəngi', score=.723, long='ab'*400)
        b.publish(event)
        self.assertEqual(q.get(timeout=1), event)
        with self.assertRaises(ValueError):
            b.publish(dict(f=float('nan')))
        with self.assertRaises(ValueError):
            b.publish(dict(too='1' * 5000))
        with concurrent.futures.ThreadPoolExecutor(6) as ex:
            list(ex.map(b.publish, [{'id':i} for i in range(100)]))
        self.assertEqual(sorted(q.get(timeout=1)['id'] for _ in range(100)), list(range(100)))
        self.assertTrue(q.empty())
        b.close()
        self.assertFalse(b.ready)
        with self.assertRaises(ConnectionError):
            b.publish({})
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', b.port), timeout=0.2)

    def test_lost_subscriber(self):
        q = queue.Queue()
        b = Bus(q.put).start()
        self.addCleanup(b.close)
        b._subscriber.shutdown(socket.SHUT_RDWR)
        self.assertTrue(b._stopped.wait(1))
        with self.assertRaises(ConnectionError):
            b.publish({'label':'doorbell'})
        self.assertTrue(q.empty())


@unittest.skipUnless(mqtt, 'Independent Paho client not installed')
class PahoTest(unittest.TestCase):
    def setUp(self):
        self.broker = _Broker()
        self.addCleanup(self.broker.close)

    def connect(self, role, correct=True):
        opened, codes = threading.Event(), []
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='Paho'+role,
                        clean_session=True, protocol=mqtt.MQTTv311, reconnect_on_failure=False)
        c.username_pw_set(role,self.broker.secret if correct else b'bad-secret')
        def connected(client, userdata, flags, reason, props):
            codes.append(reason.is_failure)
            opened.set()
        c.on_connect = connected
        c.connect(*self.broker.server_address, keepalive=15)
        c.loop_start()
        self.addCleanup(c.loop_stop)
        self.addCleanup(c.disconnect)
        self.assertTrue(opened.wait(1))
        self.assertEqual(codes, [not correct])
        return c

    def test_auth(self):
        self.connect('pub', correct=False)
        self.assertEqual(self.broker.peers, {})

    def test_subscribe_and_publish(self):
        pub = self.connect('pub')
        topic = 'homesound/events'
        pub.publish(topic,'old',qos=0,retain=False).wait_for_publish(1)
        time.sleep(.04)
        sub = self.connect('sub')
        items, subscribed = queue.Queue(), threading.Event()
        sub.on_subscribe = lambda *args:subscribed.set()
        sub.on_message = lambda c,u,m:items.put((m.topic,m.payload,m.qos,m.retain))
        sub.subscribe(topic, qos=0)
        self.assertTrue(subscribed.wait(1))
        body = json.dumps({'label':'doorbell','name':'qapı zəngi','id':'3'*200}, ensure_ascii=False).encode()
        pub.publish(topic,body,qos=0,retain=False).wait_for_publish(1)
        self.assertEqual(items.get(timeout=1), (topic,body,0,False))
        self.assertTrue(items.empty())
        pub.publish(topic,body,qos=0,retain=True).wait_for_publish(1)
        with self.assertRaises(queue.Empty):
            items.get(timeout=.1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
