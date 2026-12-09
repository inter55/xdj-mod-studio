/* XDJ Mod Studio website patcher -- background worker.
 * Runs the project's own Python flash-file builder in the browser (Pyodide).
 * The user's update file never leaves this machine: it is read from the file
 * picker into memory and written into Pyodide's in-memory file system. */
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
importScripts(PYODIDE + "pyodide.js");

let py = null;

function say(kind, text) { postMessage({ kind, text }); }

async function boot() {
  if (py) return py;
  say("status", "Loading Python in your browser (first time: about 20 MB)...");
  py = await loadPyodide({ indexURL: PYODIDE });
  py.setStdout({ batched: (s) => say("log", s) });
  py.setStderr({ batched: (s) => say("log", s) });
  say("status", "Loading numpy and Pillow...");
  await py.loadPackage(["numpy", "pillow"]);
  say("status", "Loading the mod builder...");
  const zip = await (await fetch("bundle.zip", { cache: "no-cache" })).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/bundle" });
  py.runPython(`
import sys
sys.path.insert(0, "/bundle/tools/webpatch")
import webpatch as W
W.setup("/bundle")
`);
  return py;
}

onmessage = async (ev) => {
  const { file, preset, mode, banner, mainOnly } = ev.data;
  try {
    const p = await boot();
    p.FS.mkdirTree("/work");
    p.FS.writeFile("/work/in.UPD", new Uint8Array(file));
    say("status", "Building your firmware (about 2-4 minutes, the page stays usable)...");
    p.globals.set("A", p.toPy({ preset, mode, banner, mainOnly }));
    const h = p.runPython(`
import os
a = A.to_py() if hasattr(A, "to_py") else dict(A)
out = "/work/XDJ700M.UPD" if a["mainOnly"] else "/work/XDJ700.UPD"
if os.path.exists(out):
    os.remove(out)
W.build("/work/in.UPD", out, a["preset"], a["mode"], a["banner"], a["mainOnly"])
`);
    const name = mainOnly ? "XDJ700M.UPD" : "XDJ700.UPD";
    const data = p.FS.readFile("/work/" + name);
    postMessage({ kind: "done", hash: h, name, data }, [data.buffer]);
  } catch (e) {
    let msg = String(e && e.message ? e.message : e);
    const m = msg.match(/(REFUSED[^\n]*|SystemExit: [^\n]*)/);
    say("error", m ? m[1] : msg.split("\n").slice(-3).join(" "));
  }
};
