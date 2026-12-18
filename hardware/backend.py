"""Container-only local event backend. No firmware, LAN listener or user profile."""

import argparse
import json
import threading
import time
from contextlib import ExitStack, contextmanager
from http.client import HTTPConnection

from bridge import Link, LocalHTTP, handler

HOST = "127.0.0.1"


@contextmanager
def backend():
    with ExitStack() as stack:
        link = Link()
        stack.callback(link.watch.close)
        stack.callback(link.bus.close)
        link.bus.start()

        # One loopback server per role, both on OS-assigned ports.
        def listen(pc):
            base = handler(link, "/", {}, pc)

            class LocalAPI(base):
                def do_POST(self):
                    if self.path not in ("/state", "/ping"):
                        return self.send(404)
                    return super().do_POST()

            server = LocalHTTP((HOST, 0), LocalAPI)
            stack.callback(server.server_close)
            threading.Thread(
                target=server.serve_forever, args=(0.05,), daemon=True
            ).start()
            stack.callback(server.shutdown)
            return server.server_port

        yield listen(True), listen(False)


def request(port, path, obj=None):
    conn = HTTPConnection(HOST, port, timeout=3)
    try:
        headers = {
            "Origin": f"http://{HOST}:{port}",
            "Content-Type": "application/json",
        }
        conn.request(
            "POST" if obj is not None else "GET",
            path,
            json.dumps(obj) if obj is not None else None,
            headers,
        )
        reply = conn.getresponse()
        if reply.status != 200:
            raise RuntimeError(f"HTTP {reply.status}")
        return json.loads(reply.read())
    finally:
        conn.close()


def smoke(pc, phone):
    before = request(phone, "/events")
    if not before["mqtt"] or before["events"]:
        raise RuntimeError("Unexpected initial state")
    sent = request(pc, "/ping", {})["seq"]
    end = time.monotonic() + 3
    while time.monotonic() < end:
        events = request(phone, f"/events?after={before['cursor']}")["events"]
        if events:
            break
        time.sleep(0.02)
    if (
        len(events) != 1
        or events[0]["seq"] != sent
        or events[0].get("test") is not True
    ):
        raise RuntimeError("Missing or duplicate MQTT test event")
    ack = request(phone, f"/events?after={sent}&checked={sent}")
    state = request(pc, "/state", {"live": False})
    if ack["events"] or state["checked"] != sent or not state["mqtt"]:
        raise RuntimeError("Receipt or replay failure")
    print("PASS HTTP -> MQTT -> HTTP -> receipt, no replay", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    with backend() as (pc, phone):
        if parser.parse_args().smoke:
            smoke(pc, phone)
        else:
            print(f"Loopback PC {pc}, events {phone}", flush=True)
            threading.Event().wait()
