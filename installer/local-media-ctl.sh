#!/usr/bin/env bash
# HydraHive2 — Anfragen aus dem System-Fenster für Local Media ausführen.
#
# Aufgerufen von hydrahive2-local-media.service (root), sobald die API
# $HH_DATA_DIR/.local_media_request geschrieben hat. Die Datei enthält genau
# ein festes Wort: "install" oder "uninstall" — oder "model:<id>" für genau ein
# Zusatzmodell aus installer/local-media-models.json (nur nach Bestätigung im
# System-Fenster). Alles andere wird verworfen.
#
# Der Marker $HH_CONFIG_DIR/local-media.enabled steuert, ob update.sh Local
# Media weiter pflegt. Er wird erst nach erfolgreicher Installation gesetzt
# und nach dem Entfernen gelöscht.
set -uo pipefail

HH_REPO_DIR="${HH_REPO_DIR:-/opt/hydrahive2}"
HH_DATA_DIR="${HH_DATA_DIR:-/var/lib/hydrahive2}"
HH_CONFIG_DIR="${HH_CONFIG_DIR:-/etc/hydrahive2}"
export HH_REPO_DIR HH_DATA_DIR HH_CONFIG_DIR

REQUEST="$HH_DATA_DIR/.local_media_request"
MARKER="$HH_CONFIG_DIR/local-media.enabled"
MODULES="$HH_REPO_DIR/installer/modules"
CATALOG="$HH_REPO_DIR/installer/local-media-models.json"
MEDIA_ROOT="${HH_MEDIA_ROOT:-/var/lib/hydrahive2/local-media}"

say() { printf '[hh2-media] %s\n' "$*"; }
# Für download_model() aus lib/local-media-download.sh (gleiche Präfixe wie say).
log() { say "$*"; }
warn() { printf '[hh2-media] %s\n' "$*" >&2; }
err() { printf '[hh2-media] %s\n' "$*" >&2; exit 1; }

# Genau ein Katalog-Modell laden. $1 = id (bereits auf [a-z0-9.-] geprüft).
# Alles Weitere (URL, Ordner, Datei, Größe, Prüfsumme) kommt aus dem festen
# Katalog; nichts davon stammt aus der Anfrage. Läuft in einer Subshell, damit
# err() aus download_model() nur diese abbricht.
install_catalog_model() {
  local id="$1" line url dir file size sha target marker free_kib
  line="$(python3 "$HH_REPO_DIR/installer/lib/local-media-catalog.py" "$CATALOG" "$id")" \
    || { say "FEHLER: Modell '$id' steht nicht im Katalog."; return 1; }
  IFS=$'\t' read -r url dir file size sha <<<"$line"
  [ -f "$MARKER" ] || { say "FEHLER: Local Media ist nicht installiert."; return 1; }
  [ -d "$MEDIA_ROOT/models" ] || { say "FEHLER: $MEDIA_ROOT/models fehlt."; return 1; }
  target="$MEDIA_ROOT/models/$dir/$file"
  marker="$MEDIA_ROOT/models/.catalog/$id"
  free_kib="$(df -Pk "$MEDIA_ROOT/models" | awk 'NR==2 {print $4}')"
  if [ ! -f "$target" ] && [ "${free_kib:-0}" -lt $(( size / 1024 + 2 * 1024 * 1024 )) ]; then
    say "FEHLER: Zu wenig freier Platz für $file."
    return 1
  fi
  install -d -m 0755 "$MEDIA_ROOT/models/$dir" "$MEDIA_ROOT/models/.catalog"
  rm -f "$marker"
  # shellcheck source=lib/local-media-download.sh
  source "$HH_REPO_DIR/installer/lib/local-media-download.sh"
  if ! ( set -e; download_model "$url" "$target" "$size" "$sha" ); then
    # Eine vollständig geladene, aber falsche Datei darf nicht liegen bleiben.
    # Ein unvollständiger Rest bleibt für das Fortsetzen erhalten.
    if [ -f "$target" ] && [ "$(stat -c %s "$target" 2>/dev/null || echo 0)" -ge "$size" ]; then
      rm -f "$target"
    fi
    return 1
  fi
  printf '%s\n' "$sha" > "$marker"
  chmod 0644 "$marker"
}

[ -f "$REQUEST" ] || exit 0
action="$(head -c 64 "$REQUEST" | tr -d '[:space:]')"
# Die Anfrage bleibt bis zum Ende liegen: Die API meldet so "läuft" und lehnt
# weitere Klicks ab. Entfernt wird sie in jedem Fall, auch nach Fehlern.
trap 'rm -f "$REQUEST"' EXIT

say "===== $(date '+%F %T') Anfrage: ${action:-leer} ====="
case "$action" in
  install)
    if bash "$MODULES/72-local-media.sh"; then
      date +%s > "$MARKER"
      say "FERTIG: install ok"
      exit 0
    fi
    say "FEHLER: install fehlgeschlagen — siehe oben. Nichts eingeschaltet."
    exit 1
    ;;
  uninstall)
    if bash "$MODULES/72-local-media-uninstall.sh"; then
      rm -f "$MARKER"
      say "FERTIG: uninstall ok"
      exit 0
    fi
    say "FEHLER: uninstall fehlgeschlagen — siehe oben."
    exit 1
    ;;
  model:*)
    id="${action#model:}"
    if [[ ! "$id" =~ ^[a-z0-9][a-z0-9.-]{0,47}$ ]]; then
      say "FEHLER: ungültige Modell-Kennung verworfen."
      exit 2
    fi
    if install_catalog_model "$id"; then
      say "FERTIG: Modell $id ok"
      exit 0
    fi
    say "FEHLER: Modell $id nicht geladen — siehe oben."
    exit 1
    ;;
  *)
    say "FEHLER: unbekannte Anfrage verworfen."
    exit 2
    ;;
esac
