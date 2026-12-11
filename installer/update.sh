#!/usr/bin/env bash
# HydraHive2 — Update auf den neuesten Stand der main-Branch.
set -euo pipefail

HH_REPO_DIR="${HH_REPO_DIR:-/opt/hydrahive2}"
HH_USER="${HH_USER:-hydrahive}"
HH_DATA_DIR="${HH_DATA_DIR:-/var/lib/hydrahive2}"
HH_CONFIG_DIR="${HH_CONFIG_DIR:-/etc/hydrahive2}"

log() { printf "\033[1;36m[hh2-update]\033[0m %s\n" "$*"; }
# Schlusszeile für das Update-Fenster (frontend/src/shared/_updateLogStatus.ts): genau einmal, auch bei Abbruch
# (trap). Vorher wartete das Fenster bis zu 10 min auf einen neuen Commit (Befund 22.10.2026).
HH_FAIL_REASON=""
err() { HH_FAIL_REASON="$*"; printf "\033[1;31m[hh2-update]\033[0m %s\n" "$*" >&2; exit 1; }
_hh_end() {
  local rc=$?
  # Sicherung abschließen/aufräumen (U3), vor der Schlusszeile; ändert den Exit-Code nie.
  if declare -F hh_safety_finish >/dev/null 2>&1; then hh_safety_finish "$rc" || true; fi
  if [ "$rc" -eq 0 ]; then
    printf 'HH-UPDATE-ENDE: ok\n'
  else
    printf 'HH-UPDATE-ENDE: fehler %s\n' "${HH_FAIL_REASON:-Abbruch (Code $rc) – siehe Log}"
  fi
}
trap _hh_end EXIT

[ "$(id -u)" -eq 0 ] || err "Bitte mit sudo / als root ausführen."
[ -d "$HH_REPO_DIR/.git" ] || err "$HH_REPO_DIR ist kein Git-Repo."

# Sicherung vor dem Update + Sperre (docs/specs/update-rollback.md §3.1, Etappe U3). Genau ein Update gleichzeitig.
# shellcheck source=lib/update-safety.sh
source "$HH_REPO_DIR/installer/lib/update-safety.sh"
# Phase C (Prüfung) und Warnungs-Sammlung; Phase D (Rückweg) wird im Fehlerfall aus der Sicherung geladen (§4 Grundsatz).
# shellcheck source=lib/update-check.sh
source "$HH_REPO_DIR/installer/lib/update-check.sh"
hh_safety_lock

# install.conf laden (Komponenten-Auswahl aus install.sh) — ENV gewinnt darüber. Die Datei ist vom Dienstnutzer
# beschreibbar, update.sh läuft als root: nur bekannte Schlüssel mit gültigem Wert (lib/install-conf.sh, Task 42a25db7).
INSTALL_CONF="$HH_CONFIG_DIR/install.conf"
# shellcheck source=lib/install-conf.sh
source "$HH_REPO_DIR/installer/lib/install-conf.sh"
hh_load_install_conf "$INSTALL_CONF" update   # ohne Tailscale-Schlüssel (nur für die Erstanmeldung)

cd "$HH_REPO_DIR"

# Re-exec-Schutz: nach git pull prüfen wir ob update.sh sich selbst geändert
# hat. Falls ja, exec mit der neuen Version damit neuer Migrations-/Self-Heal-
# Code direkt im AKTUELLEN Lauf greift (nicht erst beim nächsten — siehe #89).
SELF_PATH="$HH_REPO_DIR/installer/update.sh"
SELF_HASH_BEFORE=""
if [ -f "$SELF_PATH" ]; then
  SELF_HASH_BEFORE="$(sha256sum "$SELF_PATH" 2>/dev/null | cut -d' ' -f1 || echo)"
fi

log "SSH-Verzeichnis für $HH_USER prüfen"
HH_HOME="/home/$HH_USER"
SSH_DIR="$HH_HOME/.ssh"
mkdir -p "$SSH_DIR"
chown -R "$HH_USER:$HH_USER" "$HH_HOME"
chmod 700 "$SSH_DIR"
touch "$SSH_DIR/known_hosts"
chown "$HH_USER:$HH_USER" "$SSH_DIR/known_hosts"
chmod 600 "$SSH_DIR/known_hosts"
if ! grep -q "github.com" "$SSH_DIR/known_hosts" 2>/dev/null; then
  # Über eine Pipe: Ubuntu 26.04 bringt ein AppArmor-Profil für ssh-keyscan mit, das direktes Schreiben in
  # Dateien verbietet – „>> known_hosts“ blieb dort still leer (Befund 23.11.2026). tee schreibt stattdessen.
  ssh-keyscan -t ed25519,rsa github.com 2>/dev/null | tee -a "$SSH_DIR/known_hosts" >/dev/null || true
  chown "$HH_USER:$HH_USER" "$SSH_DIR/known_hosts"
fi
# ssh_key-Credentials aus der Web-UI für `ssh <host>` sichtbar machen.
# shellcheck source=lib/ssh-include.sh
source "$HH_REPO_DIR/installer/lib/ssh-include.sh"
ensure_ssh_credentials_include

log "git pull"
# Verwirft nichts still und bleibt auf dem eigenen Branch (docs/specs/update-git-sicher.md, Task cabd0df1).
# Früher: scheiterte pull --ff-only, wurde hart auf main zurückgesetzt.
HH_GIT="sudo -u hydrahive git -c safe.directory=$HH_REPO_DIR"
# Den Git-Schritt aus dem Stand AUF GITHUB laden, nicht aus dem lokalen: Sonst bleibt ein Server mit einer
# fehlerhaften lokalen Fassung für immer daran hängen, weil die Reparatur erst NACH diesem Schritt ankäme
# (Befund .4 am 26.10.2026, Task 928f868e). Nur lesen – fetch ändert keine Dateien. Rückfall: lokale Datei.
HH_GIT_LIB="$(mktemp)"
HH_GIT_BRANCH="$($HH_GIT symbolic-ref --quiet --short HEAD 2>/dev/null || true)"
if [ -n "$HH_GIT_BRANCH" ] \
   && $HH_GIT fetch --quiet origin "+refs/heads/$HH_GIT_BRANCH:refs/remotes/origin/$HH_GIT_BRANCH" 2>/dev/null \
   && $HH_GIT show "origin/$HH_GIT_BRANCH:installer/lib/git-update.sh" > "$HH_GIT_LIB" 2>/dev/null \
   && [ -s "$HH_GIT_LIB" ] && bash -n "$HH_GIT_LIB"; then
  # shellcheck source=lib/git-update.sh
  source "$HH_GIT_LIB"
else
  # shellcheck source=lib/git-update.sh
  source "$HH_REPO_DIR/installer/lib/git-update.sh"
fi
rm -f "$HH_GIT_LIB"
# Phase A: alten Commit merken und sichern – NACH dem fetch (venv-Entscheidung), VOR dem Pull. Zu wenig Platz oder
# eine ungültige Sicherung beenden das Update hier, bevor etwas verändert wurde. Nach einem Re-exec: keine zweite.
# E13: ein hart beendetes früheres Update melden (und nur zurückdrehen, wenn der Dienst mit dem neuen Stand nicht läuft).
[ -n "${HH_UPDATE_REEXECED:-}" ] || hh_safety_check_interrupted
hh_safety_backup
hh_git_update "$HH_REPO_DIR"
hh_safety_after_git
cd "$HH_REPO_DIR"

