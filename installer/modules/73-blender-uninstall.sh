#!/usr/bin/env bash
# HydraHive2 — Blender wieder entfernen (Gegenstück zu 73-blender.sh).
# Systembibliotheken (libgl1 …) bleiben, andere Programme nutzen sie. Den Marker blender.enabled entfernt der
# Aufrufer (local-media-ctl.sh).
set -euo pipefail

log() { printf '\033[1;36m[hh2-blender]\033[0m %s\n' "$*"; }
err() { printf '\033[1;31m[hh2-blender]\033[0m %s\n' "$*" >&2; exit 1; }

[ "${HH_BLENDER_SKIP_ROOT_CHECK:-}" = 1 ] || [ "${HH_LOCAL_MEDIA_SKIP_ROOT_CHECK:-}" = 1 ] \
  || [ "$(id -u)" -eq 0 ] || err "Dieses Modul muss als root laufen."

ROOT="${HH_BLENDER_DIR:-${HH_DATA_DIR:-/var/lib/hydrahive2}/blender}"
case "$ROOT" in /*) ;; *) err "HH_BLENDER_DIR muss ein absoluter Pfad sein: '$ROOT'" ;; esac
ROOT="$(realpath -m "$ROOT")"
[ "$ROOT" != "/" ] || err "HH_BLENDER_DIR darf nicht / sein."
[ -d "$ROOT" ] || { log "Blender ist nicht eingerichtet — nichts zu entfernen."; exit 0; }
# Nur löschen, wenn dort erkennbar eine Blender-Installation liegt (Version oder current) oder nichts.
if [ -n "$(ls -A "$ROOT")" ] && [ ! -e "$ROOT/current" ] && ! compgen -G "$ROOT/[0-9]*.[0-9]*.[0-9]*" >/dev/null; then
  err "$ROOT sieht nicht nach Blender aus (kein current/ oder Versionsordner) — nichts gelöscht."
fi
log "Blender entfernen: $ROOT ($(du -sh "$ROOT" 2>/dev/null | cut -f1))"
rm -rf --one-file-system -- "$ROOT"
log "Blender entfernt."
