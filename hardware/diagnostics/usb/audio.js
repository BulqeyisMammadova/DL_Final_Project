// Browser receiver for firmware/HomeSound8266/HomeSound8266.ino (USB mode).
// No audio device or network access. Only use bytes from the supplied port.
const RATE = 16000, SAMPLES = 320, HEADER = 20, SIZE = HEADER + 2 * SAMPLES;
const FRAMES = 500, MAGIC = [0x48, 0x53, 0x30, 0x34]; // HS04
const encode = new TextEncoder();
const decode = new TextDecoder();
const now = () => performance.now();

function riff(pcm) {
  const h = new Uint8Array(44), d = new DataView(h.buffer);
  const text = (offset, name) => h.set(encode.encode(name), offset);
  text(0, 'RIFF');
  d.setUint32(4, pcm.length + 36, true);
  text(8, 'WAVEfmt ');
  d.setUint32(16, 16, true);
  d.setUint16(20, 1, true);
  d.setUint16(22, 1, true);
  d.setUint32(24, RATE, true);
  d.setUint32(28, RATE * 2, true);
  d.setUint16(32, 2, true);
  d.setUint16(34, 16, true);
  text(36, 'data');
  d.setUint32(40, pcm.length, true);
  return new Blob([h, pcm], {type: 'audio/wav'});
}

function abortError() {
  return new DOMException('Yazı dayandırıldı.', 'AbortError');
}

// Timeouts and cancellation leave the in-flight reader to the finally block.
async function bounded(task, millis, errorText, signal) {
  if (signal?.aborted) throw abortError();
  if (millis <= 0) throw new Error(errorText);
  let timer, abort;
  try {
    const timeout = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error(errorText)), millis);
      abort = () => reject(abortError());
      signal?.addEventListener('abort', abort, {once: true});
    });
    return await Promise.race([task(), timeout]);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', abort);
  }
}

