"""No board or network account. The MQTT integration uses the real private broker."""

import json
import time
import uuid
from datetime import datetime
from unittest.mock import Mock, patch

import pytest

import air
import bridge


@pytest.fixture
def link():
    app = bridge.Link()
    app.watch.send = Mock()
    try:
        yield app
    finally:
        app.bus.close()
        app.watch.close()


def test_real_mqtt_schema_and_idempotence(link):
    link.bus.start()
    cursor = link.cursor
    link.publish(2, 0.91)
    deadline = time.monotonic() + 3
    while not link.queue and time.monotonic() < deadline:
        time.sleep(0.01)
    events = link.snapshot(after=cursor)["events"]
    assert len(events) == 1
    msg = json.loads(json.dumps(events[0], allow_nan=False))
    assert set(msg) == {
        "seq",
        "label",
        "label_id",
        "score",
        "model_version",
        "timestamp_utc",
        "event_id",
        "class_map_version",
    }
    assert (msg["label_id"], msg["label"], msg["score"]) == (2, "doorbell", 0.91)
    assert msg["model_version"] == "D0-243-BalansFon-live"
    assert msg["class_map_version"] == "5class-v1"
    assert uuid.UUID(msg["event_id"]).version == 4
    assert datetime.fromisoformat(msg["timestamp_utc"].replace("Z", "+00:00")).tzinfo
    link.receive(msg)
    link.receive(dict(msg, seq=msg["seq"] + 1))
    assert len(link.queue) == 1
    link.watch.send.assert_called_once_with(msg)
    assert not link.snapshot()["events"]
    assert not link.snapshot(after=msg["seq"])["events"]


def test_other_and_per_class_exact_cooldown(link):
    link.bus = Mock(ready=True)
    link.bus.publish.side_effect = link.receive
    clock = Mock()
    with patch.object(bridge, "time", clock):
        clock.time_ns.return_value = 1_000_000
        clock.monotonic.return_value = 100
        with pytest.raises(ValueError):
            link.pc(dict(live=True, label=0, score=1))
        link.bus.publish.assert_not_called()
        link.watch.send.assert_not_called()
        assert link.cooldowns == {}
        link.publish(2, 0.90)
        link.publish(3, 0.85)
        clock.monotonic.return_value = 104.999
        link.publish(2, 0.98)
        assert not link.snapshot(after=0)["events"]
        clock.monotonic.return_value = 105.0
        link.publish(2, 0.90)
        assert [event["label_id"] for _, event in link.queue] == [2, 3, 2]
        assert link.watch.send.call_count == 3


def test_stale_delivery_after_disconnect(link):
    link.bus = Mock(ready=True)
    link.publish(4, 0.75)
    old = link.bus.publish.call_args.args[0]
    with patch.object(bridge, "time") as clock:
        clock.monotonic.return_value = time.monotonic() + 4
        link.receive(old)
    assert not link.queue and not link.pending
    link.watch.send.assert_not_called()


def test_renewed_wifi_session_discards_old_frames(tmp_path):
    # Only exercise the receiver queue. No socket, microphone or real key.
    rx = air.Air("192.168.1.10", tmp_path / "mock")
    rx.set_key(bytes(range(32)))
    peer = ("192.168.1.11", air.BOARD_PORT)

    def push(challenge, seq, now):
        data = b"HSA1" + challenge + seq.to_bytes(4, "little") + bytes(676)
        with rx._condition:
            rx._frame(data, peer, now)

    now = time.monotonic()
    rx._running = True
    rx.begin()
    old, fresh = b"a" * 16, b"b" * 16
    rx._last_reply = now
    rx._candidates[old] = (now, peer, b"1" * 16)
    push(old, 12, now)
    assert len(rx._frames) == 1
    rx._candidates[fresh] = (now + 0.01, peer, b"2" * 16)
    push(fresh, 0, now + 0.01)
    push(old, 13, now + 0.02)
    push(fresh, 0, now + 0.03)
    assert len(rx._frames) == 1
    assert rx.read(0)[20:36] == fresh
    push(fresh, 1, now + 0.04)
    rx.end()
    rx.begin()
    assert rx.read(0) is None
    assert rx.status()["packets"] == 0
    rx.close()
