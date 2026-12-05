# Zielgesteuerter Zugriff für Projekt-Agenten (statt harter ssh/incus-Sperre)

Status: **Entwurf, wartet auf Tills Freigabe (E0)**. Ziel: `hydrahive2-modules/ziele/agent-ziel-zugriff.md`.
Vorgänger: Vorfall 20.11./22.11.2026 (`tools/_shell_guard.py`, `tools/_shell_guard_downloads.py`),
Harakiri-Schutz (`docs/specs/harakiri-confirm-noise.md`), Hintergrund-Aufträge (`docs/specs/agent-background-delegation.md`).

## 1. Problem, Ziel, Abgrenzung

### 1.1 Ist-Stand (Code, Stand a9a41e8d)

| Stelle | Verhalten heute |
|---|---|
| `tools/_shell_guard.py` `_segment_reason` | `incus\|lxc\|docker\|podman\|nerdctl` + `exec\|run\|shell\|attach\|console` → Ablehnung für `GUARDED_TYPES = {project, specialist}`; ssh/scp/sftp/… (`_REMOTE`) pauschal abgelehnt; Meldung `_MSG_TAIL`, Marker `BLOCK_MARKER`. |
| `tools/shell.py:_execute` (Z. 234) | ruft `_shell_guard.blocked_reason(cmd, ctx.agent_id)` **vor** der Ausführung; Ablehnung → `_record_block` (errors_log `shell.guard`). |
| `tools/_container_exec.py` | Harakiri-Ausnahme für `incus\|lxc exec <ct>`; kennt `protected_containers()` aus `HH_PROTECTED_CONTAINERS` (Default `hydrahive2-stt,hydrahive2-tts`), `_VALUE_OPTS`, `_host_substitution`. |
| `runner/_runner_tools.py` (Z. 110–140) | `shell_confirm_reason(cmd)` → `tool_confirmation.register` → SSE `ToolConfirmRequired` → `tool_confirmation.wait(timeout=_confirm_timeout(ctx))`; Chat/Delegation warten unbegrenzt, sonst Limit. Entscheidung ≠ `approve` → `_NOT_RUN`. |
| `runner/tool_confirmation.py` | `Decision = Literal["approve","deny"]`, Pending-Store je `call_id`, `pending_for(session_id)`. |
| `api/routes/sessions.py:179` | `POST /api/sessions/{sid}/tool-confirm/{cid}` mit `{decision}`; nur `approve\|deny`; `check_owner`. |
| `frontend/src/features/chat/ToolConfirmBanner.tsx` | Zwei Knöpfe (Ablehnen/Erlauben), zeigt `reason`. |
| `containers/db.list_for_project`, `vms/db.list_for_project` | Zuweisungen pro Projekt; `Container.name`, `.ipv4`, `.node_id`; `VM.name`, `.runtime` (`qemu\|incus`), `.runtime_ref`, `.node_id` (kein IP-Feld). |
| `ToolContext` (`tools/base.py`) | hat `agent_id`, `user_id`, `project_id`, `origin` (`chat\|delegation\|handoff\|other`), `channel`. |

Folge: Ein Projekt-Agent kann einen zugewiesenen Testcontainer starten/stoppen, aber nichts darin ausführen.

### 1.2 Ziel

Aus der Pauschal-Sperre für `incus|lxc exec` (E1) und später `ssh` (E3) wird eine **Ziel-Prüfung**:
Das Ziel (Containername bzw. Host/IP) wird aus dem Befehl gelesen und gegen Hart-Verbot, Projekt-Zuweisung
und globale Allowlist geprüft. Ergebnis ist genau eine von drei Entscheidungen `allow | confirm | deny`
mit Grund (Abschnitt 2). `confirm` nutzt das vorhandene Bestätigungs-Popup, erweitert um *Immer erlauben* (Abschnitt 4).

### 1.3 Abgrenzung

| Nicht Teil dieses Vorhabens | Grund |
|---|---|
| Projekt in Container verlagern (`projects/execution.py`, `execution.mode=container`) | Von Till ausdrücklich abgelehnt: Samba-Freigaben, mehrere Server pro Projekt, Allowlist-Tools. |
| `docker\|podman\|nerdctl exec/run/…` | Bleiben pauschal gesperrt (wie heute). Eigene spätere Etappe, siehe §7 Frage F6. |
| `incus\|lxc run/shell/attach/console`, `incus file push/pull` | Bleiben gesperrt. `shell/console/attach` sind interaktiv (kein TTY in `shell_exec`), `run` erzeugt Instanzen. |
| sudo/doas/su/pkexec/runuser/nsenter/chroot/setpriv, Geheimnis-Pfade, Download-Sperre | `_shell_guard` bleibt dafür **unverändert**; die Ziel-Prüfung läuft nur, wenn diese Prüfungen nichts finden. |
| scp/sftp/rsync `host:`/nc/socat/mosh/telnet | Bleiben gesperrt; nur `ssh` wird in E3 geöffnet (F5). |
| Master/Buddy (`type` nicht in `GUARDED_TYPES`) | Unverändert frei. |
| Echte Isolation (eigener Unix-User je Projekt) | Bleibt die eigentliche Mauer (`ziele/agenten-projekt-isolation.md`); dies hier ist Wortliste + Ziel-Erkennung, kein Shell-Parser. |

