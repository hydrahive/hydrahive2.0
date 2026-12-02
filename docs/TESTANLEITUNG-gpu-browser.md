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
sudo -u hydrahive git checkout feat/browser-gpu
sudo bash installer/update.sh
```

`update.sh` läuft als root (`err "Bitte mit sudo / als root ausführen."`,
`installer/update.sh:26`), holt den Branch-Stand über `git fetch`+`merge
--ff-only` (kein `reset --hard`, verwirft nichts still) und baut danach u. a.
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
Werkzeug selbst, siehe `_browser_gpu_check.py` / `web_browser.py:177`):

```bash
sudo -u hydrahive /opt/hydrahive2/.venv/bin/python \
  -m hydrahive.tools._browser_gpu --check
```

(`.venv/bin/python` ist der im Installer durchgängig genutzte Pfad, z. B.
`installer/update.sh:214,269`.)

**Erwartete Ausgabe:**

- **Mit funktionierender GPU:** JSON mit `"software": false` und einem
  `renderer`, der `NVIDIA` enthält (üblich bei ANGLE/GL:
  `"ANGLE (NVIDIA, NVIDIA ... Direct3D11 vs_5_0 ps_5_0)"` oder ähnlich – der
  genaue String ist plattformabhängig, nicht in diesem Code festgelegt).
- **Rückfall auf Software-Rendering:** `"software": true` und ein `renderer`,
  der `SwiftShader` (oder `llvmpipe`) enthält. `"mode"` zeigt dabei weiterhin
  `"auto"`, `"cdp_url"` ist dann `null` (kein externes Chromium gestartet oder
  erreichbar).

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
(`core/src/hydrahive/tools/web_browser.py:177-180`), der Kommentar im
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

## Rückfall / Aufräumen

GPU-Modus wieder abschalten:

```bash
sudo sed -i '/^HH_BROWSER_GPU=/d' /etc/hydrahive2/env
echo 'HH_BROWSER_GPU=off' | sudo tee -a /etc/hydrahive2/env
sudo systemctl restart hydrahive2
```

`python -m hydrahive.tools._browser_gpu` stoppt dabei **nichts** von selbst –
das Modul kennt nur `--check` als Kommandozeilen-Aufruf (sonst
„Nutzung: …“-Fehler, siehe `_browser_gpu.py:242-246`). Ein bereits laufendes
externes GPU-Chromium muss über seine PID-Datei beendet werden:

```bash
kill "$(cat ~hydrahive/.config/hh-dev-browser-home/gpu-chromium.pid)"
```

(Pfad `<dev_home>/gpu-chromium.pid`, belegt in `_browser_gpu.py:112-113`,
`_running_pid`/`_pid_file`.)

Log des externen Chromiums liegt daneben:

```
~hydrahive/.config/hh-dev-browser-home/gpu-chromium.log
```

(`_browser_gpu.py:190`, `ensure_gpu_chromium`.)

**Bei Fehlschlag:** den Inhalt von `gpu-chromium.log` und die JSON-Ausgabe von
`--check` an Hydra schicken.
