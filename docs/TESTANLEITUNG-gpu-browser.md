# Testanleitung: Browser-Werkzeug auf echter Grafikkarte (GPU-Modus)

Task db95246e. Für Till auf der .2. **Nicht Voraussetzung für den Merge** –
der PR bleibt offen, bis dieser Test gelaufen ist.

Hintergrund: `dev-browser` startet sein Chromium normalerweise selbst im
Software-Renderer (SwiftShader). Der GPU-Modus (Teil 1,
`core/src/hydrahive/tools/_browser_gpu.py`) startet bei Bedarf stattdessen ein
externes Chromium mit GPU-Flags und lässt `dev-browser` per `--connect`
andocken. Die GPU-Flags selbst sind **ANNAHME** (allgemeines Chromium-Wissen,
nicht im Projekt belegt) – das hier ist genau der Test, der das zeigt.

## Voraussetzungen auf der .2

- NVIDIA-Treiber installiert, `nvidia-smi` läuft (zeigt die Karte an).
- Der Dienst-Nutzer (Standard `hydrahive`) ist in den Gruppen `video` und
  `render` (prüfen: `id -nG hydrahive`). Ohne das kann Chromium meist nicht
  auf die GPU-Devices zugreifen.
- **Falls der Renderer trotzdem SwiftShader zeigt** (siehe unten): dann fehlt
  vermutlich `libnvidia-gl` bzw. ein Vulkan-ICD für die installierte
  Treiberversion – das ist nicht belegt, sondern eine Vermutung zum Prüfen,
  kein geprüfter Befund.

## Schritte

### 1. Branch auschecken und aktualisieren

Der Installer/Update-Weg bleibt auf dem Branch, der aktuell ausgecheckt ist,
und zieht ihn per `git fetch` + `git merge --ff-only` nach (siehe
`installer/lib/git-update.sh`). Als Dienst-Nutzer im Repo
(`${HH_REPO_DIR:-/opt/hydrahive2}`):

```bash
cd /opt/hydrahive2
sudo -u hydrahive git fetch origin feat/browser-gpu
sudo -u hydrahive git checkout feat/browser-gpu
sudo bash installer/update.sh
```

`update.sh` läuft als root (`err "Bitte mit sudo / als root ausführen."`,
`installer/update.sh`, Abschnitt „root-Prüfung“), holt den Branch-Stand über `git fetch`+`merge
--ff-only` (`reset --hard` nur, wenn die Geschichte umgeschrieben wurde – dann mit Sicherungs-Tag, siehe
`git-update.sh`) und baut danach u. a.
die `.venv` neu, falls nötig.

### 2. HH_BROWSER_GPU=auto setzen

Der Installer legt eine Datei für zusätzliche Dienst-Umgebungsvariablen an,
die systemd per `EnvironmentFile=-$ENV_EXTRA` einliest
(`installer/modules/50-systemd.sh:71-91`, Kommentar in der Datei: „Änderungen
werden nach systemctl restart hydrahive2 wirksam“). Der richtige Ort ist also:

```bash
sudo tee -a /etc/hydrahive2/env <<'EOF'
HH_BROWSER_GPU=auto
EOF
```

(`/etc/hydrahive2` ist `HH_CONFIG_DIR`, Default aus `installer/install.sh`.)

### 3. Dienst neu starten

```bash
sudo systemctl restart hydrahive2
sudo systemctl status hydrahive2 --no-pager
```

(Dienstname und Befehl belegt in `installer/README.md:117,200-201`.)

### 4. Diagnose-Kommando

Im venv des Dienstes, als Dienst-Nutzer (gleiches HOME-Verfahren wie das
Werkzeug selbst, siehe `_browser_gpu_check.py` / `web_browser.py:192`):

```bash
sudo -u hydrahive /opt/hydrahive2/.venv/bin/python \
  -m hydrahive.tools._browser_gpu --check
```

Das Kommando läuft außerhalb von systemd, die Dienst-Umgebungsdatei ist dort nicht geladen.
`--check` setzt deshalb selbst `HH_BROWSER_GPU=auto`, wenn nichts gesetzt ist (sonst käme immer
„off“/Software). Ein anderer Modus lässt sich mit `sudo -u hydrahive env HH_BROWSER_GPU=on …` erzwingen.

(`.venv/bin/python` ist der im Installer durchgängig genutzte Pfad, z. B.
`installer/update.sh`.)

**Erwartete Ausgabe:**

- **Mit funktionierender GPU:** JSON mit `"software": false` und einem
  `renderer`, der `NVIDIA` enthält (üblich bei ANGLE/GL:
  `"ANGLE (NVIDIA Corporation, NVIDIA GeForce …/PCIe/SSE2, OpenGL 4.5.0)"` oder
  ähnlich – unter Linux mit `--use-angle=gl` steht dort OpenGL, nicht Direct3D; der genaue String ist
  nicht in diesem Code festgelegt).
