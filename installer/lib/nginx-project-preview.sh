# shellcheck shell=bash
# nginx-Block der Testseite eines Projekts (ziele/testbetrieb-projektagenten.md E2, vorher projekt-testumgebung.md §4
# Etappe E1b). Wird von installer/modules/60-nginx.sh (Linux) und installer/modules-mac/60-nginx.sh gesourct und an
# die Config angehängt.
#
# - Eigener Port (Standard 8445, Installer-Variable HH_PREVIEW_PROXY_PORT; 8443 Labor, 8444 Vibe): Der Code der
#   Testseite läuft nie im Ursprung von HydraHive.
# - Netz: nginx ordnet die Adresse per `geo` ein (feste Liste HH_PREVIEW_HOME_NETS = preview_access.HOME_NETS, Test
#   vergleicht beide) und meldet sie dem Backend in X-HH-Preview-Home (überschreibend). Ob „privat“ oder „öffentlich“
#   gilt, entscheidet das Backend LIVE (Einstellung „Testseite öffentlich“) – der Dienst kann nginx nicht neu
#   schreiben, so wirkt der Schalter sofort, auch wenn das Backend nicht auf 127.0.0.1 lauscht (Review #904 B1).
# - Drosselung limit_req vor der Prüfung (Review #904 B2); Authorization wird nicht zur Testseite gereicht (B4).
# - Jede Anfrage prüft nginx per auth_request gegen /api/project-preview/auth (Cookie hh_project_preview). Das
#   Backend nennt in X-Preview-Port den Port des Projekts aus dem Cookie, bei Ablehnung in X-Preview-Reason den Grund.
#   Daraus macht nginx eine erklärende Seite statt eines nackten 401/403 (Merkmal hh_project_preview_reason).
# - Ein gültiges Ergebnis merkt sich nginx 5 s je Cookie UND Adresse (Widerruf/Netzwechsel greift nach ≤ 5 s).
# - An die Testseite gehen keine Cookies, von ihr kommt kein Set-Cookie (Cookies trennen nicht nach Port).
# - Zugriffs-Log datensparsam: Zeit, Vorgangs-ID, Methode, Pfad ohne Query, Status, Grund – keine Cookies, keine
#   Query-Werte, keine Adresse.
# - Merkmale hh_project_preview_auth + hh_project_preview_reason: update.sh / update-mac.sh schreiben die Config neu,
#   wenn eines fehlt.

HH_PREVIEW_PROXY_PORT="${HH_PREVIEW_PROXY_PORT:-8445}"
HH_PREVIEW_HOME_NETS="127.0.0.1/32 ::1/128 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 100.64.0.0/10 fc00::/7 fe80::/10 fd7a:115c:a1e0::/48"

