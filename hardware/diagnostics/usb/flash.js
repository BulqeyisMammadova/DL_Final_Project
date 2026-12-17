// ESP8266-specific Web Serial adapter for esptool-js 0.7.1.
// The page must save the verified snapshot and get explicit confirmation
// before calling programFlash. No operation in this module erases the full chip.
import { ESPLoader, Transport } from 'esptool-js';
import { md5 } from '@noble/hashes/legacy';
import { sha256 } from '@noble/hashes/sha2';
import { bytesToHex } from '@noble/hashes/utils';

const SIZE = 4 * 1024 * 1024;
const CHUNK = 65536;
const IMAGE_SHA = '61e7128cce7d5ee6a25920b89573fab010fc1d0c567a637d0310b6f4f675023a';
const digest = bytes => bytesToHex(md5(bytes)); // Stub protocol integrity only
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const noop = () => {};
const sessions = new WeakMap();

function requireState(session, phase) {
  const state = sessions.get(session);
  if (!state || state.phase !== phase) throw new Error('Lövhəni yenidən qoş və ehtiyat nüsxəni yoxla.');
  return state;
}

async function identify(loader) {
  if (loader.chip?.CHIP_NAME !== 'ESP8266' || loader.secureDownloadMode ||
      await loader.chip.getChipDescription(loader) !== 'ESP8266EX') {
    throw new Error('ESP8266EX təsdiqlənmədi. Yazma dayandırıldı.');
  }
  return loader.chip.readMac(loader);
}

async function verifyDevice(state) {
  const { loader, identity } = state;
  if (!loader.IS_STUB || await identify(loader) !== identity)
    throw new Error('Cihaz dəyişib və ya yenidən başlayıb. Qoşulmanı təkrarla.');
  if (await loader.detectFlashSize() !== '4MB')
    throw new Error('4 MB flash yaddaş təsdiqlənmədi. Yazma dayandırıldı.');
}

async function release(loader) {
  if (!loader) return;
  const t = loader.transport;
  if (!t.device.readable && !t.device.writable) return;
  try {
    // Explicit EN pulse. Both before and after reset IO0 must be high.
    await t.setSignals(false, true);
    await sleep(120);
    await t.setSignals(false, false);
    await sleep(100);
  } finally {
    await t.disconnect();
  }
}

async function start(session, state, rate) {
  const transport = new Transport(session.port, false);
  const loader = new ESPLoader({
    transport, baudrate: rate, romBaudrate: 115200,
    terminal: { clean:noop, write:noop, writeLine:noop },
    serialOptions: { bufferSize: 65536, flowControl: 'none' }
  });
  state.loader = loader;
  loader.FLASH_READ_TIMEOUT = 7000; // Per packet. The full read takes minutes.
  await loader.connect('default_reset', 4);
  const identity = await identify(loader);
  if (state.identity && identity !== state.identity) throw new Error('Lövhə dəyişib. Yenidən qoş.');
  state.identity = identity;
  // ESP8266 has no discrete MISO/MOSI length registers. In 0.7.1 a
  // zero placeholder needs to be null to select the SPI_USR1 path.
  loader.chip = Object.assign(Object.create(loader.chip), {
    SPI_MOSI_DLEN_OFFS: null, SPI_MISO_DLEN_OFFS: null
  });
  await loader.runStub();
  if (rate !== 115200) await loader.changeBaud();
  await verifyDevice(state);
  session.baudrate = transport.baudrate;
}

export async function connectFlash(port, progress = noop) {
  if (!port || port.readable || port.writable)
    throw new Error('COM portunu istifadə edən qrafiki və digər proqramları bağla.');
  const info = port.getInfo();
  if (info.usbVendorId != null && info.usbVendorId !== 0x10c4)
    throw new Error('Bu USB adapteri CP2102 deyil. NodeMCU-ya aid portu seç.');
  const session = { port, chip: 'ESP8266EX', size: SIZE, baudrate: 115200 };
  const state = { phase: 'connecting', loader:null, identity:null };
  try {
    progress(0.04, 'ESP8266EX axtarılır…');
    try {
      await start(session, state, 230400);
    } catch (e) {
      if (!state.identity || !state.loader?.IS_STUB) throw e;
      progress(0.5, 'USB sürəti 115200-ə endirilir…');
      await release(state.loader);
      await sleep(200);
      await start(session, state, 115200);
    }
    state.phase = 'ready';
    sessions.set(session, state);
    progress(1, 'ESP8266EX · 4 MB təsdiqləndi');
    return session;
  } catch (error) {
    await release(state.loader).catch(noop);
    throw error;
  }
}

