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
