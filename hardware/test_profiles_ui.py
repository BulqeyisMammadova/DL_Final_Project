"""Run all Balans+Fon modes on the bundled WAV. Only temporary local services."""
import os
from pathlib import Path
import test_watch_path as base


def run(pc, phone, https):
    from playwright.sync_api import sync_playwright, expect
    errors = []
    samples = Path(__file__).parent/'pc'/'doorbell.wav'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/tmp/chromium'),
                                     headless=True, args=['--disable-dev-shm-usage'])
        try:
            page = browser.new_page(viewport={'width':1280, 'height':930})
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(
                (pc, 'blob:', 'data:')) else route.abort())
            page.goto(pc)
            expect(page.locator('#open')).to_be_enabled(timeout=10000)
            expect(page.locator('#liveMode')).to_be_checked()
            for w in [1280, 393, 1024, 1280]:
                page.set_viewport_size({'width':w, 'height':930})
                expect(page.locator('.profiles')).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            if os.getenv('HS_BF_CAPTURE'):
                page.locator('main').screenshot(path=os.environ['HS_BF_CAPTURE'])
            for profile in ('live','validation'):
                if profile=='validation':
                    page.click('#validationMode')
                expect(page.locator('#'+profile+'Mode')).to_be_checked()
                expect(page.locator('#label')).to_have_text('Səs gözlənilir')
                with page.expect_file_chooser() as picker:
                    page.click('#open')
                picker.value.set_files(str(samples))
                expect(page.locator('#state')).to_have_text('Təhlil bitdi',timeout=15000)
                expect(page.locator('#label')).to_have_text('Qapı zəngi')
                assert page.locator('#trackLog li').count()==1
                print('Doorbell WAV',profile,page.inner_text('#pct'))
            page.reload()
            expect(page.locator('#open')).to_be_enabled(timeout=10000)
            expect(page.locator('#liveMode')).to_be_checked()
            expect(page.locator('#validationMode')).not_to_be_checked()
            assert b'"last":0' in base.call(pc,'state',{'live':False})
            https.assert_not_called()
            assert not errors,errors
        finally:
            browser.close()


if __name__=='__main__':
    base.run=run
    base.main()