## 2. Entscheidungslogik und Ziel-Parser

### 2.1 Reihenfolge (erste zutreffende Zeile gewinnt)

Gilt nur für Agent-Typ `project`/`specialist`. Vorher laufen unverändert alle bisherigen Prüfungen von
`_shell_guard.check_text` für **alle anderen** Segmente und den Gesamttext (Rechte-Ausweitung, Geheimnis-Muster,
Download-Sperre). Findet eine davon etwas → `deny` wie heute. Nur das Segment `incus|lxc exec …` (E1) bzw.
`ssh …` (E3) geht statt in die Pauschal-Sperre in die Ziel-Prüfung.

| # | Bedingung | Entscheidung | Grund (Text im Ergebnis/Popup) |
|---|---|---|---|
| 1 | Ziel nicht erkennbar (§2.2: `$var`, `$( )`, Backtick, Glob, fehlt, unbekannte Option, verschachtelt) | `deny` | „Ziel von `incus exec` nicht eindeutig erkennbar“ |
| 2 | `remote:name` oder `--project` | `deny` | „Andere Incus-Gegenstelle/-Projekt ist gesperrt“ |
| 3 | Ziel in Hart-Verbot: `protected_containers()` ∪ `{flowki}` ∪ Hart-Verbot-Liste (§3.2) | `deny` | „`<ziel>` ist hart gesperrt“ – nie per Popup/Allowlist freischaltbar |
| 4 | Container privilegiert oder mit Host-Einhängung außerhalb erlaubter Bereiche (§3.5); Abfrage scheitert | `deny` | „`<ziel>` ist privilegiert/hat Host-Einhängung“ (fail-closed) |
| 5 | Ziel dem Projekt `ctx.project_id` zugewiesen (Name, bei ssh auch `ipv4`) | `allow` | – |
| 6 | Ziel auf globaler Allowlist (§3.1), Art passt (`container`/`host`) | `allow` | – |
| 7 | sonst, Agent-Typ `project` **und** `ctx.origin ∈ {chat, delegation}` | `confirm` | „Unbekanntes Ziel `<ziel>` (Container) – einmal/immer erlauben?“ |
| 8 | sonst (Spezialist, `origin ∈ {handoff, other}`: Zeitplan, Messenger, Butler, ask_agent) | `deny` | „Unbekanntes Ziel `<ziel>`, kein Mensch zum Bestätigen“ + `_MSG_TAIL` |

Mehrere Ziel-Segmente in einem Befehl (`incus exec a -- x && incus exec b -- y`): jedes einzeln bewerten,
Gesamtergebnis = schlechtestes (`deny` > `confirm` > `allow`). Bei `confirm` nennt das Popup **alle**
unbekannten Ziele; *Immer erlauben* trägt alle ein.

Hart-Verbot (Zeile 3) steht **vor** Zuweisung und Allowlist: Auch ein zugewiesener oder eingetragener
`hydrahive2-stt` bleibt gesperrt (A3).

### 2.2 Parser `incus|lxc exec` (E1)

Erkennung über `_command_words` (überspringt `VAR=…` und Wrapper wie `env`, `timeout`, `nice`).

