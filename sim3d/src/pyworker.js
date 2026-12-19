// Runs the Python simulator in the browser (web build). Pyodide is Python compiled to
// WebAssembly; py/app.zip holds src/crosswalk/sim, src/crosswalk/controller and config/,
// the same code the experiments use. Messages are those of crosswalk.sim.protocol.
const VERSION = "314.0.8";
const CDN = `https://cdn.jsdelivr.net/pyodide/v${VERSION}/full/`;
// Bytes to download (uncompressed), for the progress bar. Measured for this version.
const EXPECTED = { "pyodide.asm.wasm": 9597892, "python_stdlib.zip": 2545550, "pyodide.asm.mjs": 1250259,
                   numpy: 2960568, pyyaml: 112901, "app.zip": 40000 };
const TOTAL = Object.values(EXPECTED).reduce((a, b) => a + b, 0);

let got = 0, t0 = performance.now(), stage = "runtime";
const post = (m) => self.postMessage(m);
const progress = (note) => {
  const secs = (performance.now() - t0) / 1000;
  post({ type: "progress", stage, frac: Math.min(0.99, got / TOTAL), bytes: got, total: TOTAL,
         rate: secs > 0.3 ? got / secs : 0, note });
};

// Count bytes of every download as it streams in (keeps the headers, so wasm still streams).
const realFetch = self.fetch.bind(self);
self.fetch = async (input, init) => {
  const res = await realFetch(input, init);
  if (!res.body) return res;
  const url = String(input.url || input);
  const name = url.split("/").pop();
  const cap = EXPECTED[name] ?? EXPECTED[Object.keys(EXPECTED).find((k) => name.startsWith(k))] ?? Infinity;
  let mine = 0;
  const counted = res.body.pipeThrough(new TransformStream({
    transform(chunk, ctl) {
      const add = Math.min(chunk.byteLength, Math.max(0, cap - mine));
      mine += chunk.byteLength; got += add;
      progress(name);
      ctl.enqueue(chunk);
    },
  }));
  return new Response(counted, { status: res.status, statusText: res.statusText, headers: res.headers });
};

let endpoint = null;
const queue = [];

async function boot() {
  progress("Starting");
  const { loadPyodide } = await import(`${CDN}pyodide.mjs`);
  const py = await loadPyodide({ indexURL: CDN, stdout: () => {}, stderr: (s) => console.warn(s) });
  stage = "packages";
  progress("numpy");
  await py.loadPackage(["numpy", "pyyaml"], { messageCallback: () => {}, errorCallback: (s) => console.warn(s) });
  stage = "code";
  progress("app.zip");
  const zip = await (await fetch(new URL("../py/app.zip", import.meta.url))).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/app" });
  stage = "warmup";
  progress("Starting the simulator");
  py.runPython(`
import sys
sys.path.insert(0, "/app/src")
from crosswalk.sim.protocol import Endpoint
_ep = Endpoint()
_ep.handle({"op": "start", "scenario": "quiet_night", "controllers": ["adaptive_A"]})
_ep.handle({"op": "need", "until": 2.0})
_ep = Endpoint()
`);
  const ep = py.globals.get("_ep");
  endpoint = (text) => ep.handle_json(text);
  got = TOTAL;
  post({ type: "ready", seconds: (performance.now() - t0) / 1000 });
  while (queue.length) run(queue.shift());
}

function run(msg) {
  const replies = JSON.parse(endpoint(JSON.stringify(msg)));
  for (const r of replies) post(r);
}

self.onmessage = (e) => {
  if (!endpoint) queue.push(e.data);
  else run(e.data);
};

boot().catch((err) => post({ type: "fatal", message: String(err && err.message || err) }));