# Wenn update.sh selbst durch den Pull verändert wurde: einmalig re-exec mit
# der neuen Version. HH_UPDATE_REEXECED schützt vor Endlos-Loop.
if [ -z "${HH_UPDATE_REEXECED:-}" ] && [ -n "$SELF_HASH_BEFORE" ]; then
  SELF_HASH_AFTER="$(sha256sum "$SELF_PATH" 2>/dev/null | cut -d' ' -f1 || echo)"
  if [ -n "$SELF_HASH_AFTER" ] && [ "$SELF_HASH_BEFORE" != "$SELF_HASH_AFTER" ]; then
    log "update.sh wurde durch git pull aktualisiert — re-exec mit neuer Version"
    HH_UPDATE_REEXECED=1 exec bash "$SELF_PATH" "$@"
  fi
fi

# Zusatz-Module nur pflegen, wenn gewünscht (docs/specs/installer-core-first.md §2): hh_addon_wanted wertet
# „installiert?“ + install.conf aus und schreibt das Ergebnis zurück. Bestand ohne Eintrag behält das alte Verhalten.
# Erst NACH git pull laden – sonst läuft bei reinen Bibliotheks-Änderungen (ohne re-exec) noch der alte Stand.
# shellcheck source=lib/install-choices.sh
source "$HH_REPO_DIR/installer/lib/install-choices.sh"

# Bestehende Installationen können eine vom Installer als root erzeugte llm.json
# besitzen. Dann scheitern Hinzufügen, Bearbeiten und Löschen in der Web-UI.
# shellcheck source=lib/config-permissions.sh
source "$HH_REPO_DIR/installer/lib/config-permissions.sh"
repair_llm_config_permissions

# Distro-Upgrades hinterlassen Host-Zustände, die HydraHive lahmlegen: /tmp als
# RAM-Disk (führt zu "database is locked") und ein zurückgesetzter
# resolved-Stub, der einen lokalen DNS-Server von Port 53 verdrängt.
# Früh ausführen — der Rest des Updates braucht funktionierendes DNS.
# shellcheck source=installer/lib/host-selfheal.sh
source "$HH_REPO_DIR/installer/lib/host-selfheal.sh"
log "Host-Zustand nach möglichem Distro-Upgrade prüfen"
hh_fix_tmp_on_tmpfs
hh_fix_resolved_stub
hh_fix_incus_bridge_dns
hh_fix_pihole_ordering
hh_verify_dns

# Das ganze System mit aktualisieren, nicht nur HydraHive (docs/specs/system-updates.md, Task f24c39bf).
# Nach der Selbstheilung (DNS). Das Vollupgrade selbst läuft am Ende (F9, siehe unten).
# Abschalten: HH_SYSTEM_UPGRADE=no in install.conf.
# shellcheck source=lib/system-upgrade.sh
source "$HH_REPO_DIR/installer/lib/system-upgrade.sh"
hh_ensure_auto_updates
# hh_system_upgrade (apt-Vollupgrade, nicht umkehrbar) läuft erst am Ende, nach bestandener Prüfung (update-rollback.md F9):
# ein Rückweg endet so nie mit neuen Systempaketen und altem Code.

log "PDF-Text und lokale OCR prüfen"
bash "$HH_REPO_DIR/installer/lib/debian-document-tools.sh"

# sudo-rs (Ubuntu 26.04) kennt `requiretty` nicht – alte Zeile aus der Extensions-sudoers entfernen (Task ddec8288).
# shellcheck source=installer/lib/sudoers-heal.sh
source "$HH_REPO_DIR/installer/lib/sudoers-heal.sh"
hh_fix_sudoers_requiretty /etc/sudoers.d/hydrahive2-extensions "$HH_USER"

# Distro-Upgrades können den Interpreter eines bestehenden venv entfernen
# (Ubuntu 24.04: Python 3.12 -> Ubuntu 26.04: Python 3.14). Vor JEDEM Zugriff
# auf pip das venv prüfen und bei Bedarf kontrolliert neu aufbauen.
# shellcheck source=installer/lib/python-venv.sh
source "$HH_REPO_DIR/installer/lib/python-venv.sh"
# Die Voice-Bridge läuft mit demselben venv. Vor einem Neubau mit anhalten —
# sonst läuft sie mit gelöschten Paketen weiter (Spec python-314-umstieg).
# Wieder gestartet wird sie nach dem Neustart von hydrahive2 (Ende der Datei).
HH_BRIDGE_STOPPED=0
if systemctl cat hydra-voice-bridge.service >/dev/null 2>&1 \
    && systemctl is-active --quiet hydra-voice-bridge.service \
    && hh_venv_needs_rebuild "$HH_REPO_DIR/.venv" "$(hh_pick_python)"; then
  log "Voice-Bridge vor dem Neubau des Python-venv anhalten"
  systemctl stop hydra-voice-bridge.service || true
  HH_BRIDGE_STOPPED=1
fi
hh_ensure_python_venv \
  "$HH_REPO_DIR/.venv" "$HH_USER" "hydrahive2.service" "$HH_REPO_DIR"

log "Node.js prüfen"
if ! command -v node >/dev/null 2>&1 || [ "$(node -v 2>/dev/null | cut -d. -f1 | tr -d v)" -lt 20 ]; then
  log "Node.js 20 fehlt — installiere via NodeSource"
  export DEBIAN_FRONTEND=noninteractive
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
  apt-get install -y nodejs
fi

# Beim Ubuntu-Release-Upgrade kann Node.js erhalten/aktualisiert werden, während
# das separat paketierte npm entfernt wird. Corepack hat außerdem pro Benutzer
# einen eigenen Versionszustand: root kann npm 11 sehen, während $HH_USER schon
# ein mit Node 22 inkompatibles npm 12 lädt. Darum als Service-User prüfen.
NPM_VERSION="$(hh_run_as_owner "$HH_USER" npm --version 2>/dev/null || true)"
NPM_MAJOR="${NPM_VERSION%%.*}"
if [ -z "$NPM_VERSION" ] || ! [[ "$NPM_MAJOR" =~ ^[0-9]+$ ]] \
    || [ "$NPM_MAJOR" -gt 11 ]; then
  log "npm fehlt/ist inkompatibel (${NPM_VERSION:-nicht installiert}) — repariere Node-Toolchain"
  if [ -x /usr/bin/corepack ]; then
    # Gepinnt statt 'latest': reproduzierbar und mit Node 20/22 kompatibel.
    corepack prepare npm@11.6.2 --activate
    cat > /usr/local/bin/npm <<'EOF'
#!/bin/sh
exec /usr/bin/corepack npm@11.6.2 "$@"
EOF
    chmod 0755 /usr/local/bin/npm
  else
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y npm
  fi
fi
command -v npm >/dev/null 2>&1 || err "npm konnte nicht installiert werden."
NPM_VERSION="$(hh_run_as_owner "$HH_USER" npm --version 2>/dev/null || true)"
[ -n "$NPM_VERSION" ] || err "npm funktioniert für $HH_USER nicht."
log "npm $NPM_VERSION für $HH_USER bereit"

log "Backend-Dependencies aktualisieren"
hh_run_as_owner "$HH_USER" \
  "$HH_REPO_DIR/.venv/bin/python" -m pip install -e "$HH_REPO_DIR/core"

# Modul-Hub-Cache aktualisieren: Quelle der Notfall-Reparatur des Pflichtmoduls
# tasks (Review-Welle 1, Etappe D). Nie fatal; ohne Netz bleibt der Cache stehen.
HUB_CACHE="$HH_REPO_DIR/installer/lib/module-hub-cache.sh"
if [ -f "$HUB_CACHE" ]; then
  # shellcheck source=lib/module-hub-cache.sh
  source "$HUB_CACHE"
  hh_module_hub_cache "$HH_REPO_DIR" "$HH_DATA_DIR" "$HH_USER"
