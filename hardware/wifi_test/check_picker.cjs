'use strict';
// Node 18+. Run only with trusted, compiled setup pages. No hardware is opened.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {webcrypto} = require('node:crypto');
const {runInNewContext} = require('node:vm');

async function testPicker(file) {
  const html = readFileSync(file, 'utf8');
  const script = html.match(/<script>([\s\S]*?)<\/script>/);
  assert.ok(script, 'Missing compiled setup script');
  const tags = html.slice(0, script.index).matchAll(/<[^>]+\sid="([^"]+)"[^>]*>/g);
  const ui = Object.fromEntries([...tags].map(([tag, id]) =>
    [id, {id, hidden: tag.includes(' hidden'), disabled: false, style: {}}]));
  const nav = Array.from({length: 4}, () => ({querySelector: () => ({})}));
  const document = {querySelectorAll: q => q === '[id]' ? Object.values(ui) : nav};

  const writes = [];
  let calls = 0, opens = 0, closes = 0;
  const port = {
    getInfo: () => ({usbVendorId: 0x10c4}),
    async open(opts) { assert.equal(opts.baudRate, 921600); opens++; },
    async setSignals() {},
    async close() { closes++; },
    writable: {getWriter: () => ({
      async write(bytes) { writes.push(new TextDecoder().decode(bytes).trim()); },
      releaseLock() {}
    })},
    readable: {getReader: () => ({
      async read() {
        // W4 responds to Q and times out when asked for a Wi-Fi version.
        return writes.at(-1) === 'Q' ? {value: new TextEncoder().encode('HS_IDLE\n')} : null;
      },
      async cancel() {},
      releaseLock() {}
    })}
  };
  const serial = {async requestPort(options) {
    calls++;
    assert.equal(options.filters[0].usbVendorId, 0x10c4);
    if (calls === 1) throw new DOMException('Cancelled', 'NotFoundError');
    return port;
  }};
  const page = {
    document, navigator: {serial}, isSecureContext: true, location: {hostname: '127.0.0.1'},
    addEventListener() {}, crypto: webcrypto, console, DOMException, ReadableStream, WritableStream,
    TextEncoder, TextDecoder, AbortController, AbortSignal, performance, atob, btoa, URL,
    setTimeout, clearTimeout
  };
  page.window = page.self = page.top = page;
  runInNewContext(script[1], page, {filename: file, timeout: 3000});
  assert.equal(ui.main.textContent, 'COM portunu seç');
  await ui.main.onclick();
  assert.equal(calls, 1);
  assert.equal(opens, 0);
  assert.equal(ui.main.textContent, 'Portu yenidən seç');
  assert.equal(ui.main.disabled, false);
  await ui.main.onclick();
  assert.deepEqual([calls, opens, closes], [2, 1, 1], ui.description.textContent);
  assert.deepEqual(writes, ['Q', 'V']);
  assert.equal(ui.main.textContent, 'Nüsxəni saxla');
  assert.equal(ui.main.disabled, false);
  assert.equal(ui.main.hidden, false);
  assert.equal(ui.back.textContent, 'Portu burax');
  assert.equal(ui.back.hidden, false);
  await ui.back.onclick();
  assert.equal(ui.main.textContent, 'COM portunu seç');
  console.log('PASS', file, 'picker, cancellation, retry, W4 backup prompt and release');
}

const pages = process.argv.slice(2);
if (!pages.length) throw new Error('Usage: node check_picker.cjs setup.html [setup.html ...]');
Promise.all(pages.map(testPicker)).catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
