"""Web build of the 3D simulator: static files that run the simulator in the browser.

    python -m crosswalk.web             # writes dist/web/
    python -m crosswalk.web --serve     # writes it, then serves it at http://127.0.0.1:8771

The page is sim3d/ unchanged. The simulator and controllers (src/crosswalk/sim,
src/crosswalk/controller, config/*.yaml) are zipped into py/app.zip and run in a
Web Worker with Pyodide (Python compiled to WebAssembly, loaded from its CDN), so
the browser runs the same code as the experiments and nothing runs on a server.

A few simulated replay logs from results/logs/ are copied in as a fallback for
devices that cannot run Pyodide. Logs from the SinD recordings are never copied:
the dataset's licence does not allow redistributing it.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from crosswalk.sim.protocol import scenarios_payload

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "sim3d"
LOGS = ROOT / "results" / "logs"
OUT = ROOT / "dist" / "web"
WEB_LOGS = [f"{s}__{c}__KR.json" for s in ("senior_zone_30m", "quiet_night", "commute_peak")
            for c in ("fixed", "adaptive_A")]
PY_FILES = ["src/crosswalk/types.py", "src/crosswalk/sim/*.py", "src/crosswalk/controller/*.py",
            "config/scenarios.yaml", "config/profiles.yaml", "config/events.yaml"]


def build(out: Path = OUT) -> Path:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(APP, out)
    index = out / "index.html"
    html = index.read_text(encoding="utf-8")
    assert '<html lang="en">' in html
    index.write_text(html.replace('<html lang="en">', '<html lang="en" class="web">', 1), encoding="utf-8")
    (out / "py").mkdir()
    with zipfile.ZipFile(out / "py" / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for pattern in PY_FILES:
            for f in sorted(ROOT.glob(pattern)):
                z.write(f, f.relative_to(ROOT).as_posix())
    (out / "api").mkdir()
    (out / "api" / "scenarios.json").write_text(json.dumps(scenarios_payload("browser")), encoding="utf-8")
    logs = []
    (out / "logs").mkdir()
    for name in WEB_LOGS:
        if (LOGS / name).exists():
            shutil.copy2(LOGS / name, out / "logs" / name)
            logs.append(name)
    (out / "api" / "logs.json").write_text(json.dumps({"logs": logs}), encoding="utf-8")
    return out


def serve(out: Path = OUT, port: int = 8771, host: str = "127.0.0.1") -> None:
    handler = partial(SimpleHTTPRequestHandler, directory=str(out))
    handler.extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript",
                              ".mjs": "text/javascript", ".wasm": "application/wasm"}
    print(f"web build at http://{host}:{port}/  (Ctrl+C to stop)", flush=True)
    ThreadingHTTPServer((host, port), handler).serve_forever()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--port", type=int, default=8771)
    args = ap.parse_args(argv)
    out = build(args.out)
    n_logs = len(json.loads((out / "api" / "logs.json").read_text(encoding="utf-8"))["logs"])
    print(f"wrote {out} ({n_logs} replay logs)")
    if args.serve:
        try:
            serve(out, args.port)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
