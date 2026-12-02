"""Browser-Automation via dev-browser (QuickJS WASM Sandbox).

Erfordert dev-browser; Installer und update.sh richten es ein (installer/lib/dev-browser.sh).

Das Script läuft in einer QuickJS-Sandbox — kein Zugriff auf Host-Filesystem
oder Netzwerk außer über den Browser. Volle Playwright-API verfügbar.

Beispiel-Script:
    const page = await browser.getPage("main");
    await page.goto("https://example.com", {waitUntil: "domcontentloaded"});
    console.log(await page.title());
    console.log(await page.textContent("h1"));
"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil

from hydrahive.tools import _browser_gpu, _browser_script
from hydrahive.tools.base import Tool, ToolContext, ToolResult

logger = logging.getLogger(__name__)

_MAX_OUTPUT = 80_000

_DESCRIPTION = """\
Steuert einen echten Browser (Playwright/Chromium, headless). Führt ein \
JavaScript-Script in einer sandboxed QuickJS-Umgebung aus. Besser als \
fetch_url für JS-gerenderte Seiten, SPAs, Login-Flows, Forms und Screenshots.

Script-API (QuickJS, NICHT Node.js):
  const page = await browser.getPage("main");   // persistente benannte Seite
  await page.goto(url, {waitUntil: "domcontentloaded"});
  const text = await page.textContent("selector");
  const html = await page.content();            // komplettes DOM
  await page.fill("input[name=q]", "Suche");
  await page.click("button[type=submit]");
  const buf = await page.screenshot({type:"jpeg",quality:50});
  await saveScreenshot(buf, "shot.jpg");         // ~/.dev-browser/tmp/shot.jpg
  console.log("output");                         // erscheint im Ergebnis

