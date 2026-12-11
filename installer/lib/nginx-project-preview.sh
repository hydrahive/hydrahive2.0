# shellcheck shell=bash
# nginx-Block der Testseite eines Projekts (ziele/testbetrieb-projektagenten.md E2, vorher projekt-testumgebung.md §4
# Etappe E1b). Wird von installer/modules/60-nginx.sh (Linux) und installer/modules-mac/60-nginx.sh gesourct und an
# die Config angehängt.
#
# - Eigener Port (Standard 8445, Admin-Einstellung "Port der Testseite-Durchreiche"; 8443 Labor, 8444 Vibe): Der Code
#   der Testseite läuft nie im Ursprung von HydraHive.
# - Zugang privat (Standard) oder öffentlich – Admin-Einstellung "Zugang zur Testseite" (settings.editable
#   preview_access/preview_proxy_port, Auflösung in hydrahive.projects.preview_access). Privat: nur Heimnetz,
#   Tailscale, der Rechner selbst. Öffentlich: jede Adresse, weiterhin nur mit gültigem Ticket + Cookie. Netzprüfung
#   per `geo`/`map` statt `allow`/`deny`, damit bei Ablehnung eine erklärende Seite statt eines nackten 403 geht.
# - Jede Anfrage prüft nginx per auth_request gegen /api/project-preview/auth (Cookie hh_project_preview). Das
#   Backend nennt in X-Preview-Port den Port des Projekts aus dem Cookie, bei Ablehnung in X-Preview-Reason den
#   Grund (session_missing | session_expired | access_revoked | port_unassigned). Ein gültiges Ergebnis merkt sich
#   nginx 20 s (proxy_cache) – Widerruf (Mitgliedschaft entziehen) wirkt erst nach Ablauf dieses Caches; die
#   Oberfläche nennt diese Frist (preview.ts REVOKE_CACHE_SECONDS).
# - An die Testseite gehen keine Cookies, von ihr kommt kein Set-Cookie (Cookies trennen nicht nach Port).
# - Zugriffs-Log datensparsam: kein Query-String, kein Cookie-Inhalt – nur Zeit, Methode, Pfad ohne Query, Status,
#   Vorgangs-ID (request_id, zufällig je Anfrage) zum Nachvollziehen eines einzelnen Falls ohne personenbezogene Daten.
# - Merkmal hh_project_preview_auth: update.sh / update-mac.sh schreiben die Config neu, wenn es fehlt.

HH_PREVIEW_PROXY_PORT_DEFAULT=8445
HH_PREVIEW_HOME_NETS="127.0.0.1 ::1 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 100.64.0.0/10 fc00::/7 fe80::/10 fd7a:115c:a1e0::/48"

# hh_project_preview_block <zertifikat> <schlüssel> <backend host:port> <cache-ordner> [port] [access]
# port: Durchreiche-Port (Standard $HH_PREVIEW_PROXY_PORT_DEFAULT). access: "private" (Standard) oder "public".
hh_project_preview_block() {
  local cert="$1" key="$2" backend="$3" cache="$4" port="${5:-$HH_PREVIEW_PROXY_PORT_DEFAULT}" \
        access="${6:-private}" geo="" net net_check=""
  for net in $HH_PREVIEW_HOME_NETS; do
    geo+="    $net 1;"$'\n'
  done
  if [ "$access" != "public" ]; then
    # Privat (Standard): fremdes Netz bekommt eine erklärende Seite statt eines nackten deny-403.
    # Öffentlich: dieser Block entfällt komplett – Netz spielt keine Rolle, nur Ticket+Cookie zählen (auth_request).
    net_check='    if ($hh_preview_home = 0) {
        return 495;
    }
'
  fi
  cat <<EOF

