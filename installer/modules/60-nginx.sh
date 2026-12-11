#!/usr/bin/env bash
# nginx-Reverse-Proxy mit HTTPS (Self-Signed-Cert).
# getUserMedia (Mikrofon) erfordert einen Secure Context (HTTPS oder localhost).
set -euo pipefail

log() { printf "  · %s\n" "$*"; }

if [ "${HH_INSTALL_NGINX:-yes}" = "no" ]; then
  log "nginx übersprungen (HH_INSTALL_NGINX=no)"
  exit 0
fi

if ! command -v nginx >/dev/null 2>&1; then
  log "Installiere nginx"
  apt-get install -y nginx
fi

if ! command -v openssl >/dev/null 2>&1; then
  apt-get install -y openssl
fi

# Self-Signed-Cert anlegen falls noch nicht vorhanden
TLS_DIR=/etc/hydrahive2/tls
if [ ! -f "$TLS_DIR/hydrahive.crt" ]; then
  log "Erzeuge Self-Signed-TLS-Zertifikat"
  mkdir -p "$TLS_DIR"
  # Server-IP für SAN ermitteln — sonst schlägt Zertifikatsprüfung beim LAN-Zugriff fehl
  SERVER_IP=$(ip route get 1.1.1.1 2>/dev/null | awk '/src/{print $7; exit}' || hostname -I 2>/dev/null | awk '{print $1}')
  SAN="IP:127.0.0.1"
  [ -n "$SERVER_IP" ] && [ "$SERVER_IP" != "127.0.0.1" ] && SAN="IP:127.0.0.1,IP:$SERVER_IP"
  log "TLS SAN: $SAN"
  openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
    -keyout "$TLS_DIR/hydrahive.key" \
    -out    "$TLS_DIR/hydrahive.crt" \
    -subj   "/CN=hydrahive2/O=HydraHive/C=DE" \
    -addext "subjectAltName=$SAN" \
    2>/dev/null
  chmod 600 "$TLS_DIR/hydrahive.key"
  chmod 644 "$TLS_DIR/hydrahive.crt"
fi

COMPUTE_PKI_DIR="$HH_CONFIG_DIR/compute-pki"
log "Initialisiere Compute-CA für mTLS"
env HH_CONFIG_DIR="$HH_CONFIG_DIR" HH_DATA_DIR="$HH_DATA_DIR" \
  "$HH_REPO_DIR/.venv/bin/python" -c "from hydrahive.compute.identity import ensure_compute_ca; ensure_compute_ca()"
chown -R "$HH_USER:$HH_USER" "$COMPUTE_PKI_DIR"
chmod 700 "$COMPUTE_PKI_DIR"
chmod 600 "$COMPUTE_PKI_DIR/ca-key.pem"
chmod 644 "$COMPUTE_PKI_DIR/ca-cert.pem"
COMPUTE_PROXY_SECRET="$(cat "$HH_CONFIG_DIR/compute_proxy_secret")"
COMPUTE_PROXY_SNIPPET=/etc/nginx/snippets/hydrahive-compute-secret.conf
install -d -m 0755 /etc/nginx/snippets
printf 'proxy_set_header X-HydraHive-Proxy-Secret "%s";\n' "$COMPUTE_PROXY_SECRET" > "$COMPUTE_PROXY_SNIPPET"
chmod 600 "$COMPUTE_PROXY_SNIPPET"

CONF_FILE=/etc/nginx/sites-available/hydrahive2
log "Schreibe $CONF_FILE (HTTPS)"
cat > "$CONF_FILE" <<EOF
# WebSocket-Upgrade-Helper: connection_upgrade ist 'upgrade' wenn Upgrade-Header
# gesetzt, sonst 'close' — sonst zerstört der proxy_set_header normale Requests.
map \$http_upgrade \$connection_upgrade {
    default upgrade;
    '' close;
}

