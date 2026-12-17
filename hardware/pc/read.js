// HomeSound W4 / USB. Only the explicitly selected Web Serial port is used.
const RATE = 16000, N = 320, HEADER = 20, SIZE = HEADER + N * 2;
const encode = new TextEncoder(), decode = new TextDecoder();
const now = () => performance.now();
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const abortError = () => new DOMException('Dayandırıldı.', 'AbortError');
const retryable = err => ['FramingError','ParityError','BreakError','BufferOverrunError'].includes(err?.name);

// A timed-out or aborted read is cancelled by the outer finally block.
async function bounded(work, ms, message, signal) {
  if (signal?.aborted) throw abortError();
  if (ms <= 0) throw new Error(message);
  let timer, abort;
  try {
    const deadline = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error(message)), ms);
      abort = () => reject(abortError());
      signal?.addEventListener('abort', abort, {once: true});
    });
    return await Promise.race([work(), deadline]);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', abort);
  }
}

// onGap(reason) fires before the next frame. onFrame receives its own PCM
// array and a snapshot of stats, so it can hand the buffer to a worker.
export async function live(port, {gain = 8, slot = 2, signal, onFrame, onGap} = {}) {
  gain = Number(gain);
  slot = Number(slot);
  if (!Number.isInteger(gain) || gain < 1 || gain > 32 || ![0,1,2].includes(slot))
    throw new Error('Gücləndirmə və ya kanal seçimi yanlışdır.');
  if (!port || port.readable || port.writable)
    throw new Error('Arduino IDE-ni və USB qrafikini bağla, sonra NodeMCU portunu seç.');
  const vid = port.getInfo?.()?.usbVendorId;
  if (vid != null && vid !== 0x10c4) throw new Error('NodeMCU-nun CP2102 portunu seç.');
  if (signal?.aborted) throw abortError();
  let opened = false, reader, writer, buf = new Uint8Array(0), staleTimer;
  let session, seq, tick, first, last, gapPending = false;
  const stats = {frames:0, lost:0, invalid:0, repeated:0, gaps:0, timingWarnings:0, zero:0,
                 peak:0, rms:0, lane:0, deliveredHz:0, clipped:0, gain, slot};
  const write = line => writer.write(encode.encode(line + '\n'));
  function gap(reason) {
    if (gapPending || !stats.frames || signal?.aborted) return;
    gapPending = true;
    stats.gaps++;
    onGap?.(reason);
  }
  function resetReader() {
    reader?.releaseLock();
    reader = null;
    if (!port.readable) throw new Error('USB bağlantısı kəsildi.');
    reader = port.readable.getReader();
    buf = new Uint8Array(0);
  }
  async function receive(deadline, msg) {
    const {value, done} = await bounded(() => reader.read(), deadline - now(), msg, signal);
    if (done) throw new Error('USB bağlantısı kəsildi. Kabeli yoxla.');
    if (!buf.length) { buf = value; return; }
    const joined = new Uint8Array(buf.length + value.length);
    joined.set(buf);
    joined.set(value,buf.length);
    buf = joined;
  }
  async function command(line, expected) {
    await bounded(() => write(line), 1800, 'Əmr lövhəyə çatmadı.', signal);
    const deadline = now() + 4500;
    const message = expected + ' cavabı gəlmədi. W4 proqramını və portu yoxla.';
    for (;;) {
      const end = buf.indexOf(10);
      if (end < 0) {
        if (buf.length > 256) buf = buf.slice(-256);
        await receive(deadline, message);
        continue;
      }
      const answer = decode.decode(buf.subarray(0, end));
      buf = buf.subarray(end + 1);
      if (answer.includes('HS_ERROR')) throw new Error('Mikrofon başlamadı. I²S bağlantısını yoxla.');
      if (answer.includes(expected)) return;
    }
  }
  try {
    try {
      await port.open({baudRate:921600, bufferSize:65536, flowControl:'none'});
      opened = true;
    } catch {
      throw new Error('USB portu açılmadı. Arduino və PowerShell qrafikini bağla, sonra portu yenidən seç.');
    }
    try { await port.setSignals({dataTerminalReady:false, requestToSend:false}); } catch {}
    await bounded(() => sleep(1500), 6000, 'Lövhə işə düşmədi.', signal);
    if (!port.writable) throw new Error('USB bağlantısı kəsildi.');
    writer = port.writable.getWriter();
    // Boot ROM banners can invalidate a reader before the first handshake.
    for (let i=0;;i++) {
      resetReader();
      try { await command('Q', 'HS_IDLE'); break; }
      catch (e) { if (i >= 2 || signal?.aborted || !retryable(e)) throw e; }
    }
    await command('U ' + gain + ' ' + slot, 'HS_START');
    const started = now();
    const retired = [];
    while (!signal?.aborted) {
      // Allow a split HS04 magic prefix to survive arbitrary chunk boundaries.
      let i = 0;
      while (i + 4 <= buf.length &&
          !(buf[i]===72 && buf[i+1]===83 && buf[i+2]===48 && buf[i+3]===52)) i++;
      if (i) buf = buf.subarray(i);
      if (buf.length < SIZE) {
        try {
          await receive((last ?? started) + 5500, 'W4 səs paketləri gəlmir. USB kabelini yoxla və yenidən qoşul.');
        } catch (err) {
          if (signal?.aborted || !retryable(err)) throw err;
          stats.invalid++;
          gap('USB oxunuşunda fasilə');
          resetReader();
        }
        continue;
      }
      const dv = new DataView(buf.buffer, buf.byteOffset, SIZE);
      const flags = dv.getUint16(18, true);
      if (dv.getUint16(16, true)!==RATE || flags > 7) {
        stats.invalid++;
        gap('Yararsız səs paketi');
        buf = buf.subarray(1);
        continue;
      }
      buf = buf.subarray(SIZE);
      const id=dv.getUint32(4,true), next=dv.getUint32(8,true), stamp=dv.getUint32(12,true);
      const t = now(), lane = flags & 1;
      if (session !== id) {
        if (retired.includes(id)) { stats.repeated++; continue; }
        if (session !== undefined) {
          retired.push(session);
          if (retired.length > 16) retired.shift();
          gap('Lövhə yenidən qoşuldu');
        }
        session = id;
      } else {
        const step = (next - seq) >>> 0;
        if (!step || step >= 0x80000000) { stats.repeated++; continue; }
        stats.lost += step - 1;
        if (step > 1) gap('Səs paketi itdi');
        else if (t - last > 250 || ((stamp - tick) >>> 0) > 100) gap('Səs axınında fasilə');
        else if (lane !== stats.lane) gap('Kanal dəyişdi');
      }
      gapPending = false;
      seq = next;
      tick = stamp;
      last = t;
      first ??= t;
      clearTimeout(staleTimer);
      staleTimer = setTimeout(() => gap('Səs axınında fasilə'), 255);
      stats.lane = lane;
      if (flags & 4) stats.timingWarnings++;
      const pcm = new Int16Array(N);
      let peak=0, energy=0;
      for (let k=0;k<N;k++) {
        const v = pcm[k] = dv.getInt16(HEADER+2*k,true);
        if (v === -32768 || v === 32767) stats.clipped++;
        peak = Math.max(peak, Math.abs(v));
        energy += v*v;
      }
      if (!peak) stats.zero++;
      stats.peak = peak;
      stats.rms = Math.sqrt(energy / N);
      stats.frames++;
      stats.deliveredHz = last > first ? Math.round((stats.frames-1)*N*10000/(last-first))/10 : 0;
      if (!signal?.aborted) onFrame?.(pcm, {...stats});
    }
    return {...stats};
  } catch (err) {
    if (signal?.aborted) return {...stats};
    if (err instanceof DOMException) throw new Error('USB bağlantısı kəsildi. Portu yenidən seç. ' + err.name);
    throw err;
  } finally {
    clearTimeout(staleTimer);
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
