"""Offline CPU benchmark. Never connects to a running HomeSound instance."""

import argparse
import hashlib
import json
import math
import os
import platform
import statistics
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "hardware")]


def stats(values):
    return dict(
        n=len(values),
        median_ms=round(statistics.median(values), 4),
        p95_ms=round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 4),
    )


def heads():
    import torch
    from src.models.mean_mlp import MeanMLP
    from src.models.attention_mlp import AttentionMLP

    torch.manual_seed(42)
    torch.set_num_threads(1)
    x = torch.randn(1, 12, 1024)
    mask = torch.tensor([[True] * 9 + [False] * 3])
    models = [MeanMLP().eval(), AttentionMLP().eval()]
    rows = [[], []]
    with torch.inference_mode():
        for repeat in range(550):
            # Alternate the order so neither head always runs first.
            for i in (repeat % 2, 1 - repeat % 2):
                start = time.perf_counter_ns()
                y = models[i](x, mask)
                elapsed = (time.perf_counter_ns() - start) / 1e6
                if repeat >= 50:
                    rows[i].append(elapsed)
                assert y.shape == (1, 5)
    return dict(
        torch=torch.__version__,
        threads=1,
        warmup=50,
        seed=42,
        shape=list(x.shape),
        valid_patches=9,
        weights="random initialization, timing only",
        models={
            type(m).__name__: dict(
                **stats(t),
                trainable=sum(p.numel() for p in m.parameters() if p.requires_grad),
                parameter_bytes=sum(
                    p.numel() * p.element_size() for p in m.parameters()
                ),
            )
            for m, t in zip(models, rows)
        },
    )


# Run the pinned bundle's worker alone. No UI scripts, connections or pairing.
PAGE = b"""<!doctype html><meta charset=utf-8>
<script id="engine" type="text/plain">WORKER_JS</script>
<script id="weights" type="application/octet-stream">MODEL_DATA</script>
<script>
async function measure(n) {
 const worker = new Worker(URL.createObjectURL(new Blob([document.getElementById('engine').textContent],{type:'text/javascript'})));
 const zipped = Uint8Array.from(atob(document.getElementById('weights').textContent),c=>c.charCodeAt(0));
 const data = await new Response(new Blob([zipped]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
 const modelBytes=data.byteLength;
 function send(msg,transfer=[]){
   return new Promise((resolve,reject)=>{
     const timeout=setTimeout(()=>reject(Error('Worker timeout')),15000);
     worker.onerror=e=>{clearTimeout(timeout); reject(Error(e.message))};
     worker.onmessage=({data})=>{clearTimeout(timeout);data.type==='error'?reject(Error(data.message)):resolve(data)};
     worker.postMessage(msg,transfer);
   });
 }
 if((await send({type:'init',data},[data])).type!=='ready') throw Error('Worker init');
 // Hops are 7680 samples, exactly 30 periods of the same fixed test vector.
 let seed=42;
 const pattern=Int16Array.from({length:256},()=>((seed=(Math.imul(1664525,seed)+1013904223)>>>0)>>>20)-2048);
 const x=Int16Array.from({length:15600},(_,i)=>pattern[i%256]);
 const ms=[];
 for(let index=0;index<n+10;index++){
   const m=await send({type:'live',epoch:1,index,x,profile:'live',fix:true});
   if(m.type!=='live'||m.index!==index||!Number.isFinite(m.ms))throw Error('Timing');
   if(index>=10){
     if(m.result.scores.length!==5||!m.result.scores.every(Number.isFinite))throw Error('Scores');
     ms.push(m.ms);
   }
 }
 worker.terminate();
 return {ms,modelBytes,compressedBytes:zipped.length};
}
</script>"""


def worker(exe, samples):
    import base64
    import gzip
    import re
    from playwright.sync_api import sync_playwright
    from import_release import ASSETS
    from bf_weights import MODEL_SHA

    raw = (ROOT / "hardware/pc/app.html").read_bytes()
    if hashlib.sha256(raw).hexdigest() != ASSETS["pc/app.html"]:
        raise ValueError("Use the verified V3.4 dashboard")

    def extract(name):
        return re.search(
            rb'<script id="' + name + rb'"[^>]*>(.*?)</script>', raw, re.S
        )[1]

    weights = extract(b"weights")
    if (
        hashlib.sha256(gzip.decompress(base64.b64decode(weights))).hexdigest()
        != MODEL_SHA
    ):
        raise ValueError("Model digest mismatch")
    page = PAGE.replace(b"WORKER_JS", extract(b"engine")).replace(
        b"MODEL_DATA", weights
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != "/":
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as srv, sync_playwright() as pw:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        parent = psutil.Process()
        initial = {c.pid for c in parent.children(recursive=True)}
        opts = {"executable_path": exe} if exe else {"channel": "chrome"}
        browser = pw.chromium.launch(headless=True, **opts)
        stop = threading.Event()
        memory = []

        def monitor():
            while not stop.is_set():
                total = 0
                for child in parent.children(recursive=True):
                    try:
                        if child.pid not in initial and child.name().lower().startswith(
                            ("chrome", "headless_shell", "chromium")
                        ):
                            total += child.memory_info().rss
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
                memory.append(total)
                stop.wait(0.02)

        thread = threading.Thread(target=monitor, daemon=True)
        thread.start()
        try:
            tab = browser.new_page()
            tab.goto(f"http://127.0.0.1:{srv.server_port}/")
            values = tab.evaluate("n => measure(n)", samples)
            version = browser.version
        finally:
            stop.set()
            thread.join()
            browser.close()
            srv.shutdown()
    return dict(
        **stats(values.pop("ms")),
        **values,
        model_sha256=MODEL_SHA,
        browser=Path(exe).name if exe else "Chrome",
        version=version,
        warmup=10,
        profile="live",
        input="repeated synthetic PCM16 15600, seed 42",
        metric="live worker step, one embedding + rolling three-patch classification",
        peak_browser_rss_bytes=max(memory) or None,
        memory="sum of isolated browser processes, sampled ~20 ms including load; shared pages can be counted twice",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", default=os.getenv("CHROMIUM"))
    parser.add_argument("--heads-only", action="store_true")
    parser.add_argument("--samples", type=int, default=60)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.samples < 20:
        parser.error("At least 20 samples required")
    doc = dict(
        platform=platform.platform(),
        cpu=platform.processor(),
        python=platform.python_version(),
        logical_cpus=psutil.cpu_count(),
        simulation=True,
        heads=heads(),
        device=dict(packet_loss_pct=None, audio_latency_ms=None, watch_latency_ms=None),
    )
    if not args.heads_only:
        doc["worker"] = worker(args.browser, args.samples)
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf8")
    print(json.dumps(doc, indent=2))