# Cache-Control je Pfad: content-gehashte Assets (/assets/) sind immutable und
# dürfen hart gecacht werden; index.html/HTML NIE hart cachen — sonst hält der
# Browser nach einem Deploy die alte index.html mit toten Asset-Hashes → 404 →
# weißer Screen. 'no-cache' = speichern erlaubt, aber immer per ETag revalidieren.
map \$uri \$hh_cache_control {
    default    "no-cache";
    ~^/assets/ "public, max-age=31536000, immutable";
}

# HTTP: nur Health-Ingest durchlassen, alles andere → HTTPS
server {
    listen 80 default_server;
    listen [::]:80 default_server;
    server_name _;

    location /api/health-data/ {
        proxy_pass http://$HH_HOST:$HH_PORT;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_buffering off;
        proxy_cache off;
        client_max_body_size 64M;
    }

    location / {
        return 301 https://\$host\$request_uri;
    }
}

# HTTPS-Erzwingung hinter einem vorgeschalteten Proxy (Cloudflare, Traefik …).
# Dort endet TLS am Rand und der Request erreicht nginx per HTTP auf Port 443
# oder mit X-Forwarded-Proto=http. Der 301 im Port-80-Block oben greift dann
# nicht, weil der Proxy Port 80 selbst beantwortet.
# Aktivierung: HH_FORCE_HTTPS=1 (Default aus, damit lokale Installationen ohne
# Proxy und ohne Zertifikat nicht in eine Redirect-Schleife laufen).