else
  log "Modul-Hub-Cache übersprungen ($HUB_CACHE fehlt)"
fi

# graphify für den Code-Graph vorinstallieren (sonst erst beim ersten Bauen).
# shellcheck source=lib/graphify.sh
source "$HH_REPO_DIR/installer/lib/graphify.sh"
ensure_graphify

log "llmfit für lokale Modellbewertung synchronisieren"
if ! bash "$HH_REPO_DIR/installer/modules/35-llmfit.sh"; then
  log "llmfit-Installation fehlgeschlagen — Hardware-Fit bleibt vorerst unbekannt"
fi

# --- Local Media (Opt-in) ---
# Local Media (ComfyUI, ~33 GB) wird NICHT mehr automatisch eingerichtet,
# sondern im System-Fenster per Knopf (local-media-ctl.sh) oder bei der
# Installation. Das Update pflegt es nur, wenn der Marker existiert.
# Migration: Rechner, auf denen der Container schon läuft (früher automatisch
# eingerichtet), gelten als eingeschaltet. Ein Fehler hier ist nur eine
# Warnung — das Update läuft weiter (vorher: Abbruch vor Frontend/Neustart).
LOCAL_MEDIA_MARKER="$HH_CONFIG_DIR/local-media.enabled"
if [ ! -f "$LOCAL_MEDIA_MARKER" ] && command -v docker >/dev/null 2>&1 \
   && docker container inspect hydra-comfyui >/dev/null 2>&1; then
  log "Local Media: bestehende Installation erkannt — bleibt eingeschaltet"
  date +%s > "$LOCAL_MEDIA_MARKER"
fi
if [ -f "$LOCAL_MEDIA_MARKER" ]; then
  log "Local Media Runtime synchronisieren (eingeschaltet)"
  if ! bash "$HH_REPO_DIR/installer/modules/72-local-media.sh"; then
    log "WARNUNG: Local Media Runtime konnte nicht synchronisiert werden — Update läuft weiter."
  fi
else
  log "Local Media nicht eingeschaltet — übersprungen (System-Fenster: Installieren)"
fi
# --- Local Media Ende ---

# --- Blender (Opt-in, headless) ---
# Wie Local Media: Das Update pflegt Blender nur, wenn der Marker existiert (System-Fenster → Erweiterungen).
# Die Version ist in 73-blender.sh fest eingetragen; ein neuer Eintrag im Repo wird so beim Update eingespielt.
# Ein Fehler hier ist nur eine Warnung.
BLENDER_MARKER="$HH_CONFIG_DIR/blender.enabled"
if [ -f "$BLENDER_MARKER" ]; then
  log "Blender synchronisieren (eingeschaltet)"
  if ! bash "$HH_REPO_DIR/installer/modules/73-blender.sh"; then
    log "WARNUNG: Blender konnte nicht synchronisiert werden — Update läuft weiter."
  fi
else
  log "Blender nicht eingeschaltet — übersprungen (System-Fenster: Installieren)"
fi
# --- Blender Ende ---

log "Playwright-Chromium-Version synchronisieren"
# `pip install -e core` kann Playwright aktualisieren. Jede Playwright-Version
# erwartet eine bestimmte Chromium-Revision; ein beliebiger alter chromium-*
# Cache-Ordner reicht daher nicht. `playwright install` ist idempotent und lädt
# nur dann herunter, wenn die zur installierten Python-Version passende Revision
# fehlt.
PW_CACHE_DIR="$HH_HOME/.cache/ms-playwright"
install -d -o "$HH_USER" -g "$(id -gn "$HH_USER")" "$HH_HOME/.cache" "$PW_CACHE_DIR"
hh_run_as_owner_home "$HH_USER" "$HH_HOME" \
  "$HH_REPO_DIR/.venv/bin/python" -m playwright install chromium \
  || log "Playwright-Chromium-Install fehlgeschlagen — Streaming-Scraper nicht verfügbar"

# Browser-Werkzeug der Agenten: holt dev-browser nach, wenn es fehlt (docs/specs/dev-browser-nachinstallieren.md).
# shellcheck source=lib/dev-browser.sh
source "$HH_REPO_DIR/installer/lib/dev-browser.sh"
ensure_dev_browser

# mmx-cli auf die feste Soll-Version (installiert wird es nur mit Voice/00-deps).
# shellcheck source=lib/mmx-cli.sh
source "$HH_REPO_DIR/installer/lib/mmx-cli.sh"
ensure_mmx_cli

log "Frontend neu bauen"
cd "$HH_REPO_DIR/frontend"
# Self-Heal: falls jemand manuell als root gepullt hat, gehören Source-Files
# (inkl. package-lock.json) root — npm als hydrahive kriegt dann EACCES.
chown -R "$HH_USER:$HH_USER" "$HH_REPO_DIR" 2>/dev/null || true
# npm ci: installiert genau nach package-lock.json und ändert sie nie (npm install schrieb sie um →
# nächstes Update scheiterte am Git-Schritt; docs/specs/update-git-sicher.md).
sudo -u hydrahive npm ci --no-fund --no-audit
# Bau in dist.neu, Tausch erst nach Erfolg (docs/specs/update-rollback.md, U2): ein Bau-Fehler (z. B. TS2307)
# lässt das ausgelieferte frontend/dist unberührt.
source "$HH_REPO_DIR/installer/lib/frontend-swap.sh"
hh_frontend_prepare "$HH_REPO_DIR/frontend"
if ! sudo -u hydrahive env HH_FRONTEND_OUTDIR=dist.neu npm run build; then
  hh_frontend_discard "$HH_REPO_DIR/frontend"
  err "Frontend-Bau fehlgeschlagen – das laufende Frontend (dist) ist unverändert."
fi
hh_frontend_swap "$HH_REPO_DIR/frontend" || err "Frontend-Tausch fehlgeschlagen – dist ist unverändert."
log "Frontend getauscht (dist.neu → dist, vorheriger Stand in dist.alt)"

WA_BRIDGE_DIR="$HH_REPO_DIR/core/src/hydrahive/communication/whatsapp/bridge"
wa_installed=false; [ -d "$WA_BRIDGE_DIR/node_modules" ] && wa_installed=true
if [ -f "$WA_BRIDGE_DIR/package.json" ] && hh_addon_wanted "$INSTALL_CONF" HH_INSTALL_WHATSAPP "$wa_installed"; then
  log "WhatsApp-Bridge: npm ci"
  cd "$WA_BRIDGE_DIR"
  npm ci --cache /tmp/npm-cache-hh --no-audit --no-fund
  chown -R hydrahive:hydrahive "$WA_BRIDGE_DIR/node_modules"
fi

log "Systemd-Timer-Units prüfen und migrieren"
HH_DATA_DIR="${HH_DATA_DIR:-/var/lib/hydrahive2}"

# Alte Path-Units deaktivieren falls noch vorhanden (Migration inotify → Timer)
for old in hydrahive2-update.path hydrahive2-restart.path; do
  if [ -f "/etc/systemd/system/$old" ]; then
    systemctl stop "$old" >/dev/null 2>&1 || true
    systemctl disable "$old" >/dev/null 2>&1 || true
    rm -f "/etc/systemd/system/$old"
  fi
done

if [ ! -f /etc/systemd/system/hydrahive2-update.timer ] || [ ! -f /etc/systemd/system/hydrahive2-update.service ]; then
  log "Self-Update-Units anlegen"
  cat > /etc/systemd/system/hydrahive2-update.service <<EOF
[Unit]
Description=HydraHive2 Self-Update Runner
ConditionPathExists=$HH_DATA_DIR/.update_request

