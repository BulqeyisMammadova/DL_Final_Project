"""Check watch controls, cooldown and relay diagnostics without real requests."""
import json
import os
from unittest.mock import patch
import test_watch_path as base


def run(pc, phone, https):
    from playwright.sync_api import expect, sync_playwright
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM', '/tmp/chromium'),
                                    headless=True, args=['--disable-dev-shm-usage'])
        try:
            desk = browser.new_page(viewport={'width': 1280, 'height': 920})
            desk.set_default_timeout(7000)
            desk.on('pageerror', lambda e: errors.append(str(e)))
            desk.route('**/*', lambda r: r.continue_() if r.request.url.startswith(
                (pc, phone, 'blob:', 'data:')) else r.abort())
            desk.goto(pc)
            desk.click('#wsPanel > summary')
            expect(desk.locator('#wsTopic')).not_to_have_text('')
            topic = desk.text_content('#wsTopic')
            assert desk.is_disabled('#wsProbe')
            base.call(pc, 'watch', dict(action='probe'), 400)
            base.call(phone, 'watch', dict(action='probe'), 404)
            expect(desk.locator('#wsHealth')).to_be_hidden()
            base.call(pc, 'watch', {'action': 'health'}, 400)
            base.call(phone, 'watch', {'action': 'health'}, 404)
            https.assert_not_called()
            assert not desk.is_visible('#wsQr')
            expect(desk.locator('#wsStyle')).to_have_value('symbol')
            expect(desk.locator('.wsPreview strong')).to_have_text([
                '♫ Qapı zəngi çalır', '✊ Qapı döyülür', '⏰ Siqnal səslənir', '☹ Körpə ağlayır'])
            conn = https.return_value
            conn.getresponse.return_value.status = 200
            conn.getresponse.return_value.read.return_value = json.dumps(
                dict(topic=topic, event='message')).encode()
            desk.check('#wsAgree')
            desk.click('#wsEnable')
            desk.wait_for_selector('#wsProbe:enabled')
            if os.getenv('HS_CHECK_PNG'):
                desk.locator('#wsPanel').screenshot(path=os.environ['HS_CHECK_PNG'])
            desk.select_option('#wsPick2', 'emoji_body')
            expect(desk.locator('#wsStyle')).to_have_value('mixed')
            expect(desk.locator('#wsPick2').locator('..').locator('.wsPreview span')).to_have_text('🔔 HomeSound')
            desk.select_option('#wsPick4', 'simple')
            expect(desk.locator('#wsPick4').locator('..').locator('strong')).to_have_text('KÖRPƏ AĞLAYIR')
            base.wait_text(desk, '#wsSave', 'Seçim saxlandı')
            assert not conn.request.called
            desk.click('#wsProbe')
            base.wait_text(desk, '#wsOutput', 'ntfy qəbul etdi')
            assert conn.request.call_count == 1
            payload = json.loads(conn.request.call_args.kwargs['body'])
            assert payload['title'] == 'SINAQ ♫ ✊ ⏰ ☹'
            assert payload['message'].startswith('TEST ♫ ✊ ⏰ ☹')
            assert desk.is_disabled('#wsTest') and desk.is_disabled('#wsProbe')
            desk.reload()
            if not desk.is_visible('#wsPick2'):
                desk.click('#wsPanel > summary')
            expect(desk.locator('#wsPick2')).to_have_value('emoji_body')
            assert desk.input_value('#wsPick4') == 'simple'
            assert desk.input_value('#wsStyle') == 'mixed'
            base.wait_text(desk, '#wsOutput', 'ntfy qəbul etdi')
            expect(desk.locator('#wsTest')).to_be_disabled()
            expect(desk.locator('#wsProbe')).to_be_disabled()
            expect(desk.locator('#wsHealth')).to_be_enabled()
            conn.getresponse.return_value.read.return_value = b'{"healthy":true}'
            desk.click('#wsHealth')
            expect(desk.locator('#wsHealthOut')).to_contain_text('ntfy əlçatandır')
            assert [call.args[:2] for call in conn.request.call_args_list] == [
                ('POST', '/'), ('GET', '/v1/health')]
            expect(desk.locator('#wsOutput')).to_contain_text('ntfy qəbul etdi')
            desk.select_option('#wsStyle', 'plain')
            for select in desk.locator('#wsExamples select').all():
                expect(select).to_have_value('plain')
            desk.click('#wsDisable')
            expect(desk.locator('#wsEnable')).to_be_visible()
            expect(desk.locator('#wsHealth')).to_be_hidden()
            if desk.is_visible('#wsHealthOut'):
                expect(desk.locator('#wsHealthOut')).to_be_empty()
            assert conn.request.call_count == 2
            assert not errors, errors
            print('Watch picker, consent, two fields, reload cooldown and health check passed.')
        finally:
            browser.close()


if __name__ == '__main__':
    with patch.object(base, 'run', run):
        base.main()