- **Rückfall auf Software-Rendering:** `"software": true` und ein `renderer`,
  der `SwiftShader` (oder `llvmpipe`) enthält. `"mode"` zeigt dabei weiterhin
  `"auto"`. `"cdp_url"` ist `null`, wenn gar kein externes Chromium lief (keine GPU / kein
  Binary / Start fehlgeschlagen). Ist `"cdp_url"` gesetzt und trotzdem `"software": true`, lief das
  GPU-Chromium, nutzt aber SwiftShader (Treiber/Gruppen prüfen, `gpu-chromium.log`).

### 5. Klickweg im Chat (Sichtprüfung per Screenshot)

Den Agenten im Chat bitten, über das Werkzeug `web_browser` eine WebGL-Seite
zu öffnen und einen Screenshot zu machen, z. B.:

> Öffne https://get.webgl.org im Browser und mach einen Screenshot.

Script-Beispiel (wie in der Werkzeug-Beschreibung,
`core/src/hydrahive/tools/web_browser.py:40-41`):

```js
const buf = await page.screenshot({type:"jpeg", quality:50});
await saveScreenshot(buf, "webgl-check.jpg");
```

**Wo der Screenshot landet:** `saveScreenshot` schreibt relativ zu dem HOME,
mit dem `dev-browser` gestartet wurde. Das Werkzeug setzt dafür
`~/.config/hh-dev-browser-home` als `HOME`
(`core/src/hydrahive/tools/web_browser.py:192-196`), der Kommentar im
Werkzeug selbst nennt den Pfad `~/.dev-browser/tmp/shot.jpg`
(`web_browser.py:41`) – zusammen also:

```
~hydrahive/.config/hh-dev-browser-home/.dev-browser/tmp/webgl-check.jpg
```

(Den genauen Ort **auf der .2** bitte gegenprüfen – das ist aus dem Code
abgeleitet, nicht auf echter Hardware beobachtet.)

**Video:** Ist nicht Teil dieses PR. `web_browser` kann laut Code nur
Screenshots (`page.screenshot`/`saveScreenshot`); eine Aufzeichnungsfunktion
(Recording) ist im Werkzeug nicht vorhanden.

## Rückfall zurück auf `main` (nach dem Test)

Das Update bleibt auf dem ausgecheckten Branch. Wird `feat/browser-gpu` später gelöscht, scheitert
sonst `git fetch` und damit jedes Update. Deshalb nach dem Test:

```bash
cd /opt/hydrahive2
sudo -u hydrahive git checkout main
sudo bash installer/update.sh
```

## Sicherheit während des Tests

- Das GPU-Chromium hört nur auf `127.0.0.1` und nutzt einen **zufälligen** Debug-Port
  (`--remote-debugging-port=0`, der echte Port steht in `gpu-profile/DevToolsActivePort`, Profil 0700).
  Wer auf dem Host Zugriff auf Loopback hat, erreicht den Port trotzdem: der Debug-Port ist volle
  Browser-Kontrolle (auch `file://`). Prozess und Dateien (PID, Log, Sperre) sind 0600.
  **Offene Entscheidung (Till):** Agenten mit `shell_exec` teilen das Netz mit dem Dienst; eine
  nftables-Regel nach Nutzer oder ein Netz-Namespace für Agenten-Shells ist nicht Teil dieses PR.
- `--no-sandbox` setzt Playwright beim bisherigen headless-Start ebenfalls (keine Verschlechterung).
  `HH_BROWSER_GPU_SANDBOX=on` lässt das Flag weg – nur testen, wenn User-Namespaces funktionieren.
- Der Standard bleibt `HH_BROWSER_GPU=off`.

## Rückfall / Aufräumen

GPU-Modus wieder abschalten:

```bash
sudo sed -i '/^HH_BROWSER_GPU=/d' /etc/hydrahive2/env
echo 'HH_BROWSER_GPU=off' | sudo tee -a /etc/hydrahive2/env
sudo systemctl restart hydrahive2
```

`python -m hydrahive.tools._browser_gpu` stoppt dabei **nichts** von selbst –
das Modul kennt nur `--check` als Kommandozeilen-Aufruf (sonst
„Nutzung: …“-Fehler, siehe `__main__`-Block in `_browser_gpu.py`). Das externe GPU-Chromium wird beim
Herunterfahren/Neustart des Dienstes automatisch beendet (samt Profil `gpu-profile` mit den Cookies der
Agentensitzungen). Von Hand (als Dienst-Nutzer, sonst fehlt das Recht):

```bash
sudo -u hydrahive python3 -c "import os,signal;p=int(open('/home/hydrahive/.config/hh-dev-browser-home/gpu-chromium.pid').read());os.killpg(os.getpgid(p),signal.SIGTERM)"
```

(Pfad `<dev_home>/gpu-chromium.pid`, belegt in `_browser_gpu_proc.py`,
`pid_file`/`running_pid`.)

Log des externen Chromiums liegt daneben:

```
~hydrahive/.config/hh-dev-browser-home/gpu-chromium.log
```

(`_ensure_locked` in `_browser_gpu.py`.)

**Bei Fehlschlag:** den Inhalt von `gpu-chromium.log` und die JSON-Ausgabe von
`--check` an Hydra schicken.
