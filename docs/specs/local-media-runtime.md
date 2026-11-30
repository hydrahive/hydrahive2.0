# Spec: Local Media Runtime

Status: APPROVED
Datum: 2026-09-05
Pilot: `tills-master-wks` (RTX 5060 Ti, 16 GiB VRAM)

## Was

Lokale Bild- und Videogenerierung wird als optionale GPU-Extension betrieben. HydraHive Core enthält nur die leichtgewichtige Backend-Registry und das Job-Routing; Atelier bleibt die kreative Oberfläche. Auf einem ausgewählten GPU-Node läuft ein authentifizierter HydraHive Media Worker vor einer ausschließlich lokal gebundenen ComfyUI-Instanz.

## Warum

Installationen ohne GPU dürfen keine CUDA-/ROCm-Pakete, Modelle oder Generierungsdienste erhalten. Gleichzeitig kann die GPU auf einer Workstation oder einem Compute-Node statt auf dem HydraHive-Server liegen. Die Trennung hält den Core klein und erlaubt mehrere spezialisierte Generierungsnodes.

## Architektur

```text
Atelier / Agent-Tools
        |
HydraHive Media-Backend-Registry
        |
gekoppelter, authentifizierter Media Worker auf GPU-Node
        |
ComfyUI auf localhost
        |
Bild-/Video-Workflows und Modelle
```

### Verantwortungen

- **Core:** Modellkatalog, Standardmodelle, Job-Routing, Ergebnisübertragung und Backend-Konfiguration.
- **Atelier-Modul:** Prompting, Charaktere, Galerie, Videojobs, Timeline und Filmexport.
- **Local Media Runtime Extension:** GPU-Abhängigkeiten, Worker, ComfyUI, Modelle, Workflows, Prozess-/VRAM-Steuerung.

### Verhalten ohne GPU/Extension

- keine Runtime-Installation und keine Modelldownloads,
- keine lokalen Modelle im Katalog,
- Cloud-Backends bleiben unverändert nutzbar,
- Admin kann auf einem geeigneten Node bewusst die Einrichtung starten.

## Media-Worker-Vertrag

Der Worker ist die einzige Netzwerkgrenze. ComfyUI bindet ausschließlich an localhost.

- `GET /health`
- `GET /capabilities`
- `GET /models`
- `GET /workflows`
- `POST /jobs`
- `GET /jobs/{id}`
- `DELETE /jobs/{id}`
- `GET /jobs/{id}/result`

Jeder Endpoint verlangt eine node-gebundene, widerrufbare Authentifizierung. Jobs und Resultate sind an Node, HydraHive-Instanz und Job-ID gebunden.

## Sicherheit

- keine frei erreichbare ComfyUI-API im LAN,
- keine ungeprüften Ziel-URLs pro Job,
- `api_base` wird aus gekoppelten Nodes erzeugt, nicht aus Generierungsrequests,
- Modell- und Workflow-IDs müssen aus dem Worker-Katalog stammen,
- Größenlimits für Workflow, Prompt, Referenzbilder und Ergebnisse,
- Pfad-Traversal verhindern; Dateinamen nie ungeprüft übernehmen,
- begrenzte Parallelität, Timeouts, Abbruch und Cleanup,
- keine Shell-Interpolation mit Modell-/Workflow-/Promptwerten,
- Modelle werden nur nach Größen-/Lizenzbestätigung heruntergeladen,
- Credentials nie in Logs, URLs oder Frontendantworten.

## VRAM-Modi

- `parallel`: Ollama und ComfyUI dürfen gleichzeitig geladen bleiben.
- `auto-release`: Ollama vor Media-Job entladen, ComfyUI ausführen, danach GPU freigeben.
- `media-only`: Node ausschließlich für Bild/Video.

Der Pilot startet mit `parallel`; erst Messwerte dürfen einen Wechsel auf `auto-release` auslösen.

## Pilot-Fakten