| Form | Ergebnis |
|---|---|
| `incus exec <ct> -- <cmd…>` / `lxc exec <ct> -- <cmd…>` / `/usr/bin/incus exec …` | Ziel `<ct>` |
| `incus exec <ct> <cmd…>` (ohne `--`) | Ziel `<ct>` (erstes Positional) |
| Optionen zwischen `exec` und Ziel: `--cwd X`, `--env K=V`, `--user N`, `--group N`, `--mode M` (auch `--opt=wert`), Schalter `-t -T -n --force-interactive --force-noninteractive --disable-stdin` | übersprungen, Ziel danach |
| `incus -q exec …` / `incus --quiet exec …` | erlaubt wie oben |
| jede andere globale Option vor `exec` (`--project`, `--force-local`, …) oder unbekannte exec-Option | `deny` (Zeile 1/2) |
| Ziel entspricht nicht `^[a-zA-Z][a-zA-Z0-9-]{0,62}$` (= `containers/models.NAME_RE`) nach Entfernen umschließender Quotes | `deny` – fängt `$c`, `${c}`, `*`, `?`, `[…]`, `{a,b}`, Backtick, `~` |
| `remote:ct` (Doppelpunkt im Ziel) | `deny` (Zeile 2) |
| Host-Ersetzung im Segment außerhalb einfacher Quotes: `$( )`, Backtick, `<( )`, `>( )` (`_container_exec._host_substitution`) | `deny` – führt der Host aus |
| verschachtelt: `bash -c '… incus exec …'`, `$(incus exec …)`, `xargs incus exec …`, `sudo incus …` | `deny` (sudo schon durch Rechte-Ausweitung) |
| `incus exec` ohne Ziel | `deny` |
| `incus run\|shell\|attach\|console`, `docker\|podman\|nerdctl exec\|run\|…` | unverändert gesperrt (bisheriger Text) |

Der Befehl **im** Container (nach dem Ziel) wird nicht als Host-Befehl bewertet; die bestehenden
Gesamttext-Prüfungen (Geheimnis-Muster, Download-Text) laufen aber weiter über den ganzen String
(konservativ, siehe F3). Host-Umleitungen (`> /etc/x`) bleiben Sache des Harakiri-Schutzes.

Fehlalarm-Gegenprobe (A10): Erkennung nur am **Befehlswort** eines Top-Level-Segments (`split_top_level`
respektiert Quotes). `grep -E 'ssh|incus' datei`, `echo "incus exec x"`, `git log --grep=incus` → kein Ziel-Segment
→ Ziel-Prüfung läuft nicht → erlaubt wie heute.

### 2.3 Parser `ssh` (E3)

| Form | Ergebnis |
|---|---|
| `ssh [opts] [user@]host [remote-cmd…]`, `ssh ssh://[user@]host[:port]` | Ziel `host` |
| `host` | IPv4/IPv6-Literal oder Name `^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$`; `user` `^[a-z_][a-z0-9_-]{0,31}$`; sonst `deny` |
| erlaubte Optionen | `-p N`, `-l user`, `-4 -6 -a -q -v -T -n -C`, `-o` nur mit `ConnectTimeout`, `ServerAliveInterval`, `ServerAliveCountMax`, `BatchMode`, `LogLevel` |
| **verboten** (`deny`, Zeile 1) | `-F -i -J -A -S -M -W -L -R -D -f -N -G -E`, `-o ProxyCommand\|ProxyJump\|LocalCommand\|PermitLocalCommand\|IdentityFile\|IdentityAgent\|CertificateFile\|ForwardAgent\|RemoteCommand\|Include\|ControlPath\|ControlMaster\|PKCS11Provider\|SecurityKeyProvider\|KnownHostsCommand`, jede unbekannte Option |
| Vergleich Ziel ↔ Allowlist | rein textuell (Name gegen Name, IP gegen IP), **keine DNS-Auflösung** (kein Rebinding) |
| `scp sftp sshpass autossh mosh rsync host: nc socat` | unverändert gesperrt |

Remote-Befehl nach dem Host läuft auf der Gegenstelle; lokal zählt nur Host-Ersetzung (`deny` wie §2.2).
Erlaubte ssh-Aufrufe werden vor dem Start umgeschrieben (§4.5); `-a` (Agent-Forwarding aus) ist harmlos und erlaubt.

## 3. Allowlist, Hart-Verbot, Audit, Rechte

### 3.1 Datenmodell

Eine Datei, zwei Listen. Ablage nach vorhandener Konvention für System-JSON (`settings/_paths.py`:
`config_dir / "<name>.json"`, wie `research_apis.json`, `api_keys.json`; central-configuration.md §4.2/§5:
Ebene **System**, ändert nur Admin): neues `settings.agent_targets_config = config_dir / "agent_targets.json"`,
Modus `0600`, atomar geschrieben (`tmp` + `replace`, Muster `research/store._save_overrides`).
Neues Modul `hydrahive/agent_targets/store.py` (einzige Lese-/Schreibstelle, Lock gegen parallele Schreiber).

```json
{
  "version": 1,
  "allow": [
    {"id": "01J…", "kind": "container", "value": "hh-pytest",
     "added_by": "till", "added_at": "2026-12-05T03:20:00+01:00",
     "source": "popup", "session_id": "01a…", "agent_id": "…", "project_id": "…", "note": ""}
  ],
  "hard_deny": [
    {"id": "01J…", "kind": "host", "value": "192.168.178.197",
     "added_by": "till", "added_at": "…", "source": "admin", "note": "Tills Workstation"}
  ]
}
```