# hh_project_preview_block <zertifikat> <schlüssel> <backend host:port> <cache-ordner> <log-datei> [port]
hh_project_preview_block() {
  local cert="$1" key="$2" backend="$3" cache="$4" log="$5" port="${6:-$HH_PREVIEW_PROXY_PORT}" geo="" net
  for net in $HH_PREVIEW_HOME_NETS; do
    geo+="    $net 1;"$'\n'
  done
  cat <<EOF

# Testseite eines Projekts (Port $port) – Merkmale hh_project_preview_auth, hh_project_preview_reason.
map \$http_upgrade \$hh_preview_conn {
    default upgrade;
    '' close;
}
# Heimnetz/Tailscale/dieser Rechner → X-HH-Preview-Home (das Backend entscheidet mit der Live-Einstellung).
geo \$hh_preview_home {
    default 0;
${geo}}
limit_req_zone \$binary_remote_addr zone=hh_preview_gate:10m rate=30r/s;
# Grund der Ablehnung (Backend-Header X-Preview-Reason) → erklärender Text (de/en).
map \$hh_preview_reason \$hh_preview_text_de {
    default          "Bitte die Testseite über ‚Testseite öffnen‘ im Projekt starten.";
    net_denied       "Dieses Netz ist nicht zugelassen. Die Testseite ist auf ‚privat‘ gestellt (Heimnetz, Tailscale, dieser Rechner). Öffne sie von dort – oder ein Admin schaltet in den Einstellungen unter ‚Testseite‘ den Schalter ‚Testseite öffentlich zugänglich‘ ein.";
    session_missing  "Keine gültige Sitzung. Bitte die Testseite über ‚Testseite öffnen‘ im Projekt starten.";
    session_expired  "Die Sitzung ist abgelaufen. Bitte ‚Testseite öffnen‘ im Projekt erneut klicken.";
    ticket_invalid   "Der Link ist ungültig oder wurde schon benutzt. Bitte ‚Testseite öffnen‘ im Projekt erneut klicken.";
    ticket_expired   "Der Link ist abgelaufen (gilt 60 Sekunden). Bitte ‚Testseite öffnen‘ im Projekt erneut klicken.";
    access_revoked   "Du hast keinen Zugriff mehr auf dieses Projekt.";
    port_unassigned  "Dem Projekt ist gerade kein Port zugewiesen. Bitte ‚Testseite öffnen‘ im Projekt erneut klicken.";
}
map \$hh_preview_reason \$hh_preview_text_en {
    default          "Please open the test page with ‘Open test page’ in the project.";
    net_denied       "This network is not allowed. The test page is set to ‘private’ (home network, Tailscale, this machine). Open it from there – or an admin turns on ‘Test page publicly accessible’ under ‘Test page’ in the settings.";
    session_missing  "No valid session. Please open the test page with ‘Open test page’ in the project.";
    session_expired  "The session has expired. Please click ‘Open test page’ in the project again.";
    ticket_invalid   "The link is invalid or was already used. Please click ‘Open test page’ in the project again.";
    ticket_expired   "The link has expired (valid for 60 seconds). Please click ‘Open test page’ in the project again.";
    access_revoked   "You no longer have access to this project.";
    port_unassigned  "No port is assigned to the project right now. Please click ‘Open test page’ in the project again.";
}
# Datensparsam: keine Adresse, keine Query, keine Cookies.
log_format hh_preview_sparse '\$time_iso8601 reqid=\$request_id \$request_method \$uri -> \$status reason=\$hh_preview_reason';
proxy_cache_path $cache levels=1 keys_zone=hh_project_preview_auth:1m max_size=5m inactive=10m use_temp_path=off;

server {
    listen $port ssl;
    listen [::]:$port ssl;
    server_name _;
    server_tokens off;
    ssl_certificate     $cert;
    ssl_certificate_key $key;
    ssl_protocols       TLSv1.2 TLSv1.3;
    access_log $log hh_preview_sparse;
    charset utf-8;

    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "no-referrer" always;
    add_header X-Request-Id \$request_id always;

    set \$hh_preview_reason "";
    limit_req zone=hh_preview_gate burst=300 nodelay;
    limit_req_status 429;

    location = /__hh_preview_auth {
        internal;
        proxy_pass http://$backend/api/project-preview/auth;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
        proxy_set_header Cookie \$http_cookie;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-HH-Preview-Home \$hh_preview_home;
        proxy_cache hh_project_preview_auth;
        # Ganzer Cookie-Kopf statt nur hh_project_preview: bei doppeltem Cookie liest nginx den ersten, das Backend
        # den letzten Wert – sonst ließe sich ein gültiges Ergebnis unter fremdem Schlüssel ablegen (#904 B3).
        proxy_cache_key "\$http_cookie|\$remote_addr";
        proxy_cache_valid 200 5s;
    }

    # Ticket einlösen: setzt das Cookie und leitet relativ auf "/" um – der Browser bleibt auf diesem Port.
    # Ablehnung (401 + X-Preview-Reason) → dieselbe erklärende Seite wie bei der Prüfung.
    location = /__hh_preview_login {
        proxy_pass http://$backend/api/project-preview/login;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-HH-Preview-Home \$hh_preview_home;
        proxy_intercept_errors on;
        error_page 401 = @hh_preview_login_denied;
    }

    location @hh_preview_login_denied {
        default_type text/html;
        set \$hh_preview_reason \$upstream_http_x_preview_reason;
        return 401 "<!doctype html><meta charset=utf-8><title>Testseite</title><p>\$hh_preview_text_de</p><p>\$hh_preview_text_en</p>";
    }

    location @hh_preview_denied {
        default_type text/html;
        return 401 "<!doctype html><meta charset=utf-8><title>Testseite</title><p>\$hh_preview_text_de</p><p>\$hh_preview_text_en</p>";
    }

    # Prüfung ok, aber unter dem Projekt-Port antwortet nichts – unterscheidbar von „Zugang verweigert“.
    location @hh_preview_down {
        default_type text/html;
        return 502 "<!doctype html><meta charset=utf-8><title>Testseite</title><p>Die Testseite antwortet nicht. Läuft im Projekt ein Webserver auf dem Projekt-Port (HH_PREVIEW_PORT)? Lass ihn vom Projekt-Agenten starten.</p><p>The test page is not responding. Is a web server running on the project port (HH_PREVIEW_PORT)? Have the project agent start it.</p>";
    }

    location / {
        auth_request /__hh_preview_auth;
        auth_request_set \$hh_preview_port \$upstream_http_x_preview_port;
        auth_request_set \$hh_preview_reason \$upstream_http_x_preview_reason;
        error_page 401 = @hh_preview_denied;
        error_page 502 504 = @hh_preview_down;
        proxy_pass http://127.0.0.1:\$hh_preview_port;
        proxy_http_version 1.1;
        proxy_set_header Host \$http_host;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection \$hh_preview_conn;
        proxy_set_header Cookie "";
        proxy_set_header Authorization "";
        proxy_set_header Proxy-Authorization "";
        proxy_hide_header Set-Cookie;
        proxy_buffering off;
        proxy_read_timeout 1h;
    }
}
EOF
}