Read-only geprüft am 2026-09-05:

- Host: `tills-master-wks`
- GPU: NVIDIA GeForce RTX 5060 Ti
- VRAM: 16.311 MiB
- NVIDIA-Treiber: 595.84
- Docker vorhanden
- ComfyUI noch nicht installiert/als User-Service registriert
- freier Speicher: ca. 399 GiB

## Installation und Updates

**Seit 2026-09-26 Opt-in** (Plan `docs/plans/local-media-opt-in.md`). Vorher lief
die Einrichtung auf jedem Rechner mit `nvidia-smi` automatisch bei Install und
Update. Auf einem Server mit 5-GB-Karte wurden so ungefragt ~33 GB geladen.

- **Einschalten:** System-Fenster → „Lokale Bild-/Videogenerierung“ →
  Installieren, oder bei der Installation `HH_INSTALL_LOCAL_MEDIA=yes`
  (Wizard-Standard: nein).
- **Sperre:** ohne NVIDIA-GPU, unter 12 GB Grafikspeicher
  (`HH_MEDIA_MIN_VRAM_MIB`) oder unter 40 GB freiem Platz ist der Knopf
  gesperrt, die API antwortet mit 409, und `72-local-media.sh` bricht vor Docker
  und Downloads ab. `HH_MEDIA_FORCE=1` übersteuert das nur im Skript.
- **Zustand:** Marker `$HH_CONFIG_DIR/local-media.enabled`. `update.sh` pflegt
  die Runtime nur mit Marker. Ein Fehler dabei ist eine Warnung, kein Abbruch.
  Rechner mit bestehendem Container `hydra-comfyui` erhalten den Marker
  einmalig automatisch.
- **Entfernen:** gleicher Knopf, dann „Entfernen“
  (`72-local-media-uninstall.sh`): Container, Image, Modelle, ComfyUI-Daten,
  Backend `local-gpu` und Standard-Modelle, die darauf zeigen. Docker und das
  NVIDIA Container Toolkit bleiben.
- **Ablauf:** API → `$HH_DATA_DIR/.local_media_request` (nur `install` oder
  `uninstall`) → `hydrahive2-local-media.timer/.service` (root) →
  `installer/local-media-ctl.sh` → Log `/var/log/hydrahive2-local-media.log`.

`72-local-media.sh` selbst sorgt für Docker und das signierte NVIDIA Container
Toolkit, testet `--gpus all`, lädt das gepinnte ComfyUI-Image und startet es
ausschließlich auf `127.0.0.1:8188`.

Offen: `node-agent/scripts/setup-local-media.sh` (Compute-Node) läuft noch
automatisch bei jeder NVIDIA-GPU. Umstellung folgt separat.

### Umsetzung

### P1: Routing vervollständigen

- gemeinsamer lokaler Media-Job-Runner für `image|video`,
- lokale Standardmodelle in `generate_image` und `generate_video`,
- Atelier-Bild- und Videojobs über dieselbe Core-Registry,
- Resultate in bestehende Galerie-/Video-Stores.

### P2: Optionale Extension

- Media Worker und authentifizierter Node-Vertrag,
- ComfyUI nur localhost,
- explizite Extension-Installation statt Core-Abhängigkeit.

### P3: Geführte Node-Installation

- GPU-Erkennung,
- Profile Bild/Video/beides,
- Modellgröße und Lizenz bestätigen,
- automatische Backend-Registrierung.

### P4: WKS-Pilot

- Bildworkflow,
- Text-to-Video und Image-to-Video,
- E2E bis Galerie/Timeline,
- VRAM-Messung neben Ollama.

## Zusatzmodelle

Zusätzlich zu den Basismodellen gibt es einen festen Katalog
`installer/local-media-models.json` (eine Quelle der Wahrheit für Shell und
Python). Erster Eintrag: Hunyuan3D 2.1 für die 3D-Werkstatt (Modul `bild3d`),
Ziel `models/checkpoints/` im ComfyUI-Modellordner. Module dürfen dort nicht
schreiben; geladen wird nur über diesen Weg.

