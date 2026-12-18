"""Test desktop controls, QR privacy, local MQTT and opt-in system alerts.

Run with python3 -B test_watch_path.py. Requires Playwright, Chromium
(CHROMIUM or /tmp/chromium), Pillow and libzbar. Uses temporary settings,
loopback TCP and a mocked HTTPS client. No UDP, live credentials or device.
"""
import http.client
import ipaddress
import json
import os
import re
import tempfile
from unittest.mock import patch
from urllib.parse import urlsplit

import air
import bridge
from test_air_path import HOST, scan_qr, wait_text


def call(base, route, payload=None, expected=200, origin=None):
    server = urlsplit(base)
    assert server.hostname == HOST
    client = http.client.HTTPConnection(HOST, server.port, timeout=3)
    try:
        headers = {'Origin': origin or 'http://' + server.netloc,
                   'Content-Type': 'application/json'}
        client.request('GET' if payload is None else 'POST', server.path + route,
                       None if payload is None else json.dumps(payload), headers)
        reply = client.getresponse()
        body = reply.read()
        assert reply.status == expected, (route, reply.status)
        return body
    finally:
        client.close()


def run(pc, phone, https):
    from playwright.sync_api import sync_playwright
    errors = []
    requests = []
    connection = https.return_value
    response = connection.getresponse.return_value
    response.status = 200

    def intercept(route):
        url = route.request.url
        if url.startswith((pc, phone, 'blob:', 'data:')):
            requests.append(url)
            route.continue_()
        else:
            errors.append('Unexpected external request')
            route.abort()

    def state(**event):
        msg = dict(live=True, **event)
        return json.loads(call(pc, 'state', msg))

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM', '/tmp/chromium'),
                                    headless=True, args=['--disable-dev-shm-usage'])
        try:
            desk = browser.new_page(viewport={'width': 1360, 'height': 950})
            mobile = browser.new_page(viewport={'width': 393, 'height': 820},
                                      is_mobile=True, has_touch=True)
            for page in (desk, mobile):
                page.set_default_timeout(9000)
                page.route('**/*', intercept)
                page.on('pageerror', lambda e: errors.append(str(e)))
            desk.goto(pc)
            wait_text(desk, '#scores', 'Hədd 50%')
            desk.wait_for_selector('#liveMode:enabled', state='attached')
            assert desk.is_checked('#liveMode')
            meters=desk.locator('#scores .meter')
            assert 'Hədd 75%' in meters.nth(4).inner_text()
            assert 'Hədd 85%' in meters.nth(3).inner_text()
            assert 'Hədd 90%' in meters.nth(2).inner_text()
            assert '3+ zərbə' in meters.nth(1).inner_text()
            assert desk.inner_text('#profileTitle')=='Canlı'
            desk.click('#validationMode')
            assert desk.is_checked('#validationMode')
            assert 'Hədd 60%' in meters.nth(2).inner_text()
            assert 'zərbə' not in meters.nth(1).inner_text()
            assert desk.inner_text('#profileTitle')=='Model hədləri'
            assert 'Hədd 50%' in meters.nth(1).inner_text()
            assert 'Hədd 85%' in meters.nth(3).inner_text()
            assert 'Hədd' not in meters.nth(4).inner_text()
            desk.click('#liveMode')
            assert 'Hədd 75%' in meters.nth(4).inner_text()
            assert 'Hədd 90%' in meters.nth(2).inner_text()
            assert '3+ zərbə' in meters.nth(1).inner_text()
            screen = browser.new_page(viewport={'width': 1280, 'height': 800})
            screen.set_default_timeout(6500)
            screen.on('pageerror', lambda e: errors.append(str(e)))
            screen.route('**/*', intercept)
            screen.goto(pc+'display.html')
            screen.wait_for_selector('.live.waiting')
            call(phone, 'screen', expected=404)
            call(phone, 'display.html', expected=404)
            wait_text(screen,'.mobile h2','Səs gözlənilir')
            assert state()['watch'] == dict(status='off', enabled=False, label=0)
            call(pc, 'watch.svg', expected=404)
            call(pc, 'watch', {'action': 'test'}, 400)
            call(pc, 'watch', {'action': 'prepare'}, 403, origin='http://' + urlsplit(phone).netloc)
            call(phone, 'watch', {'action': 'prepare'}, 404)
            call(phone, 'watch.svg', expected=404)

            desk.click('#wsPanel > summary')
            desk.click('#wsPairHelp > summary')
            desk.wait_for_selector('#wsQr')
            desk.wait_for_function('document.querySelector("#wsQr").naturalWidth > 0')
            topic = desk.text_content('#wsTopic')
            assert re.fullmatch(r'hs-[a-f0-9]{32}', topic)
            assert scan_qr(desk.locator('#qr').screenshot()) == phone
            with_topic = scan_qr(desk.locator('#wsQr').screenshot())
            assert with_topic == phone + '#watch=' + topic
            mobile.goto(with_topic)
            mobile.wait_for_selector('#setupWatch[open]')
            assert mobile.url == phone
            assert mobile.input_value('#watchCode') == topic
            mobile.click('#watchDone')
            mobile.goto(with_topic)
            mobile.wait_for_selector('#setupWatch[open]')
            assert mobile.input_value('#watchCode') == topic
            mobile.click('#watchDone')
            mobile.click('[data-preview="2"]')
            assert mobile.inner_text('.demo') == 'Önizləmə'
            mobile.click('#ack')
            assert mobile.inner_text('#total') == '0 hadisə'
            assert desk.is_disabled('#wsEnable')
            for consent in (False, 1, 'true'):
                call(pc, 'watch', dict(action='enable', consent=consent, topic=topic), 400)
            call(pc, 'watch', dict(action='enable', consent=True, topic='wrong'), 400)
            call(phone, 'watch', dict(action='enable', consent=True, topic=topic), 404)
            assert not state()['watch']['enabled']
            https.assert_not_called()
            print('Desktop-only controls, QR fragment and explicit consent passed.')

            response.read.return_value = json.dumps(dict(event='message', topic=topic)).encode()
            desk.check('#wsAgree')
            desk.click('#wsEnable')
            desk.wait_for_selector('#wsTest')
            assert state()['watch']['status'] == 'ready'
            call(pc, 'watch', {'action': 'rotate'}, 400)
            # A normal connection check traverses the broker but never sends a watch alert.
            mobile.goto(phone)
            desk.wait_for_selector('#ping:enabled')
            desk.click('#ping')
            wait_text(desk, '#testResult', 'təsdiqlədi')
            https.assert_not_called()
            assert desk.locator('#wsExamples button:enabled').count() == 4
            call(pc, 'watch', dict(action='test', sample=True), 400)
            call(pc, 'watch', dict(action='style', style='custom'), 400)
            desk.select_option('#wsStyle','simple')
            wait_text(desk, '.wsSound[data-sound="2"] strong', 'QAPI ZƏNGİ')
            desk.select_option('#wsStyle','emoji')
            wait_text(desk,'.wsSound[data-sound="2"] strong','🔔')
            desk.click('#wsTest')
            wait_text(desk, '#wsOutput', 'ntfy qəbul etdi')
            assert json.loads(connection.request.call_args.kwargs['body'])['title'] == 'SINAQ · 🔔 🚪 🚨 👶'
            assert desk.is_disabled('#wsTest')
            assert desk.locator('#wsExamples button:disabled').count()==4
            assert state()['watch'] == dict(status='accepted', enabled=True, label=0)
            print('Local MQTT ping and opt-in test remained separate.')

            before = json.loads(call(phone, 'events'))['cursor']
            state(label=1, score=.999)
            state(label=2, score=.89999)
            state(label=4, score=.74999999, profile='live')
            state(label=3, score=.84999999, profile='live')
            assert state()['last'] == 0 and connection.request.call_count == 1
            state(label=1, score=.95, profile='live', knock=dict(hits=3, spanMs=1300, maxGapMs=800, supportMs=480))
            wait_text(mobile, '#alarm h1', 'Qapı döyülür')
            wait_text(screen,'.mobile h2','Qapı döyülür')
            wait_text(screen,'.display b','Qapı döyülür')
            assert not screen.is_visible('#wrist')
            screen.click('#concept')
            assert screen.is_visible('#wrist .hs-panel')
            wait_text(desk, '#wsOutput', 'Qapı döyülür')
            assert state()['watch'] == dict(status='accepted', enabled=True, label=1)
            assert connection.request.call_count == 2
            sent = json.loads(connection.request.call_args.kwargs['body'])
            assert sent['topic'] == topic and sent['title'] == '🚪 Qapı döyülür'
            assert set(sent) == {'topic', 'title', 'priority', 'message'}
            data = call(phone, 'events?after=' + str(before))
            assert topic.encode() not in data and b'watch' not in data
            assert [item['label'] for item in json.loads(data)['events']] == ['door_knock']
            assert json.loads(data)['events'][0]['model_version']=='D0-243-BalansFon-live'
            assert all(topic not in url for url in requests)
            print('Confirmed knock traversed MQTT, phone and mock HTTPS. No topic in LAN requests.')

            assert screen.inner_text('.display b')=='🚪 Qapı döyülür'
            desk.select_option('#wsStyle','simple')
            wait_text(desk,'.wsSound[data-sound="2"] strong','QAPI ZƏNGİ')
            desk.click('#wsDisable')
            desk.wait_for_selector('#wsEnable')
            assert not state()['watch']['enabled'] and not desk.is_checked('#wsAgree')
            state(label=2, score=.90)
            wait_text(mobile, '#alarm h1', 'Qapı zəngi çalır')
            wait_text(screen,'.display b','QAPI ZƏNGİ')
            assert screen.is_visible('#wrist .hs-ring')
            assert screen.inner_text('.display b')=='QAPI ZƏNGİ'
            assert connection.request.call_count == 2
            assert json.loads(call(pc, 'watch', {'action':'prepare'}))['topic'] == topic
            assert json.loads(call(pc, 'watch', {'action':'rotate'}))['topic'] != topic
            call(pc, 'watch', dict(action='enable', consent=True, topic=topic), 400)
            assert not errors, errors
            print('After disable, phone kept receiving events locally. Old subscription rejected after rotation.')
        finally:
            browser.close()


def main():
    loopback = ipaddress.ip_network('127.0.0.0/8')
    with tempfile.TemporaryDirectory(prefix='hs-watch-qa-') as tmp, \
            patch.dict(os.environ, LOCALAPPDATA=tmp, HOME=tmp, USERPROFILE=tmp), \
            patch.object(air, 'PRIVATE', air.PRIVATE + [loopback]), \
            patch.object(bridge, 'PRIVATE', bridge.PRIVATE + [loopback]), \
            patch.object(air.Air, 'start'), \
            patch.object(bridge.win_access, 'PHONE_PORTS', ()), \
            patch('watchpush.http.client.HTTPSConnection') as https:
        link, lan, desk, pc, phone = bridge.start(HOST)
        try:
            run(pc, phone, https)
        finally:
            for server in (desk, lan):
                server.shutdown()
                server.server_close()
            link.watch.close()
            link.air.close()
            link.bus.close()


if __name__ == '__main__':
    main()
