// 16 kHz mono. Count attacks in fresh PCM, never in overlapping model votes.
const BIN = 80;                     // 5 ms
const MIN_GAP = 150, MAX_GAP = 1500;
const MIN_HITS = 3, WINDOW = 2500;
const VOTE_HOP = 480, VOTE_LIMIT = 1440;
const CONTEXT = 1935;              // longest model context containing the last hit

export class KnockSequence {
  constructor() {
    this.ms = 0;
    this.levels = [];
    this.attack = null;
    this.clear();
  }

  clear() {
    this.times = [];
    this.peak = 0;
    this.lastVote = null;
    this.sent = false;
  }

  get last() { return this.times.at(-1); }

  finishAttack() {
    if (!this.attack) return;
    const {at, peak, base} = this.attack;
    this.attack = null;
    // A separate strike should rise sharply out of the preceding 60 ms.
    // A high background level following one bang can otherwise count as echoes.
    if (peak < 10 * base) return;
    if (this.times.length && (at - this.last > MAX_GAP || peak > this.peak * 6)) this.clear();
    if (peak * 6 < this.peak) return;
    this.peak = Math.max(peak, this.peak * .85);
    this.times.push(at);
    // A fourth strike can complete the group when the first one was too early.
    while (at - this.times[0] > WINDOW) this.times.shift();
  }

  feed(pcm) {
    if (pcm.length % BIN) throw new Error('Səs blokunun ölçüsü yanlışdır.');
    for (let i = 0; i < pcm.length; i += BIN) {
      const now = this.ms;
      this.ms += 5;
      let power = 0;
      for (let j = i; j < i + BIN; ++j) power += pcm[j] * pcm[j];
      const rms = Math.sqrt(power / BIN);
      if (this.attack) {
        // Allow a short rise before comparing the strength of successive hits.
        this.attack.peak = Math.max(this.attack.peak, rms);
        if (now - this.attack.at >= 60) this.finishAttack();
      } else {
        if (this.times.length && now - this.last > CONTEXT) this.clear();
        if (!this.times.length || now - this.last >= MIN_GAP) {
          const recent = this.levels.slice(-12);
          const mean = recent.reduce((a, b) => a + b, 0) / Math.max(1, recent.length);
          if (rms >= 24 && rms > 2.1 * mean) {
            const sorted = this.levels.slice().sort((a,b) => a - b);
            const floor = sorted[Math.floor(sorted.length / 4)] || 0;
            if (rms > 2.8 * floor) this.attack = {at:now, peak:rms, base:mean};
          }
        }
      }
      this.levels.push(rms);
      if (this.levels.length > 80) this.levels.shift();
    }
  }

  decide(result) {
    // The ordinary classifier already tests that knock wins at >=50%.
    if (result.label !== 1) return result;
    const hits = this.times.length;
    const spanMs = hits ? this.last - this.times[0] : 0;
    const fresh = hits && this.ms - this.last <= CONTEXT;
    const supportMs = this.lastVote === null ? 0 : this.ms - this.lastVote;
    if (fresh && (this.lastVote === null || supportMs >= VOTE_HOP)) this.lastVote = this.ms;
    if (fresh && !this.sent && hits >= MIN_HITS && spanMs <= WINDOW &&
        supportMs >= VOTE_HOP && supportMs <= VOTE_LIMIT) {
      const maxGapMs = Math.max(...this.times.slice(1).map((t,i)=>t-this.times[i]));
      this.sent = true;
      return {...result, knock:{hits, spanMs, maxGapMs, supportMs}};
    }
    return {...result, label:0, pending:{hits, spanMs, sent:this.sent}};
  }
}
