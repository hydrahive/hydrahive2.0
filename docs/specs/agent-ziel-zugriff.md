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