server {
    listen 443 ssl default_server;
    listen [::]:443 ssl default_server;
    server_name _;

    ssl_certificate     $TLS_DIR/hydrahive.crt;
    ssl_certificate_key $TLS_DIR/hydrahive.key;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_ciphers         HIGH:!aNULL:!MD5;
    ssl_client_certificate $COMPUTE_PKI_DIR/ca-cert.pem;
    ssl_verify_client optional;
    ssl_verify_depth 1;

    root $HH_REPO_DIR/frontend/dist;
    index index.html;

    # Hinter einem Proxy (Cloudflare & Co.) meldet X-Forwarded-Proto, womit der
    # Besucher wirklich verbunden ist. Steht dort "http", kam die Anfrage
    # unverschluesselt am Rand an -> auf https umleiten, bevor irgendetwas
    # ausgeliefert wird. Ohne Proxy ist der Header leer und die Regel greift nie.
    if (\$http_x_forwarded_proto = "http") {
        return 301 https://\$host\$request_uri;
    }

    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    # HSTS: der Browser merkt sich, dass diese Domain nur verschluesselt
    # erreichbar ist — schuetzt auch, wenn jemand die Adresse ohne https
    # eintippt. Bewusst OHNE preload und mit moderatem max-age: preload ist
    # nur schwer rueckgaengig zu machen und wuerde eine Fehlkonfiguration
    # dauerhaft festschreiben. includeSubDomains ebenfalls bewusst weggelassen,
    # damit unverschluesselte Subdomains (z.B. interne Tools) nicht brechen.
    add_header Strict-Transport-Security "max-age=31536000" always;
    # microphone=(self) erlaubt Mikrofon-Zugriff vom gleichen Origin
    add_header Permissions-Policy "geolocation=(), microphone=(self), camera=(), payment=()" always;
    # Anti-Stale-Cache (siehe map \$hh_cache_control oben). Ein einzelner add_header
    # auf Server-Ebene — bewusst KEIN add_header in location-Bloecken, sonst faellt
    # die Vererbung der Security-Header (CSP etc.) weg.
    add_header Cache-Control \$hh_cache_control always;
    # script-src braucht 'unsafe-eval' wegen three.js Shader-Compile + d3 Path-Builder
    # (beide verwenden new Function()). 'wasm-unsafe-eval' für künftiges WASM
    # (xterm/novnc bauen mit WebAssembly).
    # frame-src: Vorschau des Moduls Vibe läuft in einem iframe auf Port 8444 (eigener Ursprung, nicht dieser).
    # Ohne die Freigabe bleibt die Vorschau leer. Fremde Ursprünge bleiben gesperrt.
    add_header Content-Security-Policy "default-src 'self'; img-src 'self' data: blob: https://assets.coingecko.com https://coin-images.coingecko.com https://images.cryptocompare.com https://resources.cryptocompare.com https://www.cryptocompare.com; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-eval' 'wasm-unsafe-eval'; connect-src 'self' wss:; font-src 'self' data:; media-src 'self' blob:; object-src 'none'; frame-src 'self' https://*:8444; frame-ancestors 'self'; base-uri 'self'; form-action 'self';" always;

    location / {
        try_files \$uri \$uri/ /index.html;
    }

    location = /api/compute/agent/connect {
        if (\$ssl_client_verify != SUCCESS) { return 403; }
        proxy_pass http://$HH_HOST:$HH_PORT;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "Upgrade";
        proxy_set_header Host \$host;
        proxy_set_header X-HydraHive-Node-ID \$http_x_hydrahive_node_id;
        proxy_set_header X-HydraHive-Client-Cert \$ssl_client_escaped_cert;
        include $COMPUTE_PROXY_SNIPPET;
        proxy_read_timeout 120s;
        proxy_send_timeout 120s;
        client_max_body_size 64k;
    }

    # chat-upload-limit: 200 MiB Nutzdaten + Multipart-Overhead vor FastAPI begrenzen.
    location ~ ^/api/sessions/[^/]+/messages(?:/[^/]+/resend)?/?$ {
        proxy_pass http://$HH_HOST:$HH_PORT;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 86400s;
        proxy_send_timeout 86400s;
        client_max_body_size 205M;
        error_page 413 = @chat_upload_limit_error;
    }

    location @chat_upload_limit_error {
        default_type application/json;
        return 413 '{"detail":{"code":"upload_request_too_large","params":{"max_mib":205}}}';
    }

    # Server-Kopplung (docs/specs/server-peering.md): Server-zu-Server-Aufträge
    # ohne Login, nur Ed25519-signiert. Zusätzlich nur aus dem Tailnet (CGNAT
    # 100.64.0.0/10 bzw. Tailscale-IPv6). Marker hh_peering_tailnet: update.sh
    # schreibt die Config neu, wenn er fehlt.
    location /api/peering/ {
        allow 100.64.0.0/10;
        allow fd7a:115c:a1e0::/48;
        deny all;
        proxy_pass http://$HH_HOST:$HH_PORT;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        client_max_body_size 1m;  # hh_peering_tailnet
    }

    # Modul-Ansichten im Chat (docs/specs/module-view-sandbox.md): von Agenten erzeugtes HTML mit
    # Inline-Skripten (z. B. Diagramme). Die App-CSP oben würde die Skripte blockieren (zwei CSPs → die
    # strengere gewinnt). add_header hier auf Location-Ebene → die Server-Kopfzeilen gelten an dieser Stelle
    # NICHT, darum alle nötigen hier fest. Abgeschottet: eigene leere Herkunft (sandbox ohne same-origin),
    # nichts nachladen, nichts senden. Marker hh_module_sandbox: update.sh schreibt die Config neu, wenn er fehlt.
    location ~ ^/api/module-device/[a-z0-9-]+/sandbox/ {
        add_header Content-Security-Policy "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'self'" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "no-referrer" always;
        add_header X-Frame-Options "SAMEORIGIN" always;
        add_header Strict-Transport-Security "max-age=31536000" always;
        add_header Cache-Control "no-store" always;
        proxy_pass http://$HH_HOST:$HH_PORT;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        client_max_body_size 64k;  # hh_module_sandbox
    }

    # Prüfstelle der Testseite nur über deren eigene Durchreiche (installer/lib/nginx-project-preview.sh) – hier
    # würde nginx X-HH-Preview-Home des Clients durchreichen (Security-Review #904 N1). Merkmal hh_preview_gate_block.
    location ^~ /api/project-preview/ {
        return 404;
    }

    location /api/ {
        proxy_pass http://$HH_HOST:$HH_PORT;
        proxy_set_header X-HH-Preview-Home "";
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        # WebSocket-Upgrade (Container-Console)
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection \$connection_upgrade;
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 86400s;
        proxy_send_timeout 86400s;
        client_max_body_size 8G;  # ISO-Uploads können groß sein
    }

    # VNC WebSocket-Proxy (websockify auf 127.0.0.1:6080)
    location /vnc-ws/ {
        proxy_pass http://127.0.0.1:6080/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "Upgrade";
        proxy_set_header Host \$host;
        proxy_read_timeout 86400s;
        proxy_send_timeout 86400s;
    }

    # AgentLink hat keine eigene Anmeldung. Alle /agentlink/-Wege prüft nginx per
    # auth_request gegen HydraHive (Cookie hh_agentlink, nur für Admins, gesetzt
    # über "Dashboard öffnen"). Marker hh_agentlink_auth: update.sh schreibt
    # die Config neu, wenn er fehlt (Task 3bd963b2, b2).
    location = /_hh_agentlink_auth {
        internal;
        proxy_pass http://$HH_HOST:$HH_PORT/api/agentlink/dashboard-auth;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
        proxy_set_header Cookie \$http_cookie;
        proxy_set_header X-Original-URI \$request_uri;
    }

    location @hh_agentlink_login {
        return 302 /;
    }

    # AgentLink-Frontend — SPA über denselben HTTPS-Origin, kein Mixed-Content.
    location /agentlink/ {
        auth_request /_hh_agentlink_auth;
        error_page 401 = @hh_agentlink_login;
        proxy_pass http://127.0.0.1:${HL_FRONTEND_PORT:-9001}/;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }

    # AgentLink-Backend-API — REST-Calls des Dashboards über denselben Origin.
    location /agentlink/api/ {
        auth_request /_hh_agentlink_auth;
        proxy_pass http://127.0.0.1:${HL_BACKEND_PORT:-9000}/;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_buffering off;
        proxy_cache off;
    }

    # AgentLink-WebSocket — Dashboard live-updates.
    location /agentlink/ws {
        auth_request /_hh_agentlink_auth;
        proxy_pass http://127.0.0.1:${HL_BACKEND_PORT:-9000}/ws;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "Upgrade";
        proxy_set_header Host \$host;
        proxy_read_timeout 86400s;
        proxy_send_timeout 86400s;
    }
}
EOF

# Testseite eines Projekts (installer/lib/nginx-project-preview.sh, Merkmale hh_project_preview_auth/_reason). Port aus
# HH_PREVIEW_PROXY_PORT (Standard 8445). Welche Netze zugelassen sind, entscheidet das Backend live (Einstellung
# „Testseite öffentlich“) – nginx braucht dafür kein Neuschreiben (ziele/testbetrieb-projektagenten.md E2).
# Gleiches Zertifikat wie der Hauptblock. Cache der Prüfung gehört nginx (www-data).
# shellcheck source=../lib/nginx-project-preview.sh
source "$(dirname "${BASH_SOURCE[0]}")/../lib/nginx-project-preview.sh"
HH_PREVIEW_CACHE=/var/cache/hydrahive-project-preview
install -d -m 0700 -o www-data -g www-data "$HH_PREVIEW_CACHE" 2>/dev/null || install -d -m 0700 "$HH_PREVIEW_CACHE"
hh_project_preview_block "$TLS_DIR/hydrahive.crt" "$TLS_DIR/hydrahive.key" "$HH_HOST:$HH_PORT" "$HH_PREVIEW_CACHE" \
  /var/log/nginx/hh-project-preview.log >> "$CONF_FILE"

ln -sf "$CONF_FILE" /etc/nginx/sites-enabled/hydrahive2
rm -f /etc/nginx/sites-enabled/default

log "Teste nginx-Config"
nginx -t

log "nginx aktivieren und starten"
systemctl enable nginx >/dev/null 2>&1
if systemctl is-active --quiet nginx; then
  systemctl reload nginx
else
  systemctl start nginx
fi
