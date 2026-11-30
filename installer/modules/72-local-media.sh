#!/usr/bin/env bash
# HydraHive2 — optionale lokale Media-Runtime (ComfyUI, ~33 GB Modelle).
#
# Läuft NICHT mehr automatisch: Eingeschaltet wird im System-Fenster
# (local-media-ctl.sh) oder bei der Installation (HH_INSTALL_LOCAL_MEDIA=yes).
# update.sh ruft dieses Skript nur auf, wenn $HH_CONFIG_DIR/local-media.enabled
# existiert. Wer es direkt aufruft, will installieren.
#
# Sperre: ohne NVIDIA-GPU, unter HH_MEDIA_MIN_VRAM_MIB Grafikspeicher oder mit
# zu wenig freiem Platz bricht das Skript ab, BEVOR Docker, Toolkit oder
# Downloads angefasst werden. HH_MEDIA_FORCE=1 hebt die Sperre auf.
set -euo pipefail

log() { printf '\033[1;36m[hh2-media]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[hh2-media]\033[0m %s\n' "$*" >&2; }
err() { printf '\033[1;31m[hh2-media]\033[0m %s\n' "$*" >&2; exit 1; }

[ "${HH_LOCAL_MEDIA_SKIP_ROOT_CHECK:-}" = 1 ] || [ "$(id -u)" -eq 0 ] || err "Dieses Modul muss als root laufen."
command -v nvidia-smi >/dev/null 2>&1 || err "Keine NVIDIA-GPU erkannt — Local Media nicht installiert."

MEDIA_ROOT="${HH_MEDIA_ROOT:-/var/lib/hydrahive2/local-media}"
MIN_VRAM_MIB="${HH_MEDIA_MIN_VRAM_MIB:-12000}"
case "$MIN_VRAM_MIB" in ''|*[!0-9]*) MIN_VRAM_MIB=12000 ;; esac
MIN_FREE_KIB=$((40 * 1024 * 1024))
if [ "${HH_MEDIA_FORCE:-}" != 1 ]; then
  VRAM_MAX="$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null \
    | tr -d ' ' | grep -E '^[0-9]+$' | sort -n | tail -1 || true)"
  [ -n "$VRAM_MAX" ] || err "Grafikspeicher nicht ermittelbar — Local Media nicht installiert."
  [ "$VRAM_MAX" -ge "$MIN_VRAM_MIB" ] || err "Grafikkarte hat ${VRAM_MAX} MiB, nötig sind mindestens ${MIN_VRAM_MIB} MiB — Local Media nicht installiert (HH_MEDIA_FORCE=1 übersteuert)."
  probe="$MEDIA_ROOT"; while [ ! -e "$probe" ]; do probe="$(dirname "$probe")"; done
  FREE_KIB="$(df -Pk "$probe" | awk 'NR==2 {print $4}')"
  [ "${FREE_KIB:-0}" -ge "$MIN_FREE_KIB" ] || err "Zu wenig freier Platz unter $probe ($((FREE_KIB / 1024 / 1024)) GB, nötig 40 GB) — Local Media nicht installiert."
fi
command -v apt-get >/dev/null 2>&1 || err "apt-get wird für die GPU-Runtime benötigt."

export DEBIAN_FRONTEND=noninteractive
if ! command -v docker >/dev/null 2>&1; then
  log "Docker installieren"
  apt-get update -qq
  apt-get install -y -qq docker.io
fi

# NVIDIA Container Toolkit aus dem offiziellen, signierten NVIDIA-Repository.
# Keine User-Eingaben werden in Shell-Code interpoliert.
if ! command -v nvidia-ctk >/dev/null 2>&1; then
  log "NVIDIA Container Toolkit installieren"
  apt-get update -qq
  apt-get install -y -qq curl ca-certificates gpg
  install -d -m 0755 /usr/share/keyrings
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
    | gpg --dearmor --yes -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
  curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
    | sed 's#^deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#' \
    > /etc/apt/sources.list.d/nvidia-container-toolkit.list
  apt-get update -qq
  apt-get install -y -qq nvidia-container-toolkit
