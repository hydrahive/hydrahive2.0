#!/usr/bin/env bash
# HydraHive2 — Anfragen aus dem System-Fenster für Local Media ausführen.
#
# Aufgerufen von hydrahive2-local-media.service (root), sobald die API
# $HH_DATA_DIR/.local_media_request geschrieben hat. Die Datei enthält genau
# ein festes Wort: "install" oder "uninstall" — oder "model:<id>" für genau ein
# Zusatzmodell aus installer/local-media-models.json (nur nach Bestätigung im
# System-Fenster). Dazu "blender-install" / "blender-uninstall" für das
# optionale Blender (Marker blender.enabled, Modul 73-blender*.sh). Alles
# andere wird verworfen. Ein gemeinsamer Runner heißt: nie zwei dieser Aufträge
# gleichzeitig (die Anfrage-Datei ist die Sperre).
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
BLENDER_MARKER="$HH_CONFIG_DIR/blender.enabled"
MODULES="$HH_REPO_DIR/installer/modules"
CATALOG="$HH_REPO_DIR/installer/local-media-models.json"
MEDIA_ROOT="${HH_MEDIA_ROOT:-/var/lib/hydrahive2/local-media}"

say() { printf '[hh2-media] %s\n' "$*"; }
# Für download_model() aus lib/local-media-download.sh (gleiche Präfixe wie say).
log() { say "$*"; }
warn() { printf '[hh2-media] %s\n' "$*" >&2; }
err() { printf '[hh2-media] %s\n' "$*" >&2; exit 1; }

# Kein Symlink und gehört dem ausführenden (root-)Nutzer. $1 = Pfad.
# Ein fehlender Pfad gilt als ok (wird danach frisch angelegt).
safe_path() {
  [ -e "$1" ] || [ -L "$1" ] || return 0
  [ ! -L "$1" ] && [ "$(stat -c %u "$1" 2>/dev/null)" = "$(id -u)" ]
}

# Genau ein Katalog-Modell laden. $1 = id (bereits auf [a-z0-9.-] geprüft).
# Alles Weitere (URL, Ordner, Datei, Größe, Prüfsumme) kommt aus dem festen
# Katalog; nichts davon stammt aus der Anfrage. Geladen wird in einen frisch
# angelegten Ordner (mktemp -d, 0700) unter models/, geprüft und mit mv -T an
# den Zielort gesetzt. So folgt root nie einem Symlink, den der Dienst-Nutzer
# oder der ComfyUI-Container dort abgelegt haben könnte.
install_catalog_model() {
  local id="$1" line url dir file size sha target marker free_kib models tmp rc=0
  line="$(python3 -I "$HH_REPO_DIR/installer/lib/local-media-catalog.py" "$CATALOG" "$id")" \
    || { say "FEHLER: Modell '$id' steht nicht im Katalog."; return 1; }
  IFS=$'\t' read -r url dir file size sha <<<"$line"
  [ -f "$MARKER" ] || { say "FEHLER: Local Media ist nicht installiert."; return 1; }
  models="$MEDIA_ROOT/models"
  target="$models/$dir/$file"
  marker="$models/.catalog/$id"
  for p in "$MEDIA_ROOT" "$models" "$models/$dir" "$models/.catalog" "$target" "$marker"; do
    safe_path "$p" || { say "FEHLER: $p ist ein Symlink oder gehört nicht root — nichts geschrieben."; return 1; }
  done
  [ -d "$models" ] || { say "FEHLER: $models fehlt."; return 1; }
  free_kib="$(df -Pk "$models" | awk 'NR==2 {print $4}')"
  if [ ! -f "$target" ] && [ "${free_kib:-0}" -lt $(( size / 1024 + 2 * 1024 * 1024 )) ]; then
    say "FEHLER: Zu wenig freier Platz für $file."
    return 1
  fi
  mkdir -p -m 0755 "$models/$dir" "$models/.catalog" || return 1
  safe_path "$models/$dir" && safe_path "$models/.catalog" \
    || { say "FEHLER: Zielordner ist ein Symlink — nichts geschrieben."; return 1; }
  # shellcheck source=lib/local-media-download.sh
  source "$HH_REPO_DIR/installer/lib/local-media-download.sh"
  tmp="$(mktemp -d "$models/.catalog-tmp.XXXXXX")" || return 1
  if [ -f "$target" ] && [ "$(stat -c %s "$target")" -eq "$size" ] \
     && [ "$(sha256sum "$target" | cut -d' ' -f1)" = "$sha" ]; then
    log "Modell vorhanden: $file"
  else
    ( download_catalog_file "$url" "$tmp/$file" "$size" "$sha" ) || rc=1
    [ "$rc" -eq 0 ] && { mv -T -- "$tmp/$file" "$target" || rc=1; }
  fi
  if [ "$rc" -eq 0 ]; then
    printf '%s\n' "$sha" > "$tmp/marker" && chmod 0644 "$tmp/marker" \
      && mv -T -- "$tmp/marker" "$marker" || rc=1
  fi
  rm -rf --one-file-system -- "$tmp"
  [ "$rc" -eq 0 ]
}

[ -e "$REQUEST" ] || [ -L "$REQUEST" ] || exit 0
# Die Anfrage bleibt bis zum Ende liegen: Die API meldet so "läuft" und lehnt
# weitere Klicks ab. Entfernt wird sie in jedem Fall, auch nach Fehlern.
trap 'rm -f "$REQUEST"' EXIT
# Ein Symlink als Anfrage würde root fremde Dateien lesen lassen: abgelehnt.
if [ -L "$REQUEST" ] || [ ! -f "$REQUEST" ]; then
  say "===== $(date '+%F %T') Anfrage: ungültig ====="
  say "FEHLER: Anfrage ist keine gewöhnliche Datei — verworfen."
  exit 2
fi
action="$(head -c 64 "$REQUEST" | tr -d '[:space:]')"

# Ins Log kommt nur, was bekannt ist; rohe Dateiinhalte nie.
case "$action" in
  install|uninstall|blender-install|blender-uninstall) shown="$action" ;;
  model:*) if [[ "${action#model:}" =~ ^[a-z0-9][a-z0-9.-]{0,47}$ ]]; then shown="$action"; else shown="model:<ungültig>"; fi ;;
  *) shown="<unbekannt>" ;;
esac
say "===== $(date '+%F %T') Anfrage: $shown ====="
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
  blender-install)
    if bash "$MODULES/73-blender.sh"; then
      date +%s > "$BLENDER_MARKER"
      say "FERTIG: blender-install ok"
      exit 0
    fi
    say "FEHLER: blender-install fehlgeschlagen — siehe oben. Nichts eingeschaltet."
    exit 1
    ;;
  blender-uninstall)
    if bash "$MODULES/73-blender-uninstall.sh"; then
      rm -f "$BLENDER_MARKER"
      say "FERTIG: blender-uninstall ok"
      exit 0
    fi
    say "FEHLER: blender-uninstall fehlgeschlagen — siehe oben."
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