[Service]
Type=oneshot
ExecStartPre=/bin/rm -f $HH_DATA_DIR/.update_request
ExecStart=$HH_REPO_DIR/installer/update.sh
StandardOutput=append:/var/log/hydrahive2-update.log
StandardError=append:/var/log/hydrahive2-update.log
EOF
  cat > /etc/systemd/system/hydrahive2-update.timer <<EOF
[Unit]
Description=HydraHive2 Update-Trigger Poller

[Timer]
OnBootSec=30s
OnUnitActiveSec=5s
AccuracySec=1s
Unit=hydrahive2-update.service

[Install]
WantedBy=timers.target
EOF
  touch /var/log/hydrahive2-update.log
  chmod 644 /var/log/hydrahive2-update.log
  systemctl daemon-reload
  systemctl enable hydrahive2-update.timer >/dev/null 2>&1
  systemctl restart hydrahive2-update.timer
fi

if [ ! -f /etc/systemd/system/hydrahive2-restart.timer ] || [ ! -f /etc/systemd/system/hydrahive2-restart.service ]; then
  log "Restart-Trigger-Units anlegen"
  cat > /etc/systemd/system/hydrahive2-restart.service <<EOF
[Unit]
Description=HydraHive2 Restart Runner
ConditionPathExists=$HH_DATA_DIR/.restart_request

[Service]
Type=oneshot
ExecStartPre=/bin/rm -f $HH_DATA_DIR/.restart_request
ExecStart=/bin/systemctl restart hydrahive2.service
EOF
  cat > /etc/systemd/system/hydrahive2-restart.timer <<EOF
[Unit]
Description=HydraHive2 Restart-Trigger Poller

[Timer]
OnBootSec=10s
OnUnitActiveSec=5s
AccuracySec=1s
Unit=hydrahive2-restart.service

[Install]
WantedBy=timers.target
EOF
  systemctl daemon-reload
  systemctl enable hydrahive2-restart.timer >/dev/null 2>&1
  systemctl restart hydrahive2-restart.timer
fi

if [ ! -f /etc/systemd/system/hydrahive2-samba.timer ] || [ ! -f /etc/systemd/system/hydrahive2-samba.service ]; then
  log "Samba-Setup-Units anlegen"
  cat > /etc/systemd/system/hydrahive2-samba.service <<EOF
[Unit]
Description=HydraHive2 Samba-Setup Runner
ConditionPathExists=$HH_DATA_DIR/.samba_setup_request

[Service]
Type=oneshot
ExecStartPre=/bin/rm -f $HH_DATA_DIR/.samba_setup_request
Environment=HH_USER=$HH_USER
Environment=HH_DATA_DIR=$HH_DATA_DIR
Environment=HH_CONFIG_DIR=$HH_CONFIG_DIR
ExecStart=$HH_REPO_DIR/installer/modules/47-samba.sh
StandardOutput=append:/var/log/hydrahive2-samba.log
StandardError=append:/var/log/hydrahive2-samba.log
EOF
  cat > /etc/systemd/system/hydrahive2-samba.timer <<EOF
[Unit]
Description=HydraHive2 Samba-Setup Trigger Poller

[Timer]
OnBootSec=60s
OnUnitActiveSec=5s
AccuracySec=1s
Unit=hydrahive2-samba.service

[Install]
WantedBy=timers.target
EOF
  touch /var/log/hydrahive2-samba.log
  chmod 644 /var/log/hydrahive2-samba.log
  systemctl daemon-reload
  systemctl enable hydrahive2-samba.timer >/dev/null 2>&1
  systemctl restart hydrahive2-samba.timer
fi

if [ ! -f /etc/systemd/system/hydrahive2-migration.timer ] || [ ! -f /etc/systemd/system/hydrahive2-migration.service ]; then
  log "Migrations-Units anlegen (Server-zu-Server Voll-Klon)"
  cat > /etc/systemd/system/hydrahive2-migration.service <<EOF
[Unit]
Description=HydraHive2 Server-Migration Runner (rsync Voll-Klon)
ConditionPathExists=$HH_DATA_DIR/.migration_request

[Service]
Type=oneshot
# 1,2 TB rsync kann Stunden dauern — kein Start-Timeout.
TimeoutStartSec=0
ExecStartPre=/bin/rm -f $HH_DATA_DIR/.migration_request
Environment=HH_USER=$HH_USER
Environment=HH_DATA_DIR=$HH_DATA_DIR
Environment=HH_CONFIG_DIR=$HH_CONFIG_DIR
Environment=HH_REPO_DIR=$HH_REPO_DIR
ExecStart=$HH_REPO_DIR/installer/migrate.sh
StandardOutput=append:/var/log/hydrahive2-migration.log
StandardError=append:/var/log/hydrahive2-migration.log
EOF
  cat > /etc/systemd/system/hydrahive2-migration.timer <<EOF
[Unit]
Description=HydraHive2 Migration-Trigger Poller

[Timer]
OnBootSec=60s
OnUnitActiveSec=5s
AccuracySec=1s
Unit=hydrahive2-migration.service

[Install]
WantedBy=timers.target
EOF
  touch /var/log/hydrahive2-migration.log
  chmod 644 /var/log/hydrahive2-migration.log
  systemctl daemon-reload
  systemctl enable hydrahive2-migration.timer >/dev/null 2>&1
  systemctl restart hydrahive2-migration.timer
fi

# Self-Heal: /etc/samba muss für den Dienst-User durchgängig sein (Befund WSL 23.11.2026: /etc/samba 700 →
# Dienst sah hh-projects.d nicht → Freigabe meldete „samba_not_installed“).
if [ -d /etc/samba/hh-projects.d ]; then
  # shellcheck source=lib/samba-dirs.sh
  source "$HH_REPO_DIR/installer/lib/samba-dirs.sh"
  hh_samba_includes_dir /etc/samba/hh-projects.d "$HH_USER" || hh_warn "Samba-Ordnerrechte nicht reparierbar"
fi

# Self-Heal: alter smb.conf-Patch (Verzeichnis-Include statt _index.conf-Datei)
if [ -f /etc/samba/smb.conf ] && \
   grep -qE "^(config file|include) = /etc/samba/hh-projects\.d(\$|/%u\.conf)" /etc/samba/smb.conf 2>/dev/null; then
  log "smb.conf hat falschen hh-projects.d-Patch — 47-samba.sh re-runnen"
  HH_USER="$HH_USER" HH_DATA_DIR="$HH_DATA_DIR" HH_CONFIG_DIR="$HH_CONFIG_DIR" \
    bash "$HH_REPO_DIR/installer/modules/47-samba.sh" || hh_warn "Samba-Update fehlgeschlagen"
fi

if [ ! -f /etc/systemd/system/hydrahive2-bridge.timer ] || [ ! -f /etc/systemd/system/hydrahive2-bridge.service ]; then
  log "Bridge-Setup-Units anlegen"
  cat > /etc/systemd/system/hydrahive2-bridge.service <<EOF
[Unit]
Description=HydraHive2 Bridge-Setup Runner
ConditionPathExists=$HH_DATA_DIR/.bridge_setup_request

[Service]
Type=oneshot
ExecStartPre=/bin/rm -f $HH_DATA_DIR/.bridge_setup_request
ExecStart=$HH_REPO_DIR/installer/setup-bridge.sh
StandardOutput=append:/var/log/hydrahive2-bridge.log
StandardError=append:/var/log/hydrahive2-bridge.log
EOF
  cat > /etc/systemd/system/hydrahive2-bridge.timer <<EOF
[Unit]
Description=HydraHive2 Bridge-Setup Trigger Poller

[Timer]
OnBootSec=60s
OnUnitActiveSec=5s
AccuracySec=1s
Unit=hydrahive2-bridge.service