- Katalogeintrag: `id` (`[a-z0-9.-]`, höchstens 48 Zeichen), Name, Zweck,
  Zielordner (feste Liste), Dateiname ohne Pfadanteile, URL (nur
  `https://huggingface.co/`), exakte Größe, sha256, Lizenztext.
- Anfrage: `POST /api/system/local-media/models/{id}/install` (nur Admin) mit
  `{"confirm_size_bytes": <exakte Größe>, "accept_license": true}`. Ohne
  beides oder mit falscher Größe antwortet die API mit 400; ist Local Media nicht
  installiert, mit 409. In die Anfrage-Datei gelangt nur `model:<id>`.
- `local-media-ctl.sh` (root) prüft die id gegen das Muster und den Katalog und
  holt URL, Ordner, Datei, Größe und Prüfsumme **aus dem Katalog**, nie aus der
  Anfrage. Geladen wird mit derselben Funktion `download_model`
  (`installer/lib/local-media-download.sh`, auch von `72-local-media.sh`
  genutzt): fortsetzen, Größe und sha256 prüfen. Bei falscher Prüfsumme wird
  die Datei gelöscht und der Lauf meldet FEHLER. Nach Erfolg liegt eine Marke
  `models/.catalog/<id>`.
- `GET /api/system/local-media/models` liefert den Katalog (ohne URL und
  Prüfsumme) mit Status `missing`, `present` oder `loading`.
- System-Fenster, Karte Local Media: Liste „Zusatzmodelle“ mit Größe, sichtbarem
  Lizenztext, Häkchen „Lizenz gelesen“ und Knopf „Laden“ (mit Bestätigungsdialog).
- Sicherheit des root-Ablaufs (Review #857): Geladen wird nur in einen frisch
  angelegten Ordner unter `models/` und per `mv -T` an den Zielort gesetzt;
  Symlinks (`$MEDIA_ROOT`, `models`, Zielordner, `.catalog`, Ziel, Marke) und
  fremde Besitzer brechen ab. curl erlaubt nur https (auch nach Weiterleitung)
  und begrenzt die Größe; die Datei muss exakt die Katalog-Größe und sha256
  haben. Eine Anfrage-Datei, die ein Symlink ist, wird verworfen; unbekannte
  Anfragen erscheinen nicht roh im Log. Die API legt die Anfrage atomar ab
  (zwei Klicks gleichzeitig: genau einer gewinnt, der andere bekommt 409).
- **Grenze der Bestätigung:** Die Pflicht-Bestätigung von Größe und Lizenz gilt
  für UI und API. Sie schützt nicht gegen lokalen Code, der unter der
  Dienst-UID läuft: Er kann die Anfrage-Datei `model:<id>` selbst schreiben,
  wie schon `install`/`uninstall`. Auch dann lädt der root-Dienst nur
  Katalog-Einträge. Dass root Dateien aus dem Dienst-eigenen `/opt/hydrahive2`
  ausführt, ist ein getrenntes, bereits bestehendes Thema (eigener Task).
- Kein automatischer Download, keine Modelle anderer Quellen.

## Akzeptanzkriterien

- Eine Installation ohne GPU bleibt unverändert und lädt keine Runtime-Artefakte.
- Ein Admin kann gezielt einen geeigneten GPU-Node erweitern.
- Lokale Modelle erscheinen nur bei erreichbarer, gekoppelter Runtime.
- Standard-Bild- und Standard-Videomodell können `local:`-IDs verwenden.
- Agent-Tools und Atelier routen dieselbe lokale Modell-ID identisch.
- Bildresultate landen in der Galerie, Videoresultate im Video-Store/Timeline.
- Worker-Ausfall erzeugt einen verständlichen Jobfehler und keinen Cloud-Fallback.
- Cloud-Pfade bleiben regressionsfrei.
