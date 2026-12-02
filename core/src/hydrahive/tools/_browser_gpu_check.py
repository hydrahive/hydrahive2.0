"""Diagnose für den GPU-Modus: Renderer-String per dev-browser abfragen.

Ausgelagert aus _browser_gpu.py (Dateigrößen-Grenze). Nutzt denselben
HOME-Aufbau wie tools/web_browser.py (~Z.174-180): eigenes, beschreibbares
HOME unter ~/.config/hh-dev-browser-home, weil /home/hydrahive read-only
gemountet ist. Kein Import aus web_browser.py (würde unnötig den Tool-Code
mit hereinziehen) – die paar Zeilen HOME-Aufbau sind hier dupliziert.

Aufruf: python -m hydrahive.tools._browser_gpu --check
"""
from __future__ import annotations

import json
import os
import re
import subprocess

from hydrahive.tools._browser_gpu import ensure_gpu_chromium, mode, stop_gpu_chromium
from hydrahive.tools._browser_gpu_proc import running_pid

# QuickJS-Sandbox-Script (dev-browser-Konvention, siehe tools/web_browser.py
# Docstring): fragt den WebGL-Renderer-String der laufenden Chromium-Instanz ab.
RENDERER_CHECK_SCRIPT = """
const page = await browser.getPage("gpu-check");
await page.goto("about:blank");
const info = await page.evaluate(() => {
  const canvas = document.createElement("canvas");
  const gl = canvas.getContext("webgl");
  if (!gl) {
    return { renderer: null, vendor: null, error: "kein WebGL" };
  }
  const ext = gl.getExtension("WEBGL_debug_renderer_info");
  if (!ext) {
    return { renderer: null, vendor: null, error: "WEBGL_debug_renderer_info fehlt" };
  }
  return {
    renderer: gl.getParameter(ext.UNMASKED_RENDERER_WEBGL),
    vendor: gl.getParameter(ext.UNMASKED_VENDOR_WEBGL),
  };
});
console.log(JSON.stringify(info));
"""

_SOFTWARE_MARKERS = ("swiftshader", "llvmpipe", "software")


def parse_renderer(stdout: str) -> dict:
    """Parst die JSON-Ausgabe von RENDERER_CHECK_SCRIPT.

    software=True, wenn der Renderer-String einen Software-Marker enthält
    (case-insensitive: swiftshader, llvmpipe, software). Fehlt der Renderer
    (kein WebGL), ist software=None und ``error`` gesetzt.
    """
    match = re.search(r"\{.*\}", stdout, re.DOTALL)
    if not match:
        return {"renderer": None, "vendor": None, "software": None, "error": "keine JSON-Ausgabe"}
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        return {"renderer": None, "vendor": None, "software": None, "error": f"JSON ungültig: {exc}"}

    renderer = data.get("renderer")
    vendor = data.get("vendor")
    if not renderer:
        return {"renderer": None, "vendor": vendor, "software": None, "error": data.get("error", "kein Renderer")}

    lowered = renderer.lower()
    software = any(marker in lowered for marker in _SOFTWARE_MARKERS)
    return {"renderer": renderer, "vendor": vendor, "software": software}


def _dev_home() -> str:
    # Gleicher Aufbau wie tools/web_browser.py:177 — bewusst dupliziert statt importiert.
    dev_home = os.path.expanduser("~/.config/hh-dev-browser-home")
    os.makedirs(dev_home, exist_ok=True)
    return dev_home


def main() -> None:
    dev_home = _dev_home()
    env = os.environ.copy()
    env["HOME"] = dev_home
    tmp_dir = os.path.join(dev_home, "tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    env["TMPDIR"] = tmp_dir

    # Läuft außerhalb von systemd, die Dienst-Umgebungsdatei ist hier nicht geladen → ohne diese
    # Zeile stünde immer "off"/Software da, auch wenn der Dienst die GPU nutzt.
    forced = mode() == "off"
    if forced:
        os.environ["HH_BROWSER_GPU"] = "auto"
    current_mode = mode()
    already_running = running_pid(dev_home) is not None
    cdp_url = ensure_gpu_chromium(dev_home)
    cmd = ["dev-browser", "--connect", cdp_url] if cdp_url else ["dev-browser", "--headless"]

    try:
        result = subprocess.run(
            cmd,
            input=RENDERER_CHECK_SCRIPT,
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
    finally:
        # Hat nur dieser Testlauf das Chromium gestartet (Dienst läuft mit off), nicht offen lassen.
        if forced and cdp_url and not already_running:
            stop_gpu_chromium(dev_home)
    parsed = parse_renderer(result.stdout)
    print(json.dumps({"mode": current_mode, "cdp_url": cdp_url, **parsed}))


if __name__ == "__main__":
    main()