[Install]
WantedBy=timers.target
EOF
  touch /var/log/hydrahive2-bridge.log
  chmod 644 /var/log/hydrahive2-bridge.log
  systemctl daemon-reload
  systemctl enable hydrahive2-bridge.timer >/dev/null 2>&1
  systemctl restart hydrahive2-bridge.timer
fi

if [ ! -f /etc/systemd/system/hydrahive2-voice.timer ] || [ ! -f /etc/systemd/system/hydrahive2-voice.service ]; then
  log "Voice-Install-Units anlegen"
  cat > /etc/systemd/system/hydrahive2-voice.service <<EOF
[Unit]
Description=HydraHive2 Voice-Install Runner
ConditionPathExists=$HH_DATA_DIR/.voice_install_request

[Service]
Type=oneshot
ExecStartPre=/bin/rm -f $HH_DATA_DIR/.voice_install_request
ExecStart=$HH_REPO_DIR/installer/modules/55-voice.sh
StandardOutput=append:/var/log/hydrahive2-voice.log
StandardError=append:/var/log/hydrahive2-voice.log
EOF
  cat > /etc/systemd/system/hydrahive2-voice.timer <<EOF
[Unit]
Description=HydraHive2 Voice-Install Trigger Poller

[Timer]
OnBootSec=60s
OnUnitActiveSec=5s
AccuracySec=1s
Unit=hydrahive2-voice.service

[Install]
WantedBy=timers.target
EOF
  touch /var/log/hydrahive2-voice.log
  chmod 644 /var/log/hydrahive2-voice.log
  systemctl daemon-reload
  systemctl enable hydrahive2-voice.timer >/dev/null 2>&1
  systemctl restart hydrahive2-voice.timer
fi

if [ ! -f /etc/systemd/system/hydrahive2-local-media.timer ] || [ ! -f /etc/systemd/system/hydrahive2-local-media.service ]; then
  log "Local-Media-Install-Units anlegen"
  # Kein ExecStartPre-rm: local-media-ctl.sh löscht die Anfrage erst am Ende.
  cat > /etc/systemd/system/hydrahive2-local-media.service <<EOF
[Unit]
Description=HydraHive2 Local-Media (ComfyUI) Install/Entfernen Runner
ConditionPathExists=$HH_DATA_DIR/.local_media_request

[Service]
Type=oneshot
TimeoutStartSec=0
Environment=HH_DATA_DIR=$HH_DATA_DIR
Environment=HH_CONFIG_DIR=$HH_CONFIG_DIR
Environment=HH_REPO_DIR=$HH_REPO_DIR
Environment=HH_USER=$HH_USER
ExecStart=$HH_REPO_DIR/installer/local-media-ctl.sh
StandardOutput=append:/var/log/hydrahive2-local-media.log
StandardError=append:/var/log/hydrahive2-local-media.log
EOF
  cat > /etc/systemd/system/hydrahive2-local-media.timer <<EOF
[Unit]
Description=HydraHive2 Local-Media Trigger Poller

[Timer]
OnBootSec=60s
OnUnitActiveSec=5s
AccuracySec=1s
Unit=hydrahive2-local-media.service

[Install]
WantedBy=timers.target
EOF
  touch /var/log/hydrahive2-local-media.log
  chmod 644 /var/log/hydrahive2-local-media.log
  systemctl daemon-reload
  systemctl enable hydrahive2-local-media.timer >/dev/null 2>&1
  systemctl restart hydrahive2-local-media.timer
fi

# --- Zusatz-Module-Runner (hydrahive2-addon) — docs/specs/installer-core-first.md §3
if [ ! -f /etc/systemd/system/hydrahive2-addon.timer ] || [ ! -f /etc/systemd/system/hydrahive2-addon.service ]; then
  log "Zusatz-Module-Units anlegen"
  # Kein ExecStartPre-rm: addon-ctl.sh löscht die Anfrage erst am Ende.
  cat > /etc/systemd/system/hydrahive2-addon.service <<EOF
[Unit]
Description=HydraHive2 Zusatz-Module Install Runner
ConditionPathExists=$HH_DATA_DIR/.addon_request

[Service]
Type=oneshot
# Voice/VMs laden viel nach — kein Start-Timeout.
TimeoutStartSec=0
Environment=HH_DATA_DIR=$HH_DATA_DIR
Environment=HH_CONFIG_DIR=$HH_CONFIG_DIR
Environment=HH_REPO_DIR=$HH_REPO_DIR
Environment=HH_USER=$HH_USER
ExecStart=$HH_REPO_DIR/installer/addon-ctl.sh
StandardOutput=append:/var/log/hydrahive2-addon.log
StandardError=append:/var/log/hydrahive2-addon.log
EOF
  cat > /etc/systemd/system/hydrahive2-addon.timer <<EOF
[Unit]
Description=HydraHive2 Zusatz-Module Trigger Poller

[Timer]
OnBootSec=60s
OnUnitActiveSec=5s
AccuracySec=1s
Unit=hydrahive2-addon.service

[Install]
WantedBy=timers.target
EOF
  touch /var/log/hydrahive2-addon.log
  chmod 644 /var/log/hydrahive2-addon.log
  systemctl daemon-reload
  systemctl enable hydrahive2-addon.timer >/dev/null 2>&1
  systemctl restart hydrahive2-addon.timer
fi
# --- Ende Zusatz-Module-Runner

if ! command -v sshpass >/dev/null 2>&1; then
  log "sshpass fehlt — installiere"
  DEBIAN_FRONTEND=noninteractive apt-get install -y sshpass
fi

if ! command -v gh >/dev/null 2>&1; then
  log "gh-CLI fehlt — installiere"
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
    | gpg --dearmor -o /etc/apt/keyrings/githubcli-archive-keyring.gpg
  chmod 644 /etc/apt/keyrings/githubcli-archive-keyring.gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
    > /etc/apt/sources.list.d/github-cli.list
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y gh
fi

# „VMs installiert“ = VM-Manager eingerichtet (websockify-Unit aus 65-vms.sh) – qemu allein kommt auch mit incus.
vms_installed=false; [ -f /etc/systemd/system/hydrahive2-websockify.service ] && command -v qemu-system-x86_64 >/dev/null 2>&1 && vms_installed=true
if hh_addon_wanted "$INSTALL_CONF" HH_INSTALL_VMS "$vms_installed" \
   && { ! command -v qemu-system-x86_64 >/dev/null 2>&1 \
        || ! systemctl is-active --quiet hydrahive2-websockify.service; }; then
  log "VM-Manager-Setup fehlt oder unvollständig — starte 65-vms.sh"
  HH_USER="$HH_USER" HH_DATA_DIR="$HH_DATA_DIR" \
    INSTALLER_DIR="$HH_REPO_DIR/installer" \
    bash "$HH_REPO_DIR/installer/modules/65-vms.sh" || hh_warn "VM-Setup fehlgeschlagen"
fi

# qemu-bridge-helper setuid IMMER sicherstellen — auch wenn 65-vms.sh oben
# übersprungen wurde. Ein qemu-Upgrade beim Update liefert ein frisches Binary
# OHNE setuid-Bit; ohne das schlägt bridged networking fehl mit
# "failed to open /dev/net/tun: Operation not permitted" und VMs starten nicht.
BRIDGE_HELPER=$(find /usr/lib /usr/libexec -name "qemu-bridge-helper" 2>/dev/null | head -1)
if [ -n "$BRIDGE_HELPER" ] && [ ! -u "$BRIDGE_HELPER" ]; then
  log "qemu-bridge-helper hat kein setuid (nach qemu-Upgrade?) — setze u+s"
  chmod u+s "$BRIDGE_HELPER"