Seiten bleiben zwischen Aufrufen erhalten wenn derselbe Name genutzt wird.
Mit `url` ist `page` schon geöffnet (Seite "main") und direkt nutzbar; ein \
eigenes `const page = …` im Skript ist trotzdem erlaubt. Bei Fehlern kommt \
der Grund (z. B. Zertifikat, Timeout, Zeile des Syntaxfehlers) zurück.\
"""

_SCHEMA = {
    "type": "object",
    "properties": {
        "script": {
            "type": "string",
            "description": "JavaScript-Code der im Browser ausgeführt wird.",
        },
        "url": {
            "type": "string",
            "description": (
                "Convenience: öffnet die Seite \"main\" mit dieser URL vorab; "
                "im Skript ist `page` dann direkt nutzbar."
            ),
        },
        "timeout": {
            "type": "integer",
            "description": "Timeout in Sekunden (default 60).",
            "default": 60,
        },
    },
    "required": ["script"],
}


# Fehler-Signaturen, die auf einen veralteten Daemon hindeuten (z.B. nach
# Sandbox-Remount: der Daemon hängt in einem alten Mount-Namespace und sein
# /tmp ist nicht mehr beschreibbar → Playwright scheitert an mkdtemp).
# In diesem Fall: Daemon killen, Socket/PID räumen, einmal retryen.
_STALE_DAEMON_SIGS = (
    "mkdtemp",
    "ENOENT",
    "no such file or directory",
    "ECONNREFUSED",
    "socket",
    "daemon",
)

# GPU-Pfad (--connect) gescheitert (Prozess weg, Port tot) → einmal auf
# --headless zurückfallen statt Fehler zeigen.
_CONNECT_FAIL_SIGS = ("connect", "econnrefused", "cdp", "devtoolsactiveport")


def _kill_stale_daemon(dev_home: str) -> bool:
    """Killt einen hängenden dev-browser-Daemon und räumt Socket/PID auf.

    Gibt True zurück, wenn etwas aufgeräumt wurde (also ein Retry sinnvoll ist).
    """
    import signal

    state_dir = os.path.join(dev_home, ".dev-browser")
    pid_file = os.path.join(state_dir, "daemon.pid")
    sock_file = os.path.join(state_dir, "daemon.sock")
    cleaned = False

    try:
        with open(pid_file, encoding="utf-8") as fh:
            pid = int(fh.read().strip())
    except (OSError, ValueError):
        pid = 0

    if pid > 1:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.kill(pid, sig)
                cleaned = True
            except ProcessLookupError:
                break
            except OSError:
                break
            import time
            time.sleep(0.5)
            try:
                os.kill(pid, 0)  # noch da?
            except ProcessLookupError:
                break

    for path in (sock_file, pid_file):
        try:
            os.unlink(path)
            cleaned = True
        except OSError:
            pass

    logger.info("dev-browser: stale daemon aufgeräumt (cleaned=%s)", cleaned)
    return cleaned


async def _run_dev_browser(
    script: str, env: dict, timeout: int, cdp_url: str | None = None
) -> tuple[int, str, str]:
    """Startet dev-browser einmal und liefert (exit_code, stdout, stderr).

    Ohne cdp_url (Default) exakt wie bisher: ``--headless``. Mit cdp_url
    (GPU-Chromium läuft, s. _browser_gpu.ensure_gpu_chromium): ``--connect
    <cdp_url>`` dockt per CDP an, startet selbst nichts.
    """
    browser_args = ["--connect", cdp_url] if cdp_url else ["--headless"]
    proc = await asyncio.create_subprocess_exec(
        "dev-browser", *browser_args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    try:
        stdout_b, stderr_b = await asyncio.wait_for(
            proc.communicate(input=script.encode("utf-8")),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise

    stdout = stdout_b.decode("utf-8", errors="replace")
    stderr = stderr_b.decode("utf-8", errors="replace")
    return (proc.returncode or 0), stdout, stderr


async def _call_run_dev_browser(
    script: str, env: dict, timeout: int, cdp_url: str | None
) -> tuple[int, str, str]:
    """Ruft _run_dev_browser auf — cdp_url nur wenn gesetzt, damit bestehende
    Fakes mit der alten 3-Parameter-Signatur (ohne cdp_url) weiter funktionieren."""
    if cdp_url:
        return await _run_dev_browser(script, env, timeout, cdp_url)
    return await _run_dev_browser(script, env, timeout)


async def _execute(args: dict, ctx: ToolContext) -> ToolResult:
    if not shutil.which("dev-browser"):
        return ToolResult.fail(
            "Das Browser-Werkzeug ist auf diesem Server noch nicht eingerichtet. "
            "Ein Admin kann es mit „System aktualisieren“ in der Admin-Konsole nachholen."
        )

    script: str = args.get("script") or ""
    url: str = (args.get("url") or "").strip()
    timeout = max(10, min(120, int(args.get("timeout") or 60)))

    if not script.strip():
        return ToolResult.fail("Kein Script angegeben")
    script, offset = _browser_script.build(script, url)

    # dev-browser braucht ein beschreibbares HOME für ~/.dev-browser/ und
    # ~/.cache/ms-playwright/. /home/hydrahive ist read-only gemountet,
    # aber .config/ ist beschreibbar.
    dev_home = os.path.expanduser("~/.config/hh-dev-browser-home")
    os.makedirs(dev_home, exist_ok=True)
    env = os.environ.copy()
    env["HOME"] = dev_home

    # Eigenes, garantiert beschreibbares TMPDIR mitgeben, damit Playwright
    # nicht vom geerbten /tmp abhängt (das nach einem Remount im Daemon-
    # Namespace tot sein kann).
    tmp_dir = os.path.join(dev_home, "tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    env["TMPDIR"] = tmp_dir

    # GPU-Modus (HH_BROWSER_GPU, _browser_gpu.py): nur aktiv wenn nicht off.
    # Liefert None bei auto/on ohne GPU/Chrome-Binary → Software-Fallback,
    # kein Fehler.
    cdp_url: str | None = None
    if _browser_gpu.mode() != "off":
        cdp_url = await asyncio.to_thread(_browser_gpu.ensure_gpu_chromium, dev_home)

    # Beim allerersten Aufruf nach Daemon-Tod fährt der Daemon erst hoch —
    # das kann ein paar Spawn-Races (ProcessLookupError/OSError) auslösen,
    # bis der Socket bereit ist. Daher mit Backoff mehrfach versuchen.
    exit_code = stdout = stderr = None
    last_spawn_err: Exception | None = None
    for attempt in range(4):
        try:
            exit_code, stdout, stderr = await _call_run_dev_browser(script, env, timeout, cdp_url)
            break
        except asyncio.TimeoutError:
            return ToolResult.fail(f"Timeout nach {timeout}s")
        except FileNotFoundError:
            return ToolResult.fail(
                "dev-browser Binary nicht gefunden (PATH-Problem?)"
            )
        except OSError as e:
            # ProcessLookupError ist OSError-Subklasse — Spawn-Race, Daemon
            # fährt noch hoch. Kurz warten und neu versuchen.
            last_spawn_err = e
            if attempt < 3:
                logger.info(
                    "dev-browser: Spawn-Race (Versuch %d) — retry", attempt + 1
                )
                await asyncio.sleep(1.0 + attempt)
                continue
            return ToolResult.fail(
                f"Prozess-Start fehlgeschlagen nach {attempt + 1} Versuchen: "
                f"{last_spawn_err or e}"
            )

    # Selbstheilung: Sieht der Fehler nach einem veralteten Daemon aus
    # (Sandbox-Remount → totes /tmp im alten Namespace), Daemon killen und
    # genau einmal frisch retryen. Betrifft nur .dev-browser/daemon.pid —
    # der GPU-Chromium (eigene PID-Datei gpu-chromium.pid) bleibt unberührt.
    if exit_code != 0 and any(
        sig.lower() in (stderr or "").lower() for sig in _STALE_DAEMON_SIGS
    ):
        logger.warning(
            "dev-browser exit %s mit stale-daemon-Signatur — retry nach cleanup",
            exit_code,
        )
        if _kill_stale_daemon(dev_home):
            try:
                exit_code, stdout, stderr = await _call_run_dev_browser(
                    script, env, timeout, cdp_url
                )
            except asyncio.TimeoutError:
                return ToolResult.fail(f"Timeout nach {timeout}s (nach Daemon-Restart)")
            except OSError as e:
                return ToolResult.fail(f"Prozess-Start fehlgeschlagen (Retry): {e}")

    # Scheitert --connect selbst (Prozess zwischen Check und Aufruf weg),
    # einmal auf --headless zurückfallen statt Agenten mit CDP-Fehler sitzen
    # zu lassen. Keine neuen Felder im Ergebnis, nur Warnung im Log.
    if cdp_url and exit_code != 0 and any(
        sig in (stderr or "").lower() for sig in _CONNECT_FAIL_SIGS
    ):
        logger.warning(
            "dev-browser --connect %s fehlgeschlagen (exit %s) — Rückfall auf --headless",
            cdp_url, exit_code,
        )
        try:
            exit_code, stdout, stderr = await _run_dev_browser(script, env, timeout)
        except asyncio.TimeoutError:
            return ToolResult.fail(f"Timeout nach {timeout}s (nach GPU-Rückfall)")
        except OSError as e:
            return ToolResult.fail(f"Prozess-Start fehlgeschlagen (GPU-Rückfall): {e}")

    if len(stdout) > _MAX_OUTPUT:
        stdout = stdout[:_MAX_OUTPUT] + f"\n… (gekürzt, {len(stdout)} Bytes gesamt)"

    if exit_code != 0:
        # Grund sichtbar machen — früher sah der Agent nur „dev-browser exit 1“.
        return ToolResult.fail(
            _browser_script.error_text(exit_code, stdout, stderr, offset),
            stdout=stdout,
            stderr=stderr[:2000],
        )

    return ToolResult.ok(stdout or "(kein Output)", stderr=stderr[:500] if stderr else None)


TOOL = Tool(
    name="web_browser",
    description=_DESCRIPTION,
    schema=_SCHEMA,
    execute=_execute,
    category="web",
)
