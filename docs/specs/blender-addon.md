# Blender als zuschaltbares Zusatz-Modul (headless)

> **Status:** UMGESETZT (Till, 30.11.2026: „ja mache das“). Folgt dem Muster von `local-media-runtime.md`.
> **Anlass:** Till am 30.11.2026: Blender soll wie der Grafikcontainer im System-Fenster zuschaltbar sein, wenn eine große Grafikkarte da ist.

## Entscheidungen (Till, 30.11.2026)

| Frage | Entscheidung |
|---|---|
| Umfang | **Headless** (`bpy`, Skripte, Rendern). Eine Blender-Oberfläche im Browser ist ein eigenes Modul, das schon in Arbeit ist. |
| apt oder abkapseln | **Eigenes Programmpaket** von blender.org, nicht apt. Grund siehe unten. |
| Mindest-VRAM | **5 GB**, nur NVIDIA. Per `HH_BLENDER_MIN_VRAM_MIB` änderbar. |
| ComfyUI und Blender gemeinsam | **Ja, geteilte GPU.** Ein Render wartet, solange ein ComfyUI-Job läuft. |

## Warum nicht apt (gemessen 30.11.2026)

Das Ubuntu-Paket `blender` 5.0.1 enthält nur die CUDA- und OptiX-**Quelltexte** (`kernel.cu`) und keine fertig übersetzten GPU-Kerne (0 Dateien `.cubin`/`.ptx`/`.fatbin`). Zum Rendern bräuchte es den CUDA-Compiler (`nvcc`, mehrere GB) und müsste jeden Kernel zur Laufzeit bauen. Außerdem hängt die Version an Ubuntu.

Gewählt: **Blender 4.5.17 LTS** (`linux-x64.tar.xz` von `download.blender.org`, SHA-256 `b7d09d1a…ca0b8d` fest eingetragen). Auf einer RTX 5060 Ti (Blackwell) rendern **OptiX** und **CUDA** eine Testszene; das Bild wurde geprüft. Die 4.4-Release-Notes nennen die Unterstützung der RTX-50-Karten (PR#134170).

## Bausteine

| Teil | Datei |
|---|---|
| Installer | `installer/modules/73-blender.sh` (Sperre, Download, Prüfsumme, Entpacken, Start-Test) |
| Entfernen | `installer/modules/73-blender-uninstall.sh` |
| Runner | `installer/local-media-ctl.sh` (neue feste Wörter `blender-install`, `blender-uninstall`) |
| Update | `installer/update.sh` pflegt Blender nur, wenn `$HH_CONFIG_DIR/blender.enabled` existiert |
| Status | `core/src/hydrahive/system/blender_status.py` |
| API | `core/src/hydrahive/api/routes/system_blender.py` (`/api/system/blender/{status,install,uninstall,log}`) |
| GPU-Sperre | `core/src/hydrahive/system/gpu_lock.py` |
| Werkzeug | `core/src/hydrahive/tools/blender_run.py` (Kategorie `media`) |
| Oberfläche | Karte „3D / Blender“ unter System → Erweiterungen (`BlenderCard.tsx`) |

Ort: `$HH_DATA_DIR/blender/<version>/`, `current` zeigt auf die aktive Version; ältere Versionen werden beim Update entfernt.

## Sicherheit

- **Ein Runner, eine Anfrage-Datei.** Blender nutzt dieselbe Datei (`.local_media_request`) und denselben root-Dienst wie Local Media. Eine Blender-Installation und eine ComfyUI-Installation laufen nie gleichzeitig; ein zweiter Klick bekommt 409.
- **Feste Wörter.** Die Anfrage enthält nur `blender-install` oder `blender-uninstall`. Pfade, Version und Prüfsumme kommen nie aus der Oberfläche.
- **Sperre doppelt:** im Backend (Knopf gesperrt, API 409) und im Installer-Skript selbst (`HH_BLENDER_FORCE=1` übersteuert nur beim Skriptaufruf, nicht über die API).
- **Prüfsumme vor dem Entpacken.** Stimmt sie nicht, wird nichts installiert. Eine andere Version braucht zwingend `HH_BLENDER_SHA256`.
- **„Installiert“ heißt: Marker UND ausführbares Programm.** Ein abgebrochener Lauf gilt nicht als installiert, und das Entfernen bleibt möglich.
- **Das Skript des Agenten läuft immer in der bwrap-Sandbox** (unabhängig von `HH_AGENT_SANDBOX`): nur der eigene Workspace beschreibbar, Blender schreibgeschützt, **kein Netz** (`--unshare-net`), kein `/home`, kein HydraHive-Datenordner. Fehlt bwrap, wird nichts ausgeführt (fail-closed). Die `/dev/nvidia*`-Geräte werden nur für GPU-Läufe durchgereicht.

## GPU gemeinsam nutzen

`gpu_lock.lease()` lässt immer nur einen Verbraucher zu. ComfyUI (lokaler Lauf in `video_backends/_runner.py`) und Blender (`device=gpu`) tragen sich dort ein. Blender fragt zusätzlich die ComfyUI-Warteschlange ab (`/queue`), damit auch Jobs aus der ComfyUI-Oberfläche zählen. Ein entferntes ComfyUI (anderer Rechner) zählt nicht. Wartezeit bis zu 15 Minuten, dann Fehler mit Hinweis auf `device=cpu`. Ein Neustart des Dienstes gibt die GPU frei (Speicher im Prozess).

Grenze: Die Sperre gilt innerhalb eines HydraHive-Prozesses. Programme außerhalb von HydraHive, die die GPU nutzen, kennt sie nicht (nur die ComfyUI-Warteschlange wird zusätzlich gelesen).

## Nicht Teil dieser Etappe

- Blender-Oberfläche im Browser (eigenes Modul).
- Blender-MCP-Anbindung an eine laufende Instanz.
- Container-Isolation statt bwrap: später möglich, weil `blender_run` nur über `build_argv` startet.
- Neue Blender-Version: `DEFAULT_VERSION`/`DEFAULT_SHA256` in `73-blender.sh` ändern; das Update spielt sie bei eingeschaltetem Blender ein.

## Aufruf aus Modulen

Module (z. B. die 3D-Werkstatt) rufen Blender ohne Agenten auf: `hydrahive.system.blender_api.run_script(workspace=…,
script=…, owner=…, args=[…], device="cpu"|"gpu", timeout=…, read_only_dirs=[…])`.

- Gleiche Bausteine wie das Werkzeug `blender_run` (Sandbox ohne Netz, nur der Workspace beschreibbar, GPU-Sperre).
- `script`: Code (Text) oder Pfad. Ein Pfad muss im Workspace liegen oder in einem Ordner aus `read_only_dirs`.
- `read_only_dirs`: nur Ordner unter dem Modul-Verzeichnis, schreibgeschützt eingeblendet. So müssen Modul-Skripte
  nicht in den Workspace kopiert werden.
- `args` landen hinter `--` (im Skript: `sys.argv[sys.argv.index("--") + 1:]`).
- Fehler: `BlenderUnavailable` (Blender oder bwrap fehlt), `BlenderInputError`, `gpu_lock.GpuBusy`.
  Das Ergebnis `BlenderRunResult` hat `exit_code`, `stdout_tail`, `stderr_tail`, `timed_out`, `duration_s`, `ok`.