export async function record(port, {gain = 8, slot = 2, onFrame, signal} = {}) {
  gain = Number(gain);
  slot = Number(slot);
  if (!Number.isInteger(gain) || gain < 1 || gain > 32 || ![0, 1, 2].includes(slot))
    throw new Error('Gücləndirmə və ya kanal seçimi yanlışdır.');
  if (signal?.aborted) throw abortError();
  let opened = false, reader, writer, buf = new Uint8Array(0);
  const write = line => writer.write(encode.encode(line + '\n'));
  async function receive(deadline, errorText) {
    const {value, done} = await bounded(() => reader.read(), deadline - now(), errorText, signal);
    if (done) throw new Error('USB bağlantısı kəsildi. Kabeli yoxla.');
    const combined = new Uint8Array(buf.length + value.length);
    combined.set(buf);
    combined.set(value, buf.length);
    buf = combined;
  }

  async function command(line, expected) {
    await bounded(() => write(line), 1800, 'Əmr lövhəyə çatmadı.', signal);
    const deadline = now() + 4500;
    const msg = expected + ' cavabı gəlmədi. Portu və W4 proqramını yoxla. Plotter səs yazmır.';
    for (;;) {
      const end = buf.indexOf(10);
      if (end < 0) {
        if (buf.length > 256) buf = buf.slice(-256);
        await receive(deadline, msg);
        continue;
      }
      const answer = decode.decode(buf.subarray(0, end));
      buf = buf.subarray(end + 1);
      if (answer.includes('HS_ERROR')) throw new Error('Lövhə mikrofonu başlada bilmədi. I²S bağlantısını yoxla.');
      if (answer.includes(expected)) return;
    }
  }

  try {
    try {
      await port.open({baudRate: 921600, bufferSize: 65536, flowControl: 'none'});
      opened = true;
    } catch {
      throw new Error('USB portu açılmadı. Arduino və PowerShell qrafikini bağla, sonra portu yenidən seç.');
    }
    if (port.setSignals) {
      try { await port.setSignals({dataTerminalReady: false, requestToSend: false}); } catch {}
    }
    await bounded(() => new Promise(resolve => setTimeout(resolve, 1500)), 6000,
      'Lövhə işə düşmədi. USB bağlantısını yoxla.', signal);
    if (!port.readable || !port.writable) throw new Error('USB bağlantısı kəsildi.');
    reader = port.readable.getReader();
    writer = port.writable.getWriter();
    // Opening the bridge can reset the ESP8266. Its early boot bytes use a
    // different baud rate, which can invalidate the first Web Serial reader.
    for (let tries = 0; ; tries++) {
      try {
        await command('Q', 'HS_IDLE');
        break;
      } catch (err) {
        if (tries >= 2 || signal?.aborted ||
            !['FramingError', 'ParityError', 'BreakError', 'BufferOverrunError'].includes(err?.name)) throw err;
        reader.releaseLock();
        if (!port.readable) throw err;
        reader = port.readable.getReader();
        buf = new Uint8Array(0);
      }
    }
    await command('U ' + gain + ' ' + slot, 'HS_START');

    const stats = {frames: 0, deliveredHz: 0, lost: 0, clipped: 0, zero: 0,
      peak: 0, lane: 0, invalid: 0, timingWarnings: 0, repeated: 0, gain, slot};
    const pcm = new Uint8Array(FRAMES * SAMPLES * 2);
    let session, seq, first, last;
    const started = now(), deadline = started + 22500;
    while (stats.frames < FRAMES) {
      if (signal?.aborted) throw abortError();
      if (now() > deadline) throw new Error('Səs paketləri çox gecikir. USB kabelini yoxla və yenidən sına.');
      // Search for HS04. Retain up to three bytes when a marker spans chunks.
      let pos = 0;
      while (pos + 4 <= buf.length &&
             !(buf[pos] === MAGIC[0] && buf[pos + 1] === MAGIC[1] &&
               buf[pos + 2] === MAGIC[2] && buf[pos + 3] === MAGIC[3])) pos++;
      if (pos) buf = buf.subarray(pos);
      if (buf.length < SIZE) {
        await receive(Math.min(deadline, (last ?? started) + 5500),
          'W4 səs paketləri gəlmir. USB bağlantısını və lövhənin proqramını yoxla.');
        continue;
      }
      const dv = new DataView(buf.buffer, buf.byteOffset, SIZE);
      const flags = dv.getUint16(18, true);
      if (dv.getUint16(16, true) !== RATE || flags > 7) {
        stats.invalid++;
        buf = buf.subarray(1);
        continue;
      }
      const current = dv.getUint32(4, true), next = dv.getUint32(8, true);
      const chunk = buf.subarray(HEADER, SIZE);
      buf = buf.subarray(SIZE);
      if (session === undefined) {
        session = current;
        stats.lane = flags & 1;
      } else {
        if (current !== session || (flags & 1) !== stats.lane)
          throw new Error('Yazı zamanı sessiya və ya kanal dəyişdi. Yenidən sına.');
        const step = (next - seq) >>> 0;
        if (!step || step >= 0x80000000) { stats.repeated++; continue; }
        stats.lost += step - 1;
      }
      seq = next;
      last = now();
      if (stats.frames === 0) first = last;
      if (flags & 4) stats.timingWarnings++;
      pcm.set(chunk, stats.frames * SAMPLES * 2);
      let peak = 0, energy = 0;
      for (let i = HEADER; i < SIZE; i += 2) {
        const value = dv.getInt16(i, true);
        if (value === -32768 || value === 32767) stats.clipped++;
        peak = Math.max(peak, Math.abs(value));
        energy += value * value;
      }
      if (!peak) stats.zero++;
      stats.peak = Math.max(stats.peak, peak);
      stats.frames++;
      onFrame?.({count: stats.frames, peak, rms: Math.sqrt(energy / SAMPLES), lost: stats.lost, lane: stats.lane});
    }
    stats.deliveredHz = last > first ? Math.round((stats.frames - 1) * SAMPLES * 10000 / (last - first)) / 10 : 0;
    return {wav: riff(pcm), stats};
  } catch (err) {
    if (signal?.aborted || err?.name === 'AbortError') throw abortError();
    if (err instanceof DOMException)
      throw new Error('USB-dən səs oxunmadı. W4 proqramını, kabeli və portu yoxla. ' + err.name);
    throw err;
  } finally {
    if (writer) {
      try { await bounded(() => write('Q'), 1000, 'USB'); } catch {
        try { await writer.abort(); } catch {}
      }
      try { writer.releaseLock(); } catch {}
    }
    if (reader) {
      try { await reader.cancel(); } catch {}
      try { reader.releaseLock(); } catch {}
    }
    if (opened) { try { await port.close(); } catch {} }
  }
}