fi
if [ -n "$BRIDGE_HELPER" ] && ! grep -q "^allow br0" /etc/qemu/bridge.conf 2>/dev/null; then
  log "br0 in /etc/qemu/bridge.conf erlauben"
  mkdir -p /etc/qemu
  echo "allow br0" >> /etc/qemu/bridge.conf
  chmod 644 /etc/qemu/bridge.conf
fi

# incus-Setup muss VOR dem Voice-Check laufen — 55-voice.sh nutzt incus
# als STT-Container-Runtime (kein Docker mehr).
# Eingerichtet = incus hat irgendeinen Speicher; der Name zählt nicht (docs/specs/incus-init-update.md).
source "$HH_REPO_DIR/installer/lib/incus-init.sh"
if hh_addon_wanted "$INSTALL_CONF" HH_INSTALL_CONTAINERS "$(hh_has incus)" \
   && { ! command -v incus >/dev/null 2>&1 \
        || ! incus_is_initialized \
        || [ ! -d "/home/$HH_USER/.config/incus" ]; }; then
  log "Container-Manager-Setup fehlt — starte 70-containers.sh"
  HH_USER="$HH_USER" \
    bash "$HH_REPO_DIR/installer/modules/70-containers.sh" || hh_warn "Container-Setup fehlgeschlagen"
fi

# NAT-Netz + Portfreigabe-Helfer nachziehen (docs/specs/container-nat-ports.md).
if command -v incus >/dev/null 2>&1; then
  # shellcheck source=lib/container-nat.sh
  source "$HH_REPO_DIR/installer/lib/container-nat.sh"
  ensure_container_nat || hh_warn "NAT-Netz-Setup fehlgeschlagen"
  install_portforward_helper || hh_warn "hh-portforward-Setup fehlgeschlagen"
fi

# Bestandsmigration: vorhandene verwaltete Voice-Container müssen nach einem
# Reboot des äußeren Hosts automatisch wiederkommen. Nicht an voice_ok koppeln —
# ein bereits laufender Stack kann trotzdem noch ohne boot.autostart existieren.
for voice_container in hydrahive2-stt hydrahive2-tts; do
  if incus list --format=csv -c n 2>/dev/null | grep -qx "$voice_container"; then
    incus config set "$voice_container" boot.autostart true
    if ! incus list --format=csv -c n,s 2>/dev/null \
        | grep -qx "$voice_container,RUNNING"; then
      log "Voice-Container '$voice_container' nach Host-Reboot starten"
      incus start "$voice_container"
    fi
  fi
done

# Voice-Setup nach incus — STT läuft jetzt in einem incus-LXC (kein Docker).
# Vier Bedingungen — alle müssen erfüllt sein:
# 1. incus-Container 'hydrahive2-stt' läuft
# 2. proxy-device 'stt-port' am Container existiert (Port-Forward zum Host)
# 3. mmx-CLI (TTS) installiert
# 4. Whisper antwortet auf Port 10300 (End-to-End). Nur „Port hört“ reicht nicht: der incus-Proxy lauscht auch,
#    wenn im Container kein Whisper läuft (Fund hydratest 11.10.2026).
voice_ok=1
if ! incus list --format=csv -c n,s 2>/dev/null | grep -qx "hydrahive2-stt,RUNNING"; then
  voice_ok=0
elif ! incus config device show hydrahive2-stt 2>/dev/null | grep -q "^stt-port:"; then
  voice_ok=0
elif ! command -v mmx >/dev/null 2>&1; then
  voice_ok=0
elif ! command -v ffmpeg >/dev/null 2>&1; then
  voice_ok=0
elif [[ "$(printf '{"type": "describe"}\n' | timeout 4 nc -w3 127.0.0.1 10300 2>/dev/null | head -c 32 || true)" != '{"type": "info"'* ]]; then
  voice_ok=0
fi
voice_installed=false
incus list --format=csv -c n 2>/dev/null | grep -qx "hydrahive2-stt" && voice_installed=true
if [ "$voice_ok" = "0" ] && hh_addon_wanted "$INSTALL_CONF" HH_INSTALL_VOICE "$voice_installed"; then
  log "Voice-Setup unvollständig — starte 55-voice.sh"
  # ffmpeg am Host: Voice-Stack braucht das für mp4→pcm und ogg-Konvertierung.
  # Falls 00-deps.sh das nicht installiert hat (alte Installs vor Migration):
  if ! command -v ffmpeg >/dev/null 2>&1; then
    log "ffmpeg fehlt am Host — installieren"
    DEBIAN_FRONTEND=noninteractive apt-get install -y ffmpeg || true
  fi
  bash "$HH_REPO_DIR/installer/modules/55-voice.sh" || hh_warn "Voice-Setup fehlgeschlagen"
fi

# Bestandsmigration: STT-Inferenz auf int8 + beam-size 1 umstellen.
# 55-voice.sh schreibt die Unit nur beim ERSTEN Anlegen des Containers —
# bestehende Installationen liefen sonst dauerhaft in float32 weiter
# (RTF ~0,95: Warten ≈ Sprechdauer). Idempotent, erhält Modell + Sprache.
bash "$HH_REPO_DIR/installer/migrations/voice-stt-perf.sh" \
  || hh_warn "Voice-STT-Migration fehlgeschlagen"

# Bestandsmigration: venvs, deren python3 dem System-Link folgt, festnageln.
# Nach dem Wechsel des System-python3 auf 3.14 lief SearXNG mit dem falschen
# Interpreter und war vier Wochen ausgefallen. Idempotent.
bash "$HH_REPO_DIR/installer/migrations/pin-venv-python.sh" \
  || hh_warn "pin-venv-python fehlgeschlagen"

# SearXNG-venv dem System-Python nachführen (Spec python-314-umstieg): auf
# Ubuntu 26.04 von 3.12 auf 3.14. Ohne Neubau fiele die Websuche aus, sobald
# 3.12 entfernt wird. Passt das venv, passiert nichts.
if [ -f /etc/systemd/system/searxng.service ] && [ -d /opt/searxng/venv ]; then
  # shellcheck source=lib/searxng-venv.sh
  source "$HH_REPO_DIR/installer/lib/searxng-venv.sh"
  HH_VENV_REBUILT=0
  hh_searxng_sync_venv /opt/searxng searxng searxng.service \
    || hh_warn "SearXNG-venv nicht erneuert – Websuche prüfen"
  # Der Neubau hat den Dienst gestoppt — auch bei Fehler wieder starten,
  # damit der Ausfall in Dashboard/Log sichtbar wird statt still zu stehen.
  if [ "$HH_VENV_REBUILT" = "1" ]; then
    systemctl reset-failed searxng.service 2>/dev/null || true
    systemctl restart searxng.service || hh_warn "SearXNG-Neustart fehlgeschlagen"
  fi
fi

# Bestandsmigration: SearXNG-Einstellungen auf eigene Datei + Bing/Yandex an.
# Am 02.10.2026 waren alle aktiven Suchanbieter gesperrt (CAPTCHA, zu viele
# Anfragen) — 0 Treffer. Sicherung + Rücksprung bei 0 Treffern. Idempotent.
bash "$HH_REPO_DIR/installer/migrations/searxng-engines.sh" \
  || hh_warn "searxng-engines fehlgeschlagen"

# mmx-Cache-Verzeichnis muss als hydrahive existieren BEVOR die Service-Unit
# es als ReadWritePaths einträgt — sonst wirft systemd "missing path".
HH_HOME_DIR="/home/$HH_USER"
if id "$HH_USER" >/dev/null 2>&1 && [ ! -d "$HH_HOME_DIR/.mmx" ]; then
  install -d -o "$HH_USER" -g "$HH_USER" -m 0700 "$HH_HOME_DIR/.mmx"
