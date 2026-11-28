#!/usr/bin/env bash
# Hinweis „HydraHive ist für einen Homeserver gedacht“ (docs/specs/homeserver-hardware.md §5.4). Wird gesourct.
#
# Eine Zeile vor dem Start, wenn der Installer auf einem Laptop (Akku), unter WSL oder auf dem Mac läuft.
# Kein Abbruch, keine Frage: die Funktion gibt immer 0 zurück. Auf einem normalen Server bleibt es still.
# Bash-3.2-tauglich (macOS): keine Arrays, kein ${var,,}.
#
# Für Tests übersteuerbar: HH_SYS_ROOT (statt /sys), HH_PROC_VERSION (statt /proc/version), HH_HINT_OS (statt uname).

HH_SYS_ROOT="${HH_SYS_ROOT:-/sys}"
HH_PROC_VERSION="${HH_PROC_VERSION:-/proc/version}"
HH_HOMESERVER_WIKI="https://github.com/hydrahive/hydrahive2.0/wiki/Hardware-und-Ausbaustufen"

# Akku vorhanden: eine /sys/class/power_supply/*/type mit Inhalt „Battery“.
hh_has_battery() {
  local f
  for f in "$HH_SYS_ROOT"/class/power_supply/*/type; do
    [ -f "$f" ] || continue
    [ "$(cat "$f" 2>/dev/null)" = "Battery" ] && return 0
  done
  return 1
}

# WSL: /proc/version enthält „microsoft“ oder „WSL“ (Groß-/Kleinschreibung egal).
hh_hint_is_wsl() {
  grep -qiE 'microsoft|wsl' "$HH_PROC_VERSION" 2>/dev/null
}

hh_homeserver_hint() {
  local os="${HH_HINT_OS:-$(uname 2>/dev/null || true)}"
  if [ "$os" = "Darwin" ] || hh_has_battery || hh_hint_is_wsl; then
    printf 'HydraHive ist für einen dauerhaft laufenden Homeserver gedacht – hier zum Ausprobieren. Ausbaustufen: %s\n' \
      "$HH_HOMESERVER_WIKI"
  fi
  return 0
}