export async function backupFlash(session, progress = noop) {
  const state = requireState(session, 'ready');
  state.phase = 'reading';
  const bytes = new Uint8Array(SIZE);
  try {
    await verifyDevice(state);
    let retries = 2;
    for (let startAt = 0; startAt < SIZE;) {
      const { loader } = state;
      try {
        const block = await loader.readFlash(startAt, CHUNK, (_packet, n) => {
          progress(0.97 * Math.min(startAt + n, SIZE) / SIZE, 'Ehtiyat nüsxə çıxarılır · ' + session.baudrate + ' baud');
        });
        // esptool-js returns the data without consuming the stub's MD5 trailer.
        const trailer = await loader.transport.read(7000);
        if (block.length !== CHUNK || trailer.length !== 16 || digest(block) !== bytesToHex(trailer))
          throw new Error('Yaddaş bloku yoxlamadan keçmədi.');
        bytes.set(block, startAt);
        startAt += CHUNK;
      } catch (e) {
        if (!retries-- || state.phase !== 'reading') throw e;
        progress(0.97 * startAt / SIZE, 'USB oxunuşu təkrarlanır…');
        await release(loader);
        await sleep(200);
        await start(session, state, 115200);
      }
    }
    progress(0.98, '4 MB yaddaş nüsxə ilə müqayisə olunur…');
    const expected = digest(bytes);
    if (await state.loader.flashMd5sum(0, SIZE) !== expected)
      throw new Error('Ehtiyat nüsxə lövhə ilə uyğun gəlmir. Yazma dayandırıldı.');
    state.backupDigest = expected;
    state.phase = 'verified';
    progress(1, 'Ehtiyat nüsxə yoxlanıldı · 4 MB');
    return bytes;
  } catch (e) {
    state.phase = 'failed';
    throw e;
  }
}

export async function programFlash(session, firmware, progress = noop) {
  const state = requireState(session, 'verified');
  if (!(firmware instanceof Uint8Array) || firmware.length !== 282560)
    throw new Error('W4 proqram faylı yanlışdır.');
  const image = firmware.slice();
  if (bytesToHex(sha256(image)) !== IMAGE_SHA)
    throw new Error('W4 proqramı SHA-256 yoxlamasından keçmədi.');
  state.phase = 'writing';
  try {
    const { loader } = state;
    progress(0.01, 'Cihaz və ehtiyat nüsxə yoxlanılır…');
    await verifyDevice(state);
    if (await loader.flashMd5sum(0, SIZE) !== state.backupDigest)
      throw new Error('Yaddaş ehtiyat nüsxədən sonra dəyişib. Yazma dayandırıldı.');
    await loader.writeFlash({
      fileArray: [{ data: image, address: 0 }],
      flashMode: 'keep', flashSize: 'keep', flashFreq: 'keep',
      eraseAll: false, compress: true, calculateMD5Hash: digest,
      reportProgress: (_, sent, total) => progress(0.05 + 0.91 * sent / total,
        sent === total ? 'Yazılmış proqram yoxlanılır…' : 'W4 yazılır · USB-ni ayırma')
    });
    state.phase = 'complete';
    progress(1, 'W4 yazıldı və yoxlanıldı');
  } catch (e) {
    state.phase = 'failed';
    throw e;
  }
}

export async function closeFlash(session) {
  const state = sessions.get(session);
  if (!state) return;
  if (state.phase === 'writing') throw new Error('Yazma tamamlanana qədər gözlə.');
  state.phase = 'closed';
  sessions.delete(session);
  await release(state.loader);
}