fi
# Incus braucht diesen Cache beim Anlegen neuer Container. ProtectHome=read-only
# macht /home sonst für den Backend-Prozess schreibgeschützt.
if id "$HH_USER" >/dev/null 2>&1 && [ ! -d "$HH_HOME_DIR/.cache/incus" ]; then
  install -d -o "$HH_USER" -g "$HH_USER" -m 0700 "$HH_HOME_DIR/.cache/incus"
fi

# Service-File auf HOME-Env + ReadWritePaths-Erweiterung migrieren
SERVICE_FILE=/etc/systemd/system/hydrahive2.service
if [ -f "$SERVICE_FILE" ]; then
  NEEDS_REWRITE=0
  grep -q "^Environment=HOME=" "$SERVICE_FILE" || NEEDS_REWRITE=1
  grep -q "ReadWritePaths=.*\.config" "$SERVICE_FILE" || NEEDS_REWRITE=1
  grep -q "ReadWritePaths=.*\.mmx" "$SERVICE_FILE" || NEEDS_REWRITE=1
  grep -q "ReadWritePaths=.*\.cache/incus" "$SERVICE_FILE" || NEEDS_REWRITE=1
  grep -q "ReadWritePaths=.*hh-projects\.d" "$SERVICE_FILE" || NEEDS_REWRITE=1
  # Migration: alte sudo-Workarounds (ExecStartPre /run/sudo, RW=/run/sudo)
  # raus — wir nutzen jetzt tailscale --operator statt sudo
  grep -q "ReadWritePaths=.*/run/sudo" "$SERVICE_FILE" && NEEDS_REWRITE=1
  grep -q "ExecStartPre.*mkdir.*run/sudo" "$SERVICE_FILE" && NEEDS_REWRITE=1
  # NoNewPrivileges bewusst entfernt (Extensions brauchen sudo -n)
  grep -q "^NoNewPrivileges=true" "$SERVICE_FILE" && NEEDS_REWRITE=1
  # Docker + sysctl in sudoers nachtragen wenn noch nicht vorhanden
  if ! grep -q "docker" /etc/sudoers.d/hydrahive2-extensions 2>/dev/null || \
     ! grep -q "sysctl" /etc/sudoers.d/hydrahive2-extensions 2>/dev/null; then
    NEEDS_REWRITE=1
  fi
  # Schnell-Patch: sysctl direkt nachtragen ohne vollen Rewrite abzuwarten
  if [ -f /etc/sudoers.d/hydrahive2-extensions ] && \
     ! grep -q "sysctl" /etc/sudoers.d/hydrahive2-extensions 2>/dev/null; then
    SYSCTL_BIN="$(command -v sysctl 2>/dev/null || echo /sbin/sysctl)"
    echo "$HH_USER ALL=(ALL) NOPASSWD: $SYSCTL_BIN" >> /etc/sudoers.d/hydrahive2-extensions
    chmod 440 /etc/sudoers.d/hydrahive2-extensions
    log "sysctl zu sudoers nachgetragen"
  fi
  # KillMode=process verhindert dass qemu-VMs + incus-Container beim service-restart
  # mitgekillt werden (Default control-group kappt alle Children der cgroup)
  grep -q "^KillMode=process" "$SERVICE_FILE" || NEEDS_REWRITE=1
  # UMask=0002: Backend-Files mit g+w damit Samba-User (in hydrahive-Gruppe)
  # sie via Group-Membership ändern kann (Workspace-Schreibzugriff über Samba).
  grep -q "^UMask=0002" "$SERVICE_FILE" || NEEDS_REWRITE=1
  grep -q "^EnvironmentFile=" "$SERVICE_FILE" || NEEDS_REWRITE=1
  grep -Fq "EnvironmentFile=$HH_CONFIG_DIR/compute-proxy.env" "$SERVICE_FILE" || NEEDS_REWRITE=1
  grep -q -- "--ws-max-size 65536" "$SERVICE_FILE" || NEEDS_REWRITE=1
  # Zeitlimit beim Herunterfahren: sonst hängt jeder Neustart 90 s an offenen
  # SSE-Verbindungen und endet mit SIGKILL (Bridge verwaist, Task 06d38ae9).
  grep -q -- "--timeout-graceful-shutdown" "$SERVICE_FILE" || NEEDS_REWRITE=1
  # Secrets raus aus der für alle lesbaren Unit (HH_SECRET_KEY, PG-Mirror-DSN).
  # 50-systemd.sh übernimmt den BESTEHENDEN Schlüssel aus secret_key.
  grep -q "^Environment=HH_SECRET_KEY=" "$SERVICE_FILE" && NEEDS_REWRITE=1
  grep -Fq "EnvironmentFile=$HH_CONFIG_DIR/service-secrets.env" "$SERVICE_FILE" || NEEDS_REWRITE=1
  [ -f /etc/systemd/system/hydrahive2.service.d/pg-mirror.conf ] && NEEDS_REWRITE=1
  [ -f "$HH_CONFIG_DIR/service-secrets.env" ] || NEEDS_REWRITE=1
  # Rotation: secret_key löschen + Update -> 50-systemd.sh erzeugt einen neuen.
  [ -s "$HH_CONFIG_DIR/secret_key" ] || NEEDS_REWRITE=1
  if [ "$NEEDS_REWRITE" = "1" ]; then
    log "Service-File braucht Update — neu schreiben"
    # Alten DSN-Drop-in entfernen, bevor 50-systemd.sh neu startet; den DSN
    # übernimmt service-secrets.env (aus pg_mirror.dsn).
    rm -f /etc/systemd/system/hydrahive2.service.d/pg-mirror.conf
    HH_USER="$HH_USER" HH_DATA_DIR="$HH_DATA_DIR" HH_CONFIG_DIR="$HH_CONFIG_DIR" \
      HH_HOST="${HH_HOST:-127.0.0.1}" HH_PORT="${HH_PORT:-8001}" \
      HH_REPO_DIR="$HH_REPO_DIR" INSTALLER_DIR="$HH_REPO_DIR/installer" \
      bash "$HH_REPO_DIR/installer/modules/50-systemd.sh" || hh_warn "systemd-Unit konnte nicht neu geschrieben werden"
  fi
fi

log "nginx-Config prüfen"
NGINX_CONF=/etc/nginx/sites-available/hydrahive2
if ! command -v nginx >/dev/null 2>&1 || [ ! -f "$NGINX_CONF" ]; then
  log "nginx fehlt oder nicht konfiguriert — starte 60-nginx.sh"
  HH_USER="$HH_USER" HH_DATA_DIR="$HH_DATA_DIR" HH_CONFIG_DIR="$HH_CONFIG_DIR" \
    HH_HOST="${HH_HOST:-127.0.0.1}" HH_PORT="${HH_PORT:-8001}" \
    HH_REPO_DIR="$HH_REPO_DIR" \
    bash "$HH_REPO_DIR/installer/modules/60-nginx.sh" || hh_warn "nginx-Setup fehlgeschlagen"