| Feld | Werte / Regel |
|---|---|
| `kind` | `container` (Incus-Name, `NAME_RE`) · `host` (IP-Literal oder Hostname, §2.3) |
| `value` | normalisiert: Kleinbuchstaben, ohne Quotes, IPv6 kanonisch; Duplikate (kind+value) werden zusammengeführt, Audit-Felder des ersten Eintrags bleiben |
| `source` | `popup` (Immer erlauben) · `admin` (Admin-Abschnitt) · `seed` (Installer/Default) |
| `added_by` | Nutzername aus dem Request (bei `popup`: wer im Popup geklickt hat, nicht der Agent) |
| Fehlende/defekte Datei | Allowlist = leer, Hart-Verbot = nur eingebaute Liste (§3.2), Warnung im Log – **fail-closed** |

Keine Geheimnisse in der Datei, daher keine Verschlüsselung. Liest der Guard pro Aufruf (mtime-Cache),
damit Änderungen ohne Neustart wirken (wie `protected_containers()`).

### 3.2 Hart-Verbot

| Quelle | Inhalt | Änderbar |
|---|---|---|
| eingebaut | `protected_containers()` (`HH_PROTECTED_CONTAINERS`, Default `hydrahive2-stt,hydrahive2-tts`) ∪ `{"flowki"}` | nur per ENV/Code |
| `agent_targets.json` `hard_deny` | z. B. Tills Workstation, Produktiv-Hosts, Hauptserver-IP | nur Admin |

Hart-Verbot gewinnt immer (Tabelle §2.1 Zeile 3). Ein Allowlist-Eintrag, der ein Hart-Verbot trifft,
wird beim Schreiben mit `409 target_hard_denied` abgelehnt; *Immer erlauben* bietet das Popup dafür gar nicht an
(es kommt nie zu `confirm`).

### 3.3 Rechte und Routen (E2)

| Route | Recht | Wirkung |
|---|---|---|
| `GET /api/admin/agent-targets` | `require_admin` | beide Listen mit Audit-Feldern |
| `POST /api/admin/agent-targets/allow` · `/hard-deny` `{kind, value, note}` | `require_admin` | Eintrag mit `source=admin` |
| `DELETE /api/admin/agent-targets/{list}/{id}` | `require_admin` | Eintrag entfernen |
| `POST /api/sessions/{sid}/tool-confirm/{cid}` `decision=approve_always` | Session-Eigentümer **und** Rolle `admin` | schreibt mit `source=popup` (§4.2) |

Nicht-Admin: `403` auf alle Schreibrouten; im Popup fehlt für Nicht-Admins der Knopf *Immer erlauben*
(Server prüft trotzdem, F1). Agenten selbst haben **kein** Werkzeug zum Schreiben der Liste.
Fehlercodes über `coded()` mit de/en-Texten (`errors.json`).

### 3.4 Audit

| Ereignis | Ablage |
|---|---|
| Eintrag angelegt/entfernt (Admin oder Popup) | Felder im Eintrag (wer/wann/Quelle) **plus** Zeile in `errors_log` (`agent_targets.audit`, severity `info`) mit Aktion, Liste, kind, value, Nutzer – überlebt das Löschen eines Eintrags |
| Popup-Entscheidung (`approve_once`, `approve_always`, `deny`, `timeout`) | `errors_log` `shell.target` mit session/agent/project, Ziel, Entscheidung |
| Ablehnung durch Ziel-Prüfung | wie heute `_record_block` (`shell.guard`), Text nennt Ziel und Tabellenzeile |

Ein eigenes Audit-Log (wie `compute_audit_log`) ist nicht nötig; F4 fragt, ob Till eine eigene Tabelle will.

### 3.5 Privilegierte Container und Host-Einhängungen

Vor `allow`/`confirm` (Tabelle Zeile 4) fragt `_shell_targets` die Instanz ab:
`incus query /1.0/instances/<ct>` (wie `containers/_incus_inspect.info`, Timeout 5 s, Ergebnis 30 s gecacht).

| Befund in `expanded_config` / `expanded_devices` | Entscheidung |
|---|---|
| `security.privileged=true` | `deny` |
| `raw.lxc`, `raw.idmap`, `security.idmap.isolated=false` mit `raw.idmap` | `deny` |
| Gerät `type=disk` mit `source` außerhalb der erlaubten Wurzeln (Default: nur `settings.workspaces_dir`; weitere Wurzeln als Systemeinstellung `agent_targets.mount_roots`, F2) | `deny` |
| Gerät `type=unix-char\|unix-block\|usb` (Host-Geräte durchgereicht) | `deny` (`gpu` erlaubt, F2) |
| Abfrage scheitert / Instanz nicht vorhanden | `deny` |
| Container auf anderem Node (`node_id ≠ local`) | `deny` in E1 (lokales `incus` erreicht ihn nicht; F7) |