fi

# Docker-Daemon und GPU-Runtime werden IMMER geprüft und bei Bedarf repariert —
# auch wenn Docker und Toolkit schon installiert sind (Daemon gestoppt/deaktiviert,
# Runtime nie in daemon.json eingetragen). Alles idempotent.
docker_up() { docker info >/dev/null 2>&1; }
# Ausgabe erst in Variable, dann grep: kein SIGPIPE-Fehlalarm unter pipefail.
has_nvidia_runtime() { local r; r="$(docker info --format '{{json .Runtimes}}' 2>/dev/null)" || return 1; case "$r" in *nvidia*) return 0 ;; *) return 1 ;; esac; }
log "Docker-Runtime für die GPU einrichten"
nvidia-ctk runtime configure --runtime=docker >/dev/null 2>&1 \
  || warn "nvidia-ctk runtime configure meldete einen Fehler — der GPU-Test unten entscheidet."
if command -v systemctl >/dev/null 2>&1; then
  systemctl enable docker >/dev/null 2>&1 || true
  if docker_up && ! has_nvidia_runtime; then
    log "Docker neu starten (NVIDIA-Runtime wird geladen)"
    systemctl restart docker || true
  elif ! docker_up; then
    log "Docker-Daemon starten"
    systemctl start docker || true
  fi
fi
for _ in $(seq 1 "${HH_DOCKER_WAIT_SECS:-30}"); do docker_up && break; sleep 1; done
docker_up || err "Docker-Daemon läuft nicht und ließ sich nicht starten (systemctl status docker / journalctl -u docker prüfen)."

# Ein kleiner CUDA-Test verhindert, dass ein kaputtes Toolkit erst beim
# ComfyUI-Start auffällt. Die Ausgabe bleibt sichtbar, damit die echte Ursache
# (Image-Download, Treiber, Runtime) erkennbar ist.
if ! gpu_out="$(docker run --rm --gpus all nvidia/cuda:12.8.1-base-ubuntu24.04 nvidia-smi 2>&1)"; then
  printf '%s\n' "$gpu_out" | tail -n 8 >&2
  err "GPU-Test im Docker-Container fehlgeschlagen (Details oben). Treiber/Kernel bzw. Internetzugang für das CUDA-Image prüfen."
fi

MEDIA_IMAGE="${HH_MEDIA_IMAGE:-yanwk/comfyui-boot:cu128-slim}"
REPO_DIR="${HH_REPO_DIR:-/opt/hydrahive2}"
install -d -m 0755 "$MEDIA_ROOT/data" "$MEDIA_ROOT/models"/{checkpoints,diffusion_models,text_encoders,clip_vision,vae}

# Öffentliche, versionsgebundene Basismodelle. Unvollständige Downloads werden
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

download_model \
  "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors" \
  "$MEDIA_ROOT/models/checkpoints/sd_xl_base_1.0.safetensors" 6900000000 \
  "31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b"
download_model \
  "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors" \
  "$MEDIA_ROOT/models/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors" 2800000000 \
  "be531024cd9018cb5b48c40cfbb6a6191645b1c792eb8bf4f8c1c6e10f924dc5"
download_model \
  "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors" \
  "$MEDIA_ROOT/models/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors" 6700000000 \
  "c3355d30191f1f066b26d93fba017ae9809dce6c627dda5f6a66eaa651204f68"
download_model \
  "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/vae/wan_2.1_vae.safetensors" \
  "$MEDIA_ROOT/models/vae/wan_2.1_vae.safetensors" 250000000 \
  "2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b"
# FLF2V (First/Last Frame to Video) für lokale Start-/Endbild-Übergänge.
download_model \
  "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/diffusion_models/wan2.1_flf2v_720p_14B_fp8_e4m3fn.safetensors" \
  "$MEDIA_ROOT/models/diffusion_models/wan2.1_flf2v_720p_14B_fp8_e4m3fn.safetensors" 16000000000 \
  "d68ca694a695274e48e00974128337e06e497d95a1dc09e86fd2a01a405f455f"