else
  NEEDS_REWRITE=0
  grep -q "ssl_certificate"         "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "/vnc-ws/"                "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "client_max_body_size 8G" "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "connection_upgrade"      "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "agentlink/api/"          "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "health-data"             "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "client_max_body_size 64M" "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "Strict-Transport-Security" "$NGINX_CONF" && NEEDS_REWRITE=1
  grep -q "assets.coingecko.com"         "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "resources.cryptocompare.com" "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "hh_cache_control"            "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "chat-upload-limit"           "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "/api/compute/agent/connect"   "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "ssl_verify_client optional"   "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "hydrahive-compute-secret.conf" "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "hh_agentlink_auth"             "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "hh_peering_tailnet"            "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "hh_module_sandbox"             "$NGINX_CONF" || NEEDS_REWRITE=1
  grep -q "hh_project_preview_auth"       "$NGINX_CONF" || NEEDS_REWRITE=1
  # Testseite: Port + Zugang (privat/öffentlich) kommen aus der Admin-Einstellung (ziele/testbetrieb-projektagenten.md
  # E2) — ändert sich der Wert, muss die Config neu geschrieben werden (dieselbe Prüfung wie 60-nginx.sh erzeugt).
  read -r HH_PREVIEW_PORT HH_PREVIEW_ACCESS_MODE < <(env HH_CONFIG_DIR="$HH_CONFIG_DIR" "$HH_REPO_DIR/.venv/bin/python" -c \
    "from hydrahive.projects.preview_access import preview_access, preview_proxy_port; print(preview_proxy_port(), preview_access())" \
    2>/dev/null || echo "8445 private")
  grep -q "Testseite eines Projekts (Port $HH_PREVIEW_PORT, Zugang $HH_PREVIEW_ACCESS_MODE)" "$NGINX_CONF" || NEEDS_REWRITE=1
  if [ "$NEEDS_REWRITE" = "1" ]; then
    log "nginx: Config braucht Update (HTTPS / VNC-Proxy / ISO-Upload-Limit) — neu schreiben"
    HH_HOST="${HH_HOST:-127.0.0.1}"
    HH_PORT="${HH_PORT:-8001}"
    HH_USER="$HH_USER" HH_DATA_DIR="$HH_DATA_DIR" HH_CONFIG_DIR="$HH_CONFIG_DIR" \
      HH_REPO_DIR="$HH_REPO_DIR" HH_HOST="$HH_HOST" HH_PORT="$HH_PORT" \
      bash "$HH_REPO_DIR/installer/modules/60-nginx.sh" || hh_warn "nginx-Konfiguration konnte nicht neu geschrieben werden"
  fi
fi

if [ -x "$HH_REPO_DIR/installer/modules/75-agentlink.sh" ]; then
  log "HydraLink (AgentLink) Update über 75-agentlink.sh — Pflichtkomponente"
  # Wrapper rufen statt /opt/hydralink/installer/install.sh direkt — sonst
  # wird HL_BACKEND_PORT=9000 nicht gesetzt und hydralink fällt auf 8000 zurück.
  #
  # Fehlschlag beendet das Update nicht (der Rest ist bereits aktualisiert),
  # wird aber deutlich gemeldet. Vorher lief hier nur ein beiläufiges
  # "failed — weiter", wodurch ein kaputtes AgentLink unbemerkt blieb und
  # ask_agent still verschwand.
  if ! bash "$HH_REPO_DIR/installer/modules/75-agentlink.sh"; then
    hh_warn "HydraLink-Update fehlgeschlagen (ask_agent evtl. nicht verfügbar)"
    printf "\033[1;31m[hh2-update]\033[0m %s\n" \
      "HydraLink-Update FEHLGESCHLAGEN — Agenten können sich nicht gegenseitig
     beauftragen (ask_agent fehlt). Nachholen mit:
     sudo bash $HH_REPO_DIR/installer/modules/75-agentlink.sh" >&2
  fi
fi

# Go-Extension installiert? Dann cgo-Pakete nachziehen (Liste lebt in der
# Extension selbst, --deps-only lässt die Go-Version unangetastet).
if [ -x /usr/local/go/bin/go ] && [ -f "$HH_REPO_DIR/extensions/install/golang.sh" ]; then
  log "Go-Extension: cgo-Pakete prüfen"
  bash "$HH_REPO_DIR/extensions/install/golang.sh" --deps-only \
    || hh_warn "cgo-Pakete für Go nicht installiert"
fi

if hh_addon_wanted "$INSTALL_CONF" HH_INSTALL_TAILSCALE "$(hh_has tailscale)" \
   && [ -x "$HH_REPO_DIR/installer/modules/80-tailscale.sh" ]; then
  log "Tailscale-Setup (installieren falls nicht da, Operator setzen)"
  bash "$HH_REPO_DIR/installer/modules/80-tailscale.sh" || hh_warn "Tailscale-Update fehlgeschlagen"
fi

if [ "${HH_INSTALL_POSTGRES:-yes}" != "no" ]; then
  if ! command -v psql >/dev/null 2>&1 \
     || [ ! -f "${HH_CONFIG_DIR}/pg_mirror.dsn" ] \
     || ! grep -q "^HH_PG_MIRROR_DSN=" "${HH_CONFIG_DIR}/service-secrets.env" 2>/dev/null; then
    log "PostgreSQL-Mirror fehlt oder unvollständig — starte 48-postgres.sh"
    HH_USER="$HH_USER" HH_DATA_DIR="$HH_DATA_DIR" HH_CONFIG_DIR="$HH_CONFIG_DIR" \
      INSTALLER_DIR="$HH_REPO_DIR/installer" \
      bash "$HH_REPO_DIR/installer/modules/48-postgres.sh" || hh_warn "PostgreSQL-Setup fehlgeschlagen"
  fi
fi

log "Extensions-Credentials-Verzeichnis prüfen"
CRED_DIR="$HH_CONFIG_DIR/extensions"
mkdir -p "$CRED_DIR"
chown root:"$HH_USER" "$CRED_DIR"
chmod 775 "$CRED_DIR"

# Env-Datei mit HH_SECRET_KEY/PG-DSN vor dem Neustart immer frisch bauen,
# damit Änderungen an secret_key oder pg_mirror.dsn ankommen, auch ohne
# Unit-Rewrite. Scheitert das (secret_key fehlt), bleibt die alte Datei.
# shellcheck source=lib/service-secrets.sh
source "$HH_REPO_DIR/installer/lib/service-secrets.sh"
write_service_secrets || hh_warn "service-secrets.env nicht erneuert – alte Datei bleibt"

log "Service neu starten"
hh_safety_mark_restart
systemctl restart hydrahive2.service

sleep 2
# Voice-Bridge nutzt das Kern-venv und den Kern-Code: mit neu starten, damit
# sie nicht mit dem alten Stand im Speicher weiterläuft. try-restart startet
# nur eine laufende Bridge neu; die vor dem venv-Neubau angehaltene gezielt.
if systemctl cat hydra-voice-bridge.service >/dev/null 2>&1; then
  if [ "$HH_BRIDGE_STOPPED" = "1" ]; then
    systemctl start hydra-voice-bridge.service || hh_warn "Voice-Bridge-Start fehlgeschlagen"
  else
    systemctl try-restart hydra-voice-bridge.service || hh_warn "Voice-Bridge-Neustart fehlgeschlagen"
  fi
fi

# Phase C (update-rollback.md §3.3): Dienst aktiv, /api/health ok mit dem erwarteten Commit, Migrationen durchgelaufen.
# Scheitert sie, endet err über den EXIT-Handler in den automatischen Rückweg (Phase D).
log "Prüfung nach dem Neustart (Dienst, /api/health, Migrationen; bis ${HH_UPDATE_HEALTH_TIMEOUT:-120} s)"
if ! hh_safety_verify "$($HH_GIT rev-parse HEAD)" 1; then
  log "Service-Prüfung fehlgeschlagen — siehe: journalctl -u hydrahive2 -n 50"
  err "$HH_VERIFY_REASON"
fi
hh_safety_mark_ok
log "Update erfolgreich, Service läuft."

# Nicht umkehrbare Systempakete erst jetzt (F9); Fehler sind hier nie fatal.
hh_system_upgrade || hh_warn "Systemupdates (apt) fehlgeschlagen"
hh_print_warnings
