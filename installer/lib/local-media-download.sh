#!/usr/bin/env bash
# HydraHive2 — gemeinsamer Modell-Download für Local Media.
#
# Wird von modules/72-local-media.sh (Basismodelle) und local-media-ctl.sh
# (Zusatzmodelle aus local-media-models.json) per `source` geladen.
# download_model(url, target, min_bytes, expected_sha): setzt unvollständige
# Downloads fort und prüft Größe und sha256. Fehler beenden die Shell über
# err(). Alle Werte kommen als Argumente, nie als Shell-Text.
# shellcheck shell=bash

declare -F log  >/dev/null || log()  { printf '[hh2-media] %s\n' "$*"; }
declare -F warn >/dev/null || warn() { printf '[hh2-media] %s\n' "$*" >&2; }
declare -F err  >/dev/null || err()  { printf '[hh2-media] %s\n' "$*" >&2; exit 1; }

# Öffentliche, versionsgebundene Modelle. Unvollständige Downloads werden
# fortgesetzt; erst die Mindestgröße markiert eine Datei als verwendbar.
download_model() {
  local url="$1" target="$2" min_bytes="$3" expected_sha="$4" size=0 actual_sha=""
  [ -f "$target" ] && size="$(stat -c %s "$target" 2>/dev/null || echo 0)"
  if [ "$size" -ge "$min_bytes" ]; then
    actual_sha="$(sha256sum "$target" | cut -d' ' -f1)"
    if [ "$actual_sha" = "$expected_sha" ]; then
      log "Modell vorhanden: $(basename "$target")"
      return 0
    fi
    warn "Prüfsumme falsch, lade Modell neu: $(basename "$target")"
    rm -f "$target"
  fi
  log "Modell laden/fortsetzen: $(basename "$target")"
  curl -fL --retry 5 --retry-delay 5 --continue-at - "$url" -o "$target"
  size="$(stat -c %s "$target")"
  [ "$size" -ge "$min_bytes" ] || err "Modelldownload unvollständig: $target"
  actual_sha="$(sha256sum "$target" | cut -d' ' -f1)"
  [ "$actual_sha" = "$expected_sha" ] || err "Modelldownload hat eine ungültige Prüfsumme: $target"
}

# Zusatzmodelle aus dem Katalog (local-media-ctl.sh, Anfrage model:<id>).
# Strenger als download_model(): nur https (auch nach Weiterleitungen), Größe
# nach oben begrenzt, kein Fortsetzen (die Datei ist neu, in einem frisch
# angelegten Ordner), genaue Größe und sha256 müssen stimmen. Geschrieben wird
# nur nach $2; das Verschieben an den Zielort macht der Aufrufer.
# download_catalog_file(url, dest, size_bytes, expected_sha)
download_catalog_file() {
  local url="$1" dest="$2" size="$3" expected_sha="$4" actual_sha="" got=0
  log "Modell laden: $(basename "$dest")"
  # ulimit -f (1024-Byte-Blöcke) begrenzt auch Server, die keine Größe melden.
  ( ulimit -f $(( size / 1024 + 4096 )) 2>/dev/null
    curl -fL --proto '=https' --proto-redir '=https' --max-redirs 5 \
      --max-filesize "$size" --retry 3 --retry-delay 5 -o "$dest" "$url" ) \
    || { rm -f "$dest"; err "Modelldownload fehlgeschlagen: $(basename "$dest")"; }
  [ -f "$dest" ] && [ ! -L "$dest" ] || err "Modelldownload ohne Datei: $(basename "$dest")"
  got="$(stat -c %s "$dest")"
  [ "$got" -eq "$size" ] || { rm -f "$dest"; err "Modelldownload hat falsche Größe ($got statt $size Byte): $(basename "$dest")"; }
  actual_sha="$(sha256sum "$dest" | cut -d' ' -f1)"
  [ "$actual_sha" = "$expected_sha" ] || { rm -f "$dest"; err "Modelldownload hat eine ungültige Prüfsumme: $(basename "$dest")"; }
}