download_model \
  "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/clip_vision/clip_vision_h.safetensors" \
  "$MEDIA_ROOT/models/clip_vision/clip_vision_h.safetensors" 1200000000 \
  "64a7ef761bfccbadbaa3da77366aac4185a6c58fa5de5f589b42a65bcc21f161"

log "ComfyUI-Image aktualisieren: $MEDIA_IMAGE"
docker pull "$MEDIA_IMAGE" >/dev/null

docker rm -f hydra-comfyui >/dev/null 2>&1 || true
log "ComfyUI localhost-only starten"
# SDXL passt auf 16-GiB-Karten nicht zuverlässig zusammen mit dem CLIP-Encoder
# in den VRAM. --lowvram versucht weiterhin zu viel des Checkpoints zu laden und
# endet bei der CLIP-Ladung mit OOM. --novram verschiebt die Gewichte aggressiv
# auf den Host-RAM; größere Karten bleiben im schnelleren Normalmodus.
# Der Grenzwert wird aus nvidia-smi abgeleitet.
VRAM_MIB="$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | tr -d ' ')"
COMFY_ARGS=""
[ "${VRAM_MIB:-0}" -lt 20000 ] && COMFY_ARGS="--novram"
docker run -d --name hydra-comfyui --restart unless-stopped --gpus all \
  -e "CLI_ARGS=$COMFY_ARGS" \
  -p 127.0.0.1:8188:8188 \
  -v "$MEDIA_ROOT/data:/root/ComfyUI" \
  -v "$MEDIA_ROOT/models:/root/ComfyUI/models" \
  "$MEDIA_IMAGE" >/dev/null

install -d -m 0755 "${HH_CONFIG_DIR:-/etc/hydrahive2}"
cat > "${HH_CONFIG_DIR:-/etc/hydrahive2}/local-media.env" <<EOF
# Automatisch verwaltet — Local Media Runtime
HH_MEDIA_API_BASE=http://127.0.0.1:8188
HH_MEDIA_CONTAINER=hydra-comfyui
HH_MEDIA_IMAGE=$MEDIA_IMAGE
HH_MEDIA_ROOT=$MEDIA_ROOT
EOF
chmod 0644 "${HH_CONFIG_DIR:-/etc/hydrahive2}/local-media.env"

# Backend und Workflows atomar in die bestehende LLM-Konfiguration eintragen.
# Andere Provider/Defaults bleiben unverändert.
CONFIG_DIR="${HH_CONFIG_DIR:-/etc/hydrahive2}"
LLM_CONFIG="$CONFIG_DIR/llm.json"
export LLM_CONFIG REPO_DIR
python3 - <<'PY'
import json
import os
from pathlib import Path

config_path = Path(os.environ["LLM_CONFIG"])
workflow_dir = Path(os.environ["REPO_DIR"]) / "installer" / "media-workflows"
data = json.loads(config_path.read_text()) if config_path.exists() else {"providers": []}
workflows = [json.loads((workflow_dir / name).read_text()) for name in (
    "sdxl-image.json", "wan21-t2v.json", "wan21-flf2v.json",
)]
backend = {
    "id": "local-gpu",
    "name": "Lokale GPU (ComfyUI)",
    "type": "comfyui",
    "api_base": "http://127.0.0.1:8188",
    "workflows": workflows,
}
items = [item for item in data.get("media_backends", []) if item.get("id") != backend["id"]]
data["media_backends"] = [*items, backend]
tmp = config_path.with_suffix(".json.tmp")
tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
tmp.replace(config_path)
PY
chown "${HH_USER:-hydrahive}:${HH_USER:-hydrahive}" "$LLM_CONFIG" 2>/dev/null || true
chmod 0640 "$LLM_CONFIG"
log "Local Media Runtime bereit: SDXL-Bild + Wan-Video auf localhost:8188 registriert."
