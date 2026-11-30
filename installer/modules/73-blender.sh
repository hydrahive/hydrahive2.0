#!/usr/bin/env bash
# HydraHive2 — optionales Blender (headless, 3D/Rendern für Agenten).
#
# Läuft NICHT automatisch: Eingeschaltet wird im System-Fenster (Karte „3D / Blender“, Runner
# local-media-ctl.sh mit dem Wort „blender-install“). update.sh ruft dieses Skript nur auf, wenn
# $HH_CONFIG_DIR/blender.enabled existiert.
#
# Quelle: offizielles Archiv von blender.org, Version und SHA-256 FEST eingetragen. Das apt-Paket reicht nicht:
# Ubuntus Blender bringt keine vorkompilierten CUDA/OptiX-Kerne mit (nur Quelltexte, die nvcc bräuchten).
# 4.5 LTS: Langzeitpflege, Blackwell (RTX 50) unterstützt, auf RTX 5060 Ti mit OptiX und CUDA gerendert (30.11.2026).
#
# Sperre: ohne NVIDIA-GPU, unter HH_BLENDER_MIN_VRAM_MIB Grafikspeicher oder mit zu wenig freiem Platz bricht das
# Skript ab, BEVOR etwas geladen wird. HH_BLENDER_FORCE=1 hebt die Sperre auf.
set -euo pipefail

log() { printf '\033[1;36m[hh2-blender]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[hh2-blender]\033[0m %s\n' "$*" >&2; }
err() { printf '\033[1;31m[hh2-blender]\033[0m %s\n' "$*" >&2; exit 1; }

[ "${HH_BLENDER_SKIP_ROOT_CHECK:-}" = 1 ] || [ "${HH_LOCAL_MEDIA_SKIP_ROOT_CHECK:-}" = 1 ] \
  || [ "$(id -u)" -eq 0 ] || err "Dieses Modul muss als root laufen."

DEFAULT_VERSION=4.5.17
DEFAULT_SHA256=b7d09d1aa7c346fed1e56390e815dbf1589d47324734fbad9e2007fe75ca0b8d
VERSION="${HH_BLENDER_VERSION:-$DEFAULT_VERSION}"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || err "Ungültige Blender-Version: '$VERSION'"
SHA256="${HH_BLENDER_SHA256:-}"
if [ -z "$SHA256" ]; then
  [ "$VERSION" = "$DEFAULT_VERSION" ] || err "Für Version $VERSION fehlt HH_BLENDER_SHA256 (ohne Prüfsumme wird nichts geladen)."
  SHA256="$DEFAULT_SHA256"
fi
[[ "$SHA256" =~ ^[0-9a-f]{64}$ ]] || err "HH_BLENDER_SHA256 ist keine gültige SHA-256-Summe."
SERIES="${VERSION%.*}"
URL="${HH_BLENDER_URL:-https://download.blender.org/release/Blender${SERIES}/blender-${VERSION}-linux-x64.tar.xz}"
ROOT="${HH_BLENDER_DIR:-${HH_DATA_DIR:-/var/lib/hydrahive2}/blender}"
MIN_VRAM_MIB="${HH_BLENDER_MIN_VRAM_MIB:-5000}"
case "$MIN_VRAM_MIB" in ''|*[!0-9]*) MIN_VRAM_MIB=5000 ;; esac
MIN_FREE_KIB=$((6 * 1024 * 1024))

[ "$(uname -m)" = x86_64 ] || err "Blender wird hier nur für x86_64 bereitgestellt ($(uname -m) nicht unterstützt)."
command -v nvidia-smi >/dev/null 2>&1 || err "Keine NVIDIA-GPU erkannt — Blender nicht installiert."

if [ "${HH_BLENDER_FORCE:-}" != 1 ]; then
  VRAM_MAX="$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null \
    | tr -d ' ' | grep -E '^[0-9]+$' | sort -n | tail -1 || true)"
  [ -n "$VRAM_MAX" ] || err "Grafikspeicher nicht ermittelbar — Blender nicht installiert."
  [ "$VRAM_MAX" -ge "$MIN_VRAM_MIB" ] || err "Grafikkarte hat ${VRAM_MAX} MiB, nötig sind mindestens ${MIN_VRAM_MIB} MiB — Blender nicht installiert (HH_BLENDER_FORCE=1 übersteuert)."
  probe="$ROOT"; while [ ! -e "$probe" ]; do probe="$(dirname "$probe")"; done
  FREE_KIB="$(df -Pk "$probe" | awk 'NR==2 {print $4}')"
  [ "${FREE_KIB:-0}" -ge "$MIN_FREE_KIB" ] || err "Zu wenig freier Platz unter $probe ($((FREE_KIB / 1024 / 1024)) GB, nötig 6 GB) — Blender nicht installiert."