# Testseite eines Projekts (Port $port, Zugang $access) – Merkmal hh_project_preview_auth.
map \$http_upgrade \$hh_preview_conn {
    default upgrade;
    '' close;
}
# Heimnetz/Tailscale/lokal – dieselben Bereiche wie hydrahive.projects.preview_access.HOME_NETS.
geo \$hh_preview_home {
    default 0;
${geo}}
# Fehlergrund (aus auth_request_set \$hh_preview_reason_raw, siehe location /) → erklärende Seite statt nacktem Code.
map \$hh_preview_reason_raw \$hh_preview_reason_de {
    default               "Testseite: unbekannter Fehler.";
    net_denied             "Testseite: Netz nicht zugelassen. Die Testseite ist auf „privat“ gestellt – Zugang nur über Heimnetz, Tailscale oder diesen Rechner. Ein Admin kann unter Globale Einstellungen → Testseite auf „öffentlich“ stellen.";
    session_missing       "Testseite: keine gültige Sitzung. Bitte über ‚Testseite öffnen‘ im Projekt neu starten.";
    session_expired       "Testseite: die Sitzung ist abgelaufen. Bitte über ‚Testseite öffnen‘ im Projekt neu starten.";
    access_revoked        "Testseite: der Zugriff auf dieses Projekt wurde entzogen.";
    port_unassigned        "Testseite: dem Projekt ist (noch) kein Port zugewiesen. Bitte über ‚Testseite öffnen‘ neu starten.";
}
map \$hh_preview_reason_raw \$hh_preview_reason_en {
    default               "Test page: unknown error.";
    net_denied             "Test page: network not allowed. The test page is set to “private” – access only via home network, Tailscale, or this machine. An admin can switch it to “public” under Global Settings → Test page.";
    session_missing       "Test page: no valid session. Please restart via ‘Open test page’ in the project.";
    session_expired       "Test page: the session has expired. Please restart via ‘Open test page’ in the project.";
    access_revoked        "Test page: access to this project was revoked.";
    port_unassigned        "Test page: no port assigned to this project yet. Please restart via ‘Open test page’.";
}
# Datensparsames Log: Zeit, Methode, Pfad OHNE Query, Status, Vorgangs-ID (request_id) – keine Cookie-/Query-Werte.
log_format hh_preview_sparse '\$time_iso8601 reqid=\$request_id \$request_method \$uri -> \$status';
proxy_cache_path $cache levels=1 keys_zone=hh_project_preview_auth:1m max_size=5m inactive=10m use_temp_path=off;

server {
    listen $port ssl;
    listen [::]:$port ssl;
    server_name _;
    server_tokens off;
    ssl_certificate     $cert;
    ssl_certificate_key $key;
    ssl_protocols       TLSv1.2 TLSv1.3;
    access_log $cache/../hydrahive-project-preview-access.log hh_preview_sparse;
    charset utf-8;

    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "no-referrer" always;

${net_check}    error_page 495 = @hh_preview_denied;
    location @hh_preview_denied {
        default_type text/html;
        set \$hh_preview_reason_raw net_denied;
        return 403 "<!doctype html><meta charset=utf-8><title>Testseite</title><p>\$hh_preview_reason_de</p><p>\$hh_preview_reason_en</p>";
    }

    location = /__hh_preview_auth {
        internal;
        proxy_pass http://$backend/api/project-preview/auth;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
        proxy_set_header Cookie \$http_cookie;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_cache hh_project_preview_auth;
        proxy_cache_key \$cookie_hh_project_preview;
        proxy_cache_valid 200 20s;
        proxy_cache_valid 401 403 1s;
    }

    # Ticket einlösen: setzt das Cookie und leitet relativ auf "/" um – der Browser bleibt auf diesem Port.
    location = /__hh_preview_login {
        proxy_pass http://$backend/api/project-preview/login;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
    }

    location @hh_preview_login {
        default_type text/html;
        return 401 "<!doctype html><meta charset=utf-8><title>Testseite</title><p>\$hh_preview_reason_de</p><p>\$hh_preview_reason_en</p>";
    }

    # Backend meldet den Ticket-Gang ok, aber im Testprojekt läuft (noch) kein Dienst auf dem Port – von „Zugang
    # verweigert“ unterscheidbar (T07): eigene Seite statt der nackten 502/504 von nginx.
    location @hh_preview_down {
        default_type text/html;
        return 502 "<!doctype html><meta charset=utf-8><title>Testseite</title><p>Testseite: der Testdienst antwortet nicht. Bitte im Projekt-Chat einen Webserver auf dem genannten Port starten lassen.</p><p>Test page: the test service is not responding. Please have the project agent start a web server on the given port.</p>";
    }

    location / {
        auth_request /__hh_preview_auth;
        auth_request_set \$hh_preview_port \$upstream_http_x_preview_port;
        auth_request_set \$hh_preview_reason_raw \$upstream_http_x_preview_reason;
        error_page 401 = @hh_preview_login;
        error_page 502 504 = @hh_preview_down;
        proxy_pass http://127.0.0.1:\$hh_preview_port;
        proxy_http_version 1.1;
        proxy_set_header Host \$http_host;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection \$hh_preview_conn;
        proxy_set_header Cookie "";
        proxy_hide_header Set-Cookie;
        proxy_buffering off;
        proxy_read_timeout 1h;
    }
}
EOF
}