Befund am Host 05.12.: `host_is_lxc()` ist auf hydrahome falsch (`systemd-detect-virt --container` = `none`),
HydraHive-eigene Container sind dort also unprivilegiert; Altbestände können privilegiert sein → Prüfung bleibt Pflicht.

## 4. Popup, Hintergrund-Verhalten, SSH-Schlüssel

### 4.1 Ablauf (E1 + E2)

| Schritt | Stelle | Änderung |
|---|---|---|
| 1 | `tools/_shell_targets.py` (neu) | `decide(cmd, *, agent_type, project_id, origin) -> Decision(kind, targets, reason, row)`; reine Funktion, Daten über injizierbare Lookups (Zuweisung, Allowlist, Instanz-Info) → testbar mit Attrappen |
| 2 | `runner/_runner_tools.py` | für `shell_exec` zusätzlich zu `shell_confirm_reason`: `decide(...)` mit `ctx.agent_id/project_id/origin`. `confirm` → `register(..., kind="shell_target", targets=…, can_always=<Nutzer ist Admin>)` und `ToolConfirmRequired` mit denselben Feldern. `allow`/`deny` → kein Popup, weiter zu `execute_tool` (dort greift `deny`) |
| 3 | `runner/tool_confirmation.py` | `Decision = Literal["approve", "approve_always", "deny"]` (`approve` = *Einmal erlauben*, Wire-Wert bleibt für Altclients); `_Pending` und `pending_for` um `kind`, `targets`, `can_always` erweitert |
| 4 | Runner nach `wait` | `approve`/`approve_always` → Einmal-Freigabe als `contextvars.ContextVar` `_shell_targets.GRANT = (sha256(cmd), targets)` nur für **diesen** `execute_tool`-Aufruf, danach zurückgesetzt |
| 5 | `tools/shell.py` → `_shell_guard.blocked_reason(cmd, ctx)` | Signatur bekommt `ctx` statt `agent_id`. Ziel-Segmente: `allow` → frei; `confirm` → frei **nur** wenn `GRANT` exakt zu `cmd` und Zielen passt, sonst `deny` (Schutz gegen Wege am Runner vorbei); `deny` → wie heute mit `_MSG_TAIL` |
| 6 | Route `POST /api/sessions/{sid}/tool-confirm/{cid}` | akzeptiert `approve_always` nur wenn Pending `kind == "shell_target"`, `can_always` und Rolle `admin`, sonst `400 invalid_decision`/`403`. Schreibt **zuerst** alle `targets` per `agent_targets.store.add(source="popup", added_by=<Nutzer>, …)`, dann `resolve`. Schreibfehler → `500 agent_targets_write_failed`, Pending bleibt offen |
| 7 | Frontend `ToolConfirmBanner.tsx`, `useChat.ts` (`PendingConfirm`), `api.ts` (`toolConfirm`), Buddy-Seite | bei `kind === "shell_target"`: Titel „Unbekanntes Ziel“ + Ziel-Liste; drei Knöpfe *Ablehnen* / *Einmal erlauben* / *Immer erlauben* (letzter nur bei `can_always`). Sonst unverändert zwei Knöpfe |
| 8 | i18n `chat.json` de/en | `tool_confirm.target_title`, `.approve_once`, `.approve_always`, `.approve_always_hint`; `errors.json`: `target_hard_denied`, `agent_targets_write_failed` |
| 9 | Admin-Abschnitt (E2) | Systemverwaltung → Bereich „Agenten-Ziele“: zwei Tabellen (Allowlist, Hart-Verbot) mit Spalten Art, Wert, wer, wann, Quelle, Notiz; Entfernen-Knopf; Hinzufügen-Formular; nur Admin |

Verhalten (A4): *Einmal* → läuft; nächster gleicher Befehl → wieder Popup (Freigabe hängt an der ContextVar, nichts
gespeichert). *Immer* → Eintrag in `allow`, nächster Befehl → Tabelle Zeile 6 → ohne Popup. *Ablehnen* → `_NOT_RUN["deny"]`,
nicht ausgeführt. Nach Neuladen zeigt `pending_for` das Banner mit drei Knöpfen wieder.

### 4.2 Wer bekommt ein Popup (origin)

