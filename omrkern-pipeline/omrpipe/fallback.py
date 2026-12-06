"""Renderer fallback for machines where the verovio or cairosvg Python packages cannot be installed:
verovio's official JavaScript toolkit (humdrum build) driven by node, and rsvg-convert for SVG to PNG.

Setup (once): `omr fallback-setup` fetches verovio-toolkit-hum.js from GitHub into ~/.omrkern/.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

HOME = Path(os.environ.get("OMR_HOME", Path.home() / ".omrkern"))
JS = HOME / "verovio-toolkit-hum.js"
VRV_JS = """const fs=require('fs');const v=require(process.argv[3]);
const ops=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const go=()=>{const tk=new v.toolkit();let out=null;
for(const [m,a] of ops){ if(m==='setOptions')tk.setOptions(a);else if(m==='loadData')out=tk.loadData(a);else if(m==='select')tk.select(a);else if(m==='redoLayout')tk.redoLayout();
 else if(m==='renderToSVG')out=tk.renderToSVG(a);else if(m==='getPageCount')out=tk.getPageCount();else if(m==='getVersion')out=tk.getVersion();}
process.stdout.write(JSON.stringify({r:out}));};if(v.module){v.module.onRuntimeInitialized=go}else{go()}
"""


def setup():
    HOME.mkdir(parents=True, exist_ok=True)
    if not JS.exists():
        td = tempfile.mkdtemp()
        subprocess.run(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", "https://github.com/rism-digital/verovio.org", td],
                       check=True, env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
        subprocess.run(["git", "-C", td, "sparse-checkout", "set", "javascript/latest"], check=True)
        shutil.copy(Path(td) / "javascript/latest/verovio-toolkit-hum.js", JS)
    (HOME / "vrv.js").write_text(VRV_JS)
    return str(JS)


class _Toolkit:
    def __init__(self):
        self.ops = []

    def _run(self, m, a=None):
        if not JS.exists():
            raise RuntimeError("verovio fallback not set up: run `omr fallback-setup`")
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(self.ops + [[m, a]], f); p = f.name
        try:
            r = subprocess.run(["node", str(HOME / "vrv.js"), p, str(JS)], capture_output=True, text=True, check=True).stdout
        finally:
            os.remove(p)
        return json.loads(r)["r"]

    def setOptions(self, o): self.ops.append(["setOptions", o])
    def loadData(self, d): self.ops.append(["loadData", d]); return True
    def select(self, s): self.ops.append(["select", s])
    def redoLayout(self, *a): self.ops.append(["redoLayout", None])
    def renderToSVG(self, page=1, *a): return self._run("renderToSVG", page)
    def getPageCount(self): return self._run("getPageCount")
    def getVersion(self): return self._run("getVersion")


class verovio:
    toolkit = _Toolkit


def svg2png(svg, background_color=None, output_width=None, **k):
    cmd = ["rsvg-convert", "-f", "png"]
    if background_color:
        cmd += ["-b", background_color]
    if output_width:
        cmd += ["-w", str(int(output_width))]
    return subprocess.run(cmd, input=svg.encode(), capture_output=True, check=True).stdout
