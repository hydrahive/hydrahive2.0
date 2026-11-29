#!/usr/bin/env bash
# Modul-Hub-Cache füllen/aktualisieren (Review-Welle 1, Etappe D).
#
# Der Kern repariert das Pflichtmodul `tasks` beim Start aus dem Hub-Cache
# ($HH_DATA_DIR/.module-cache/hub, ein Klon von hydrahive2-modules), nicht mehr
# aus einer Kopie im Kern-Repo. Install und Update holen den Cache deshalb hier
# einmal, damit die Reparatur auch ohne Netz funktioniert.
#
# Nutzung (nach `pip install -e core`, Linux und macOS):
#   source installer/lib/module-hub-cache.sh
#   hh_module_hub_cache <repo-dir> <data-dir> <dienstnutzer> [home-des-dienstnutzers]
# Läuft als Dienstnutzer, damit der Cache ihm gehört (wie hub_client im Betrieb).
# Bricht nie ab (Rückgabe immer 0): ohne Netz bleibt ein vorhandener Cache stehen.
# Bash-3.2-tauglich (macOS).

hh_module_hub_cache() {
  local repo="$1" data="$2" owner="$3" home="${4:-}"
  local py="$repo/.venv/bin/python"
  if [ ! -x "$py" ]; then
    echo "  · Modul-Hub-Cache übersprungen ($py fehlt)"
    return 0
  fi
  if [ -z "$home" ]; then
    home="$(getent passwd "$owner" 2>/dev/null | cut -d: -f6 || true)"
    [ -n "$home" ] || home="$(dscl . -read "/Users/$owner" NFSHomeDirectory 2>/dev/null | awk '{print $2}' || true)"
    [ -n "$home" ] || home="/tmp"
  fi
  echo "  · Modul-Hub-Cache aktualisieren ($data/.module-cache/hub)"
  # cd in den Repo-Ordner: sudo -u aus einem für den Dienstnutzer unlesbaren Ordner
  # bricht sonst mit getcwd-Fehler ab (macOS-Dienstkonto).
  if [ "$(id -u)" -eq 0 ] && [ "$owner" != "root" ]; then
    ( cd "$repo" && sudo -H -u "$owner" -- env "HOME=$home" "HH_DATA_DIR=$data" "PATH=$PATH" \
        "$py" -m hydrahive.modules.hub_prefetch ) \
      || echo "  · Modul-Hub-Cache nicht aktualisiert (ohne Netz?) – vorhandener Cache bleibt"
  else
    ( cd "$repo" && env "HOME=$home" "HH_DATA_DIR=$data" "$py" -m hydrahive.modules.hub_prefetch ) \
      || echo "  · Modul-Hub-Cache nicht aktualisiert (ohne Netz?) – vorhandener Cache bleibt"
  fi
  return 0
}
