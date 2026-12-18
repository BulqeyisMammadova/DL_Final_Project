"""Check Bark controls, saved styles and error reporting with mocked HTTPS."""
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
            expect(desk.locator('#wsKey')).to_be_enabled()
            assert desk.locator('#wsTest, #wsProbe, #wsHealth').count() == 0
            for action in ('probe', 'health', 'test'):
                base.call(pc, 'watch', dict(action=action), 400)
                base.call(phone, 'watch', dict(action=action), 404)
            https.assert_not_called()
            desk.check('#wsAgree')
            assert desk.is_disabled('#wsEnable')
            desk.fill('#wsKey', base.FAKE_KEY)
            desk.click('#wsReveal')
            expect(desk.locator('#wsKey')).to_have_attribute('type', 'text')
            desk.click('#wsPanel > summary')
            expect(desk.locator('#wsKey')).to_have_attribute('type', 'password')
            desk.click('#wsPanel > summary')
            desk.click('#wsEnable')
            desk.wait_for_selector('#wsDisable')
            assert desk.input_value('#wsKey') == ''
            desk.click('.wsSymbols > summary')
            expect(desk.locator('#wsStyle')).to_have_value('plain')
            expect(desk.locator('.wsPreview strong')).to_have_text([
                'Qapı zəngi çalır', 'Qapı döyülür', 'Siqnal səslənir', 'Körpə ağlayır'])
            desk.select_option('#wsStyle', 'symbol')
            expect(desk.locator('.wsPreview strong')).to_have_text([
                '♫ Qapı zəngi çalır', '✊ Qapı döyülür', '⏰ Siqnal səslənir', '☹ Körpə ağlayır'])
            conn = https.return_value
            conn.getresponse.return_value.status = 401
            if os.getenv('HS_CHECK_PNG'):
                desk.locator('#wsPanel').screenshot(path=os.environ['HS_CHECK_PNG'])
            desk.select_option('#wsPick2', 'emoji_body')
            expect(desk.locator('#wsStyle')).to_have_value('mixed')
            expect(desk.locator('#wsPick2').locator('..').locator('.wsPreview span')).to_have_text('🔔 HomeSound')
            desk.select_option('#wsPick4', 'simple')
            expect(desk.locator('#wsPick4').locator('..').locator('strong')).to_have_text('KÖRPƏ AĞLAYIR')
            base.wait_text(desk, '#wsSave', 'Seçim saxlandı')
            https.assert_not_called()
            base.call(pc, 'state', dict(live=True, label=2, score=.95))
            base.wait_text(desk, '#wsOutput', 'BK-KEY')
            base.wait_text(desk, '#wsLast', 'Qapı zəngi çalır · Bark qəbul etmədi')
            assert conn.request.call_count == 1
            payload = json.loads(conn.request.call_args.kwargs['body'])
            assert payload['title'] == 'Qapı zəngi çalır'
            assert payload['body'].startswith('🔔 HomeSound · ')
            assert base.FAKE_KEY not in desk.inner_text('#wsPanel')
            desk.reload()
            if not desk.is_visible('#wsDisable'):
                desk.click('#wsPanel > summary')
            if not desk.is_visible('#wsPick2'):
                desk.click('.wsSymbols > summary')
            expect(desk.locator('#wsPick2')).to_have_value('emoji_body')
            assert desk.input_value('#wsPick4') == 'simple'
            assert desk.input_value('#wsStyle') == 'mixed'
            base.wait_text(desk, '#wsOutput', 'BK-KEY')
            desk.select_option('#wsStyle', 'plain')
            for select in desk.locator('#wsExamples select').all():
                expect(select).to_have_value('plain')
            desk.click('#wsDisable')
            expect(desk.locator('#wsEnable')).to_be_visible()
            expect(desk.locator('#wsLast')).to_be_empty()
            expect(desk.locator('#wsOutput')).to_be_empty()
            assert conn.request.call_count == 1
            assert not errors, errors
            print('Bark controls, mixed styles, mock rejection and reload checks passed.')
        finally:
            browser.close()


if __name__ == '__main__':
    with patch.object(base, 'run', run):
        base.main()