fi

# Bibliotheken, die Blender zum Starten braucht (auch ohne Bildschirm). Fehler hier sind nur eine Warnung;
# der Start-Test unten entscheidet.
if command -v apt-get >/dev/null 2>&1; then
  export DEBIAN_FRONTEND=noninteractive
  log "Systembibliotheken für Blender prüfen"
  apt-get update -qq || warn "apt-get update fehlgeschlagen"
  apt-get install -y -qq curl ca-certificates xz-utils libgl1 libegl1 libxi6 libxrender1 libxkbcommon0 \
    libsm6 libxfixes3 libxext6 libx11-6 \
    || warn "Nicht alle Systembibliotheken ließen sich installieren — der Start-Test entscheidet."
fi
command -v curl >/dev/null 2>&1 || err "curl fehlt."

# ROOT und Zwischenordner gehören root; ein Symlink dort würde root auf fremde Ziele schreiben lassen.
[ ! -L "$ROOT" ] || err "$ROOT ist ein Symlink — nichts geschrieben."
install -d -m 0755 "$ROOT"
[ "$(stat -c %u "$ROOT")" = "$(id -u)" ] || err "$ROOT gehört nicht root — nichts geschrieben."

TARGET="$ROOT/$VERSION"
if [ -x "$TARGET/blender" ]; then
  log "Blender $VERSION ist schon vorhanden"
else
  tmp="$(mktemp -d "$ROOT/.dl.XXXXXX")"
  trap 'rm -rf --one-file-system -- "$tmp"' EXIT
  log "Blender $VERSION laden (~380 MB)"
  curl -fL --retry 3 --retry-delay 5 -o "$tmp/blender.tar.xz" "$URL" || err "Download fehlgeschlagen: $URL"
  log "Prüfsumme prüfen"
  printf '%s  %s\n' "$SHA256" "$tmp/blender.tar.xz" | sha256sum -c - >/dev/null \
    || err "SHA-256 stimmt nicht — Archiv verworfen, nichts installiert."
  log "Entpacken (~1,1 GB)"
  mkdir "$tmp/x"
  tar -xf "$tmp/blender.tar.xz" --no-same-owner --no-same-permissions -C "$tmp/x" || err "Entpacken fehlgeschlagen."
  src="$tmp/x/blender-${VERSION}-linux-x64"
  [ -x "$src/blender" ] || err "Archiv enthält kein ausführbares blender."
  chmod -R u+rwX,go+rX,go-w "$src"
  mv -T -- "$src" "$TARGET"
fi

# „current“ atomar umsetzen, danach ältere Versionen entfernen.
ln -sfn "$TARGET" "$ROOT/.current.tmp"
mv -T -- "$ROOT/.current.tmp" "$ROOT/current"
for old in "$ROOT"/[0-9]*.[0-9]*.[0-9]*; do
  [ -d "$old" ] && [ "$old" != "$TARGET" ] && { log "Alte Version entfernen: $(basename "$old")"; rm -rf --one-file-system -- "$old"; }
done

# Start-Test mit eigenem HOME (nichts landet in /root). Ohne diese Zeile gilt Blender nicht als installiert.
probe_home="$(mktemp -d)"
out="$(HOME="$probe_home" "$ROOT/current/blender" -b --factory-startup \
  --python-expr "import bpy; print('HH_BLENDER_OK', bpy.app.version_string)" 2>&1 || true)"
rm -rf --one-file-system -- "$probe_home"
printf '%s\n' "$out" | grep -q '^HH_BLENDER_OK ' || { printf '%s\n' "$out" | tail -n 8 >&2; err "Blender startet nicht (Details oben)."; }
log "Blender läuft: $(printf '%s\n' "$out" | grep '^HH_BLENDER_OK ' | head -1 | cut -d' ' -f2-)"
log "Blender ist eingerichtet: $ROOT/current"