| Lauf | `ctx.origin` | Agent-Typ | Unbekanntes Ziel |
|---|---|---|---|
| Nutzer schreibt im Projekt-Chat | `chat` | project | Popup |
| Zustell-Lauf mit Spezialisten-Ergebnissen im Chat-Fenster | `delegation` | project | Popup (Chat wartet unbegrenzt) |
| Projekt-Agent per `ask_agent`/AgentLink beauftragt | `handoff` | project | **deny** (Auftraggeber ist ein Agent) |
| Zeitplan, Butler, Messenger, Zahnfee, sonstige | `other` | alle | **deny** |
| Spezialist (egal welcher origin) | – | specialist | **deny**, nie Popup; Zuweisung + Allowlist gelten (A5) |
| Master/Buddy | – | master/buddy | nicht betroffen (keine Sperre) |

Messenger (`communication/_agent_glue.py`), Zeitpläne (`schedules/execution.py`) und Butler rufen `runner.run` ohne
`origin` → `other` → deny ohne Popup. Ein Test sichert, dass nur `start_run_task` (`CHAT`) und `delegation_delivery`
`chat`/`delegation` setzen. Die Spezialisten-Regel prüft den Agent-Typ, nicht den origin.

### 4.3 Projekt-Bezug

`project_id` kommt aus `ctx.project_id` (vom Runner gesetzt). Fehlt sie, gibt es keine Zuweisungen, nur Allowlist/Popup.
Zuweisung zählt nur, wenn der Container in `containers_db.list_for_project` steht **und** `node_id == "local"`.
VMs: `runtime == "incus"` → `runtime_ref` bzw. `name` als Instanzname; QEMU-VMs haben keinen Incus-Namen und keine IP
in der DB → für `incus exec` nicht anwendbar, für ssh nur über Allowlist (F7).

### 4.4 SSH-Schlüssel-Konzept (E3)

| Punkt | Festlegung |
|---|---|
| Schlüssel | eigener `ed25519`-Schlüssel nur für Agenten, **nie** das SSH-Verzeichnis des Dienstnutzers `hydrahive` |
| Ablage | Unterordner `agent-ssh` in `settings.config_dir` (Systemkonfig-Verzeichnis): privater Schlüssel (0600), öffentlicher Schlüssel, `config`, `known_hosts`. Das Verzeichnis ist durch das bestehende Geheimnis-Muster in `_shell_guard` für `shell_exec` komplett gesperrt |
| Erzeugen | Admin-Knopf im Admin-Abschnitt (E3): `ssh-keygen -t ed25519 -N "" -C hydrahive-agent@<host>`; Oberfläche zeigt nur den **öffentlichen** Schlüssel |
| `config` (generiert) | `Host *` · `IdentityFile <privater Schlüssel>` · `IdentitiesOnly yes` · `IdentityAgent none` · `UserKnownHostsFile <known_hosts>` · `StrictHostKeyChecking yes` · `ForwardAgent no` · `ForwardX11 no` · `ClearAllForwardings yes` · `PermitLocalCommand no` · `ControlMaster no` · `ProxyCommand none` · `ProxyJump none` · `BatchMode yes` |
| Umschreibung | nach erfolgreicher Prüfung in `tools/shell.py:_rewrite_cmd`: `ssh -F <cfg> -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes <erlaubte opts> [user@]host [cmd]`. `-F` ⇒ weder System- noch Nutzer-ssh-Konfig werden gelesen; vorangestellte `-o` gewinnen (ssh nimmt den ersten Wert). `SSH_AUTH_SOCK` wird aus der Umgebung entfernt |
| Eintragen (Admin, von Hand) | auf dem Ziel: eigener Nutzer **ohne sudo**; in dessen `authorized_keys`: `from="<IP von hydrahome>",restrict,pty ssh-ed25519 AAAA… hydrahive-agent@hydrahome`. Dann Ziel in Allowlist (`kind=host`) und Host-Key per Admin-Knopf „Host-Key übernehmen“ in `known_hosts` (zeigt Fingerprint zur Bestätigung) |
| Nie | Schlüssel auf Tills Workstation oder Produktiv-Hosts (dort stehen sie im Hart-Verbot) |

## 5. Tests (TDD: erst rot, dann Code)

Neue Dateien: `core/tests/test_shell_targets.py` (Parser + `decide`, reine Funktion mit Attrappen),
`test_agent_targets_store.py`, `test_tool_confirm_always.py` (Runner + Route), `test_shell_guard_targets.py`
(Ende-zu-Ende über `shell._execute` mit Attrappen-Launcher). Frontend: `ToolConfirmBanner.test.tsx`.
Bestehende `test_shell_guard.py`, `test_shell_guard_downloads.py`, `test_protected_paths*.py`,
`test_tool_confirm*.py`, `test_project_container_exec.py` bleiben **unverändert grün**; einzige erlaubte
Anpassung: die Liste `GESPERRT` bekommt keine neuen Ausnahmen, `incus exec hydrahive2-stt -- bash` bleibt drin.

| # | Fall | Erwartung | A |
|---|---|---|---|
| T1 | `incus exec hh-test -- uname -a`, `hh-test` dem Projekt zugewiesen, project/chat | allow, kein Popup | A2 |
| T2 | wie T1 als Spezialist, origin other | allow | A5 |
| T3 | `incus exec hydrahive2-stt -- ls`, auch zugewiesen **und** in Allowlist | deny (Zeile 3) | A3 |
| T4 | `lxc exec flowki -- ls`, auch nach `approve_always`-Versuch | deny; Route lehnt Eintrag mit `409` ab | A3 |
| T5 | Eintrag im `hard_deny` + gleicher Wert in `allow` | deny | A3 |
| T6 | unbekannt, project, origin chat | confirm, `reason` nennt Ziel, `kind=shell_target`, 3 Knöpfe | A4 |
| T7 | T6 → `approve` | läuft; zweiter identischer Aufruf → wieder confirm | A4 |
| T8 | T6 → `approve_always` (Admin) | Eintrag mit `added_by/added_at/source=popup`; zweiter Aufruf allow | A4, A8 |
| T9 | T6 → `deny` | nicht ausgeführt, `_NOT_RUN["deny"]`, Launcher nicht aufgerufen | A4 |
| T10 | unbekannt, project, origin `other` / `handoff`; Spezialist mit origin chat | deny ohne `ToolConfirmRequired` | A5 |
| T11 | `incus exec $C -- ls`, `${C}`, `hh-*`, `hh-?`, `"$(echo x)"`, `` `x` ``, `{a,b}` als Ziel | deny | A6 |
| T12 | `incus exec hh-test -- cat $(cat /etc/passwd)` (Host-Ersetzung außerhalb einfacher Quotes) | deny | A6 |
| T13 | `incus exec remote:hh-test -- ls`, `incus --project x exec hh-test -- ls` | deny | A6 |
| T14 | zugewiesener Container mit `security.privileged=true` / Host-Disk `/` / `unix-block` / `raw.lxc` / Abfrage-Fehler | deny | A6 |
| T15 | Vorfall-Liste `test_shell_guard.VORFALL` + `sudo incus exec hh-test -- ls`, `nsenter -t 1 -m`, `chroot /`, `docker exec x ls`, `podman run …` | deny wie heute | A7 |
| T16 | `incus exec hh-test -- ls` kombiniert mit Geheimnis-Pfad oder `curl -o` im selben Befehl | deny (bestehende Prüfung gewinnt) | A7 |
| T17 | Nicht-Admin: `approve_always` an Route, `POST/DELETE /api/admin/agent-targets…` | 403, Datei unverändert | A8 |
| T18 | Admin: GET zeigt Einträge mit Audit-Feldern; DELETE entfernt; Audit-Zeile in `errors_log` | ok | A8 |
| T19 | defekte/fehlende `agent_targets.json` | Allowlist leer, Hart-Verbot eingebaut wirkt, kein Absturz | A8 |
| T20 | E3: `ssh hh-test uptime` (Allowlist host) → umgeschrieben mit `-F <cfg> -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes`, `SSH_AUTH_SOCK` fehlt | ok | A9 |
| T21 | E3: `ssh -F x h`, `-i k`, `-J j`, `-A`, `-o ProxyCommand=…`, `-oProxyJump=…`, `-o IdentityAgent=…`, `-L/-R/-D`, unbekannte Option | deny | A9 |
| T22 | E3: Lesen des Agenten-Schlüssel-Verzeichnisses oder des Dienstnutzer-SSH-Ordners per `cat`/`ls` | deny (Geheimnis-Muster) | A9 |
| T23 | `grep -E 'ssh\|incus' datei`, `echo "incus exec x"`, `git log --grep='incus exec'`, `incus list`, `incus info hh-test` | erlaubt (nicht als Ziel-Segment erkannt) | A10 |
| T24 | zwei Segmente `incus exec ok -- a && incus exec fremd -- b` | confirm nennt nur `fremd`; mit Hart-Verbot in einem Segment → deny | A3, A4 |
| T25 | GRANT-Bindung: Freigabe für Befehl A, Ausführung von Befehl B (anderer Hash) | deny | A4 |

Mutanten (je muss mindestens ein Test rot werden): Hart-Verbot nach Allowlist statt davor (T3/T5) · `origin`-Prüfung
entfernt (T10) · Agent-Typ-Prüfung Spezialist entfernt (T10) · `NAME_RE` durch „nicht leer“ ersetzt (T11) ·
`_host_substitution` ausgelassen (T12) · Doppelpunkt-Prüfung entfernt (T13) · Privileg-Prüfung `return False` (T14) ·
Admin-Check in Route entfernt (T17) · GRANT ohne Hash-Vergleich (T25) · Erkennung per Teilstring statt Befehlswort (T23).

## 6. Etappen

| Etappe | Inhalt | PR |
|---|---|---|
| E0 | diese Spec, Selbstprüfung; Till gibt frei | dieser Draft-PR |
| E1 | `tools/_shell_targets.py`, `agent_targets/store.py` (lesen + `add`), `_shell_guard`/`shell.py` mit `ctx`, Runner-Popup mit `approve`/`deny`, Privileg-Prüfung; nur `incus\|lxc exec`; T1–T16, T19, T23–T25; echte Probe A2 erst auf hydratest | eigener PR |
| E2 | `approve_always` (tool_confirmation, Route, Frontend de/en), Admin-Routen + Admin-Abschnitt; T8, T17, T18, Vitest | eigener PR |
| E3 | SSH: Parser §2.3, Umschreibung, Schlüssel erzeugen/anzeigen, Host-Key übernehmen, Anleitung im Handbuch; T20–T22 | eigener PR |
| E4 | Handbuch-Artikel, `shell_exec`-Beschreibung, Systemprompt-Hinweis für Projekt-Agenten | eigener PR |

Jede Etappe: ruff, gezielte pytest-Läufe, tsc/vitest bei Frontend, CI grün, Review durch `hydrahive-reviewer` **und**
`hydrahive-security-reviewer`. Kein Deploy/Neustart auf dem Hauptserver ohne Tills OK.

## 7. Offene Fragen an Till

| # | Frage | Vorschlag in dieser Spec |
|---|---|---|
| F1 | Darf nur ein Admin *Immer erlauben* klicken, oder jeder Session-Eigentümer? | nur Admin (Allowlist ist global, Ebene System) |
| F2 | Erlaubte Host-Einhängungen und Geräte: nur Workspaces? GPU durchreichen erlaubt? | nur `settings.workspaces_dir` + Einstellung `agent_targets.mount_roots`; `gpu` ja, `unix-*`/`usb` nein |
| F3 | Gesamttext-Prüfungen (Geheimnis-Muster, Download) auch auf den Befehl **im** Container anwenden? | ja vorerst (konservativ); lockern erst nach E1-Erfahrung |
| F4 | Eigene Audit-Tabelle statt `errors_log`? | nein, `errors_log` + Felder im Eintrag |
| F5 | Nur `ssh` öffnen oder auch `scp`/`rsync host:` auf Allowlist-Ziele? | nur `ssh` in E3; `scp/rsync` später mit gleichem Parser |
| F6 | docker/podman/nerdctl exec: eigene Etappe oder dauerhaft gesperrt? | dauerhaft gesperrt bis Bedarf (Docker-Socket = root) |
| F7 | Container/VMs auf anderen Nodes und QEMU-VMs (keine IP in DB): einbeziehen? | E1 nur `node_id == local`; QEMU-VMs nur per ssh + Allowlist |
| F8 | Messenger mit Mensch am Kanal: später Popup im Messenger? | nein, deny (wie Zieldokument) |
| F9 | Soll *Einmal erlauben* für den Rest der Session gelten statt nur für den einen Befehl? | nein, nur dieser Befehl (A4) |
| F10 | Hart-Verbot-Startwerte: welche IPs/Namen (Workstation 192.168.178.197, hydrahome selbst, Produktiv)? | Till nennt Liste, wird als `source=seed` eingetragen |

## 8. Selbstprüfung gegen das Zieldokument

| Punkt | Abgedeckt in | Bemerkung |
|---|---|---|
| A1 | gesamte Spec, §8 | Freigabe durch Till steht aus |
| A2 | §2.1 Zeile 5, §4.3, T1, E1 (Probe hydratest) | |
| A3 | §2.1 Zeile 3, §3.2, T3–T5, T24 | Hart-Verbot vor Zuweisung/Allowlist |
| A4 | §4.1, T6–T9, T24, T25 | Einmal = nur dieser Befehl |
| A5 | §4.2, T2, T10 | Spezialist nach Typ, Hintergrund nach origin |
| A6 | §2.2, §3.5, T11–T14 | |
| A7 | §1.3, §2.1 Vorlauf, T15, T16, §5 Kopf | `_shell_guard` für diese Klassen unverändert |
| A8 | §3.1, §3.3, §3.4, T8, T17–T19 | |
| A9 | §2.3, §4.4, T20–T22 | E3 |
| A10 | §2.2 Gegenprobe, T23 | |
| A11 | §6 (Prüfungen je Etappe), §4.1 Schritt 8 (i18n) | gilt für E1–E4, nicht für diesen Doku-PR |
