"""nginx-Block der Testseite (ziele/testbetrieb-projektagenten.md E2, vorher projekt-testumgebung.md §4 Etappe E1b):
installer/lib/nginx-project-preview.sh.

Die Testpfade für Zertifikat und Schlüssel tragen bewusst keine üblichen Endungen (Schutz vor Geheimnis-Zugriffen).
"""
from __future__ import annotations

import http.server
import shutil
import subprocess
import threading
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "installer/lib/nginx-project-preview.sh"


def _block(tmp: Path, port: str = "8445", access: str = "private") -> str:
    script = f'source "{LIB}"; hh_project_preview_block "$1" "$2" "$3" "$4" "$5" "$6"'
    args = ["bash", "-c", script, "_", str(tmp / "zert"), str(tmp / "schluessel"), "127.0.0.1:8001", str(tmp / "cache"),
            port, access]
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def _location(conf: str, head: str) -> str:
    start = conf.index(head)
    return conf[start:conf.index("\n    }\n", start)]


def test_eigener_port_8445_mit_tls(tmp_path):
    conf = _block(tmp_path)
    assert "listen 8445 ssl;" in conf and "listen [::]:8445 ssl;" in conf
    assert f"ssl_certificate     {tmp_path / 'zert'};" in conf
    assert f"ssl_certificate_key {tmp_path / 'schluessel'};" in conf
    assert "hh_project_preview_auth" in conf                       # Merkmal für update.sh / update-mac.sh


def test_port_ist_einstellbar(tmp_path):
    conf = _block(tmp_path, port="8443")
    assert "listen 8443 ssl;" in conf and "listen [::]:8443 ssl;" in conf
    assert "listen 8445" not in conf


def test_privat_prueft_heimnetz_per_geo_und_verweigert_mit_erklaerender_seite(tmp_path):
    conf = _block(tmp_path, access="private")
    for net in ("127.0.0.1", "::1", "192.168.0.0/16", "10.0.0.0/8", "100.64.0.0/10", "fd7a:115c:a1e0::/48"):
        assert f"    {net} 1;\n" in conf
    assert "geo $hh_preview_home {" in conf and "default 0;" in conf
    assert "if ($hh_preview_home = 0) {" in conf and "return 495;" in conf      # kein allow/deny → erklärende Seite
    denied = _location(conf, "location @hh_preview_denied {")
    assert "net_denied" in denied
    net_map = conf[conf.index("map $hh_preview_reason_raw $hh_preview_reason_de"):conf.index("}\nmap $hh_preview_reason_raw $hh_preview_reason_en")]
    assert "net_denied" in net_map and "privat" in net_map
    assert "private" in conf and "public" not in net_map


def test_oeffentlich_hat_keine_netzsperre(tmp_path):
    conf = _block(tmp_path, access="public")
    assert "if ($hh_preview_home = 0)" not in conf and "return 495;" not in conf
    assert "geo $hh_preview_home" in conf                       # map bleibt definiert (für browser_reachable-Status)


def test_zugriffs_log_datensparsam_mit_vorgangs_id(tmp_path):
    conf = _block(tmp_path)
    assert "log_format hh_preview_sparse" in conf
    fmt = conf[conf.index("log_format hh_preview_sparse"):conf.index(";\n", conf.index("log_format"))]
    assert "$request_id" in fmt and "$status" in fmt
    assert "$http_cookie" not in fmt and "$args" not in fmt and "$request_uri" not in fmt   # kein Query/Cookie
    assert "access_log off;" not in conf                         # Log ist AN (datensparsam statt abgeschaltet)


def test_jede_anfrage_per_auth_request_und_port_aus_der_antwort(tmp_path):
    root = _location(_block(tmp_path), "location / {")
    assert "auth_request /__hh_preview_auth;" in root
    assert "auth_request_set $hh_preview_port $upstream_http_x_preview_port;" in root
    assert "proxy_pass http://127.0.0.1:$hh_preview_port;" in root
    assert "error_page 401 = @hh_preview_login;" in root


def test_keine_cookies_zur_testseite_kein_set_cookie_zurueck(tmp_path):
    root = _location(_block(tmp_path), "location / {")
    assert 'proxy_set_header Cookie "";' in root
    assert "proxy_hide_header Set-Cookie;" in root


def test_websocket_wird_durchgereicht(tmp_path):
    conf = _block(tmp_path)
    root = _location(conf, "location / {")
    assert "proxy_set_header Upgrade $http_upgrade;" in root and "proxy_set_header Connection $hh_preview_conn;" in root
    assert "map $http_upgrade $hh_preview_conn {" in conf


def test_pruefstelle_intern_mit_cookie_und_20s_cache(tmp_path):
    auth = _location(_block(tmp_path), "location = /__hh_preview_auth {")
    assert "internal;" in auth
    assert "proxy_pass http://127.0.0.1:8001/api/project-preview/auth;" in auth
    assert "proxy_set_header Cookie $http_cookie;" in auth
    assert "proxy_cache_key $cookie_hh_project_preview;" in auth and "proxy_cache_valid 200 20s;" in auth


def test_widerruf_hat_kurze_frist_fuer_verweigerte_antworten(tmp_path):
    """Widerruf (T07): erfolgreiche Prüfungen bleiben 20s gecacht, verweigerte nur 1s – Mitgliedschaft entziehen
    wirkt praktisch sofort, nicht erst nach dem vollen 20s-Cache."""
    auth = _location(_block(tmp_path), "location = /__hh_preview_auth {")
    assert "proxy_cache_valid 401 403 1s;" in auth


def test_login_geht_an_das_backend_und_hinweis_je_grund(tmp_path):
    conf = _block(tmp_path)
    assert "proxy_pass http://127.0.0.1:8001/api/project-preview/login;" in _location(conf, "location = /__hh_preview_login {")
    hint = _location(conf, "location @hh_preview_login {")
    assert "return 401" in hint and "hh_preview_reason_de" in hint and "hh_preview_reason_en" in hint
    # Jeder Grund bekommt einen eigenen, deutschen UND englischen Text (T07: unterscheidbare Fehler).
    for grund in ("session_missing", "session_expired", "access_revoked", "port_unassigned", "net_denied"):
        assert grund in conf


def test_dienst_antwortet_nicht_eigene_seite_statt_nacktem_502(tmp_path):
    """T07: „Testdienst antwortet nicht“ ist von Zugangsfehlern unterscheidbar – eigene Seite, kein nacktes 502/504."""
    conf = _block(tmp_path)
    root = _location(conf, "location / {")
    assert "error_page 502 504 = @hh_preview_down;" in root
    down = _location(conf, "location @hh_preview_down {")
    assert "antwortet nicht" in down and "not responding" in down


def test_hauptblock_csp_unveraendert():
    for rel in ("installer/modules/60-nginx.sh", "installer/modules-mac/60-nginx.sh"):
        assert "frame-src 'self' https://*:8444;" in (ROOT / rel).read_text()


NGINX = shutil.which("nginx") or ("/usr/sbin/nginx" if Path("/usr/sbin/nginx").exists() else None)


def _make_cert(tmp_path: Path) -> None:
    import datetime

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    priv = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(priv.public_key())
            .serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=1))
            .sign(priv, hashes.SHA256()))
    (tmp_path / "zert").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (tmp_path / "schluessel").write_bytes(priv.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))


def _nginx_t(tmp_path: Path, conf_text: str) -> subprocess.CompletedProcess:
    (tmp_path / "cache").mkdir(exist_ok=True)
    (tmp_path / "logs").mkdir(exist_ok=True)
    (tmp_path / "site.conf").write_text(conf_text)
    (tmp_path / "nginx.conf").write_text(
        f"pid {tmp_path}/nginx.pid;\nerror_log {tmp_path}/logs/error.log;\nevents {{}}\n"
        f"http {{\n  client_body_temp_path {tmp_path}/b; proxy_temp_path {tmp_path}/p;\n"
        f"  fastcgi_temp_path {tmp_path}/f; uwsgi_temp_path {tmp_path}/u; scgi_temp_path {tmp_path}/s;\n"
        f"  include {tmp_path}/site.conf;\n}}\n")
    return subprocess.run([NGINX, "-t", "-p", str(tmp_path), "-e", str(tmp_path / "logs/error.log"),
                           "-c", str(tmp_path / "nginx.conf")], capture_output=True, text=True)


@pytest.mark.skipif(NGINX is None, reason="nginx nicht vorhanden (wird nicht installiert)")
@pytest.mark.parametrize("access", ["private", "public"])
def test_nginx_t_akzeptiert_den_block(tmp_path, access):
    pytest.importorskip("cryptography")
    _make_cert(tmp_path)
    r = _nginx_t(tmp_path, _block(tmp_path, access=access))
    assert r.returncode == 0, r.stderr
    assert "syntax is ok" in r.stderr and "test is successful" in r.stderr


# --- Installer und Update richten den Block ohne Handarbeit ein (T7) -----------------------------------------------

MARKER = "hh_project_preview_auth"


def test_linux_installer_haengt_den_block_an_die_hauptconfig():
    text = (ROOT / "installer/modules/60-nginx.sh").read_text()
    assert 'source "$(dirname "${BASH_SOURCE[0]}")/../lib/nginx-project-preview.sh"' in text
    call = text.index("hh_project_preview_block ")
    assert '"$TLS_DIR/hydrahive.crt"' in text[call:call + 200] and '>> "$CONF_FILE"' in text[call:call + 260]
    assert call < text.index("\nnginx -t\n")                       # vor der Prüfung und dem Reload
    assert "preview_access, preview_proxy_port" in text            # Port+Zugang aus der Admin-Einstellung (E2)


def test_mac_installer_haengt_den_block_vor_der_pruefung_an():
    text = (ROOT / "installer/modules-mac/60-nginx.sh").read_text()
    assert "/../lib/nginx-project-preview.sh\"" in text
    call = text.index("hh_project_preview_block ")
    assert '"${CERT_DIR}/server.crt"' in text[call:call + 200] and '>> "$NGINX_NEW"' in text[call:call + 260]
    assert "brew --prefix)/var/cache/hydrahive-project-preview" in text
    assert call < text.index('-t >/dev/null 2>&1; then')            # vor nginx -t mit Rücknahme
    assert "preview_access, preview_proxy_port" in text


def test_update_sh_schreibt_config_neu_wenn_block_fehlt():
    text = (ROOT / "installer/update.sh").read_text()
    assert f'grep -q "{MARKER}"' in text and "NEEDS_REWRITE=1" in text.split(f'grep -q "{MARKER}"', 1)[1].splitlines()[0]


def test_update_sh_erkennt_geaenderten_zugang_oder_port():
    """E2/T06: ändert ein Admin Port oder Zugang, muss update.sh die Config neu schreiben – dieselbe Quelle
    (preview_access.preview_access/preview_proxy_port) wie der Installer, kein zweiter Wahrheits-Ort."""
    text = (ROOT / "installer/update.sh").read_text()
    assert "preview_access, preview_proxy_port" in text
    assert 'grep -q "Testseite eines Projekts (Port $HH_PREVIEW_PORT, Zugang $HH_PREVIEW_ACCESS_MODE)" "$NGINX_CONF" || NEEDS_REWRITE=1' in text


def test_update_mac_sh_kennt_das_merkmal():
    text = (ROOT / "installer/update-mac.sh").read_text()
    loop = next(line for line in text.splitlines() if line.strip().startswith("for marker in"))
    assert MARKER in loop.split("; do")[0].split()


def test_update_mac_sh_erkennt_geaenderten_zugang_oder_port():
    text = (ROOT / "installer/update-mac.sh").read_text()
    assert "preview_access, preview_proxy_port" in text
    assert 'grep -q "Testseite eines Projekts (Port $HH_PREVIEW_PORT, Zugang $HH_PREVIEW_ACCESS_MODE)" "$NGINX_CONF" || NEEDS_NGINX=1' in text


def test_update_sh_marker_greift_bei_alter_config(tmp_path):
    """Echte Probe der update.sh-Zeile: alte Config ohne Block → neu schreiben; mit Block → nichts tun."""
    line = next(line.strip() for line in (ROOT / "installer/update.sh").read_text().splitlines()
                if f'grep -q "{MARKER}"' in line)
    conf = tmp_path / "hydrahive2"
    for content, want in (("server { listen 443 ssl; }\n", "1"), (f"# {MARKER}\n", "0")):
        conf.write_text(content)
        r = subprocess.run(["bash", "-c", f'NEEDS_REWRITE=0; NGINX_CONF="$1"; {line}; echo $NEEDS_REWRITE', "_", str(conf)],
                           capture_output=True, text=True, check=True)
        assert r.stdout.strip() == want


# --- Live-Probe: echtes nginx + echtes Fake-Backend (T07, Lieferauflage) -------------------------------------------


class _FakeBackend(http.server.BaseHTTPRequestHandler):
    """Spiegelt /api/project-preview/auth und /login wie das echte Backend (X-Preview-Reason, X-Preview-Port)."""

    def log_message(self, *a: object) -> None:
        pass

    def do_GET(self) -> None:          # noqa: N802 – BaseHTTPRequestHandler-API
        cookie = self.headers.get("Cookie", "")
        if self.path.startswith("/api/project-preview/auth"):
            if "sess=ok" in cookie:
                self.send_response(200)
                self.send_header("X-Preview-Port", str(self.server.target_port))      # type: ignore[attr-defined]
            elif "sess=expired" in cookie:
                self.send_response(401)
                self.send_header("X-Preview-Reason", "session_expired")
            else:
                self.send_response(401)
                self.send_header("X-Preview-Reason", "session_missing")
            self.end_headers()
        elif self.path.startswith("/api/project-preview/login"):
            self.send_response(401)
            self.send_header("X-Preview-Reason", "ticket_invalid")
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()


@pytest.fixture
def _free_port() -> int:
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.mark.skipif(NGINX is None, reason="nginx nicht vorhanden (wird nicht installiert)")
def test_live_probe_unterscheidbare_fehler_und_dienst_aus(tmp_path):
    """Lieferauflage: curl gegen eine lokal erzeugte nginx-Konfig – kein Ticket, abgelaufenes Ticket, Dienst aus.
    (Fremdes Netz im Privat-Modus lässt sich ohne echte fremde Adresse nicht live proben – siehe Bericht.)"""
    pytest.importorskip("cryptography")
    _make_cert(tmp_path)

    backend_port = 19999
    target_port = 19998          # geschlossener Port -> "Dienst aus"-Fall (Connection refused, kein echter Server)
    srv = http.server.HTTPServer(("127.0.0.1", backend_port), _FakeBackend)
    srv.target_port = target_port
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        conf = _block(tmp_path, port="18450", access="private").replace(
            "127.0.0.1:8001", f"127.0.0.1:{backend_port}")
        (tmp_path / "cache").mkdir()
        (tmp_path / "logs").mkdir()
        (tmp_path / "site.conf").write_text(conf)
        (tmp_path / "nginx.conf").write_text(
            f"pid {tmp_path}/nginx.pid;\nerror_log {tmp_path}/logs/error.log;\nevents {{}}\n"
            f"http {{\n  client_body_temp_path {tmp_path}/b; proxy_temp_path {tmp_path}/p;\n"
            f"  fastcgi_temp_path {tmp_path}/f; uwsgi_temp_path {tmp_path}/u; scgi_temp_path {tmp_path}/s;\n"
            f"  include {tmp_path}/site.conf;\n}}\n")
        t_run = subprocess.run([NGINX, "-t", "-p", str(tmp_path), "-c", str(tmp_path / "nginx.conf")],
                                capture_output=True, text=True)
        assert t_run.returncode == 0, t_run.stderr

        nginx_proc = subprocess.run([NGINX, "-p", str(tmp_path), "-c", str(tmp_path / "nginx.conf")],
                                     capture_output=True, text=True)
        assert nginx_proc.returncode == 0, nginx_proc.stderr
        time.sleep(0.5)
        try:
            base = "https://127.0.0.1:18450/"
            # 1) kein Ticket/Cookie -> 401 session_missing
            r = httpx.get(base, verify=False, timeout=5)
            assert r.status_code == 401 and "keine gültige Sitzung" in r.text

            # 2) abgelaufenes Ticket/Session -> 401 session_expired, unterscheidbar von (1)
            r2 = httpx.get(base, cookies={"hh_project_preview": "sess=expired"}, verify=False, timeout=5)
            assert r2.status_code == 401 and "abgelaufen" in r2.text
            assert r2.text != r.text

            # 3) gültige Session, aber Testdienst aus (target_port=0 -> kein Dienst) -> eigene Seite statt 401
            r3 = httpx.get(base, cookies={"hh_project_preview": "sess=ok"}, verify=False, timeout=5)
            assert r3.status_code in (502, 504)
            assert "antwortet nicht" in r3.text
        finally:
            pid = (tmp_path / "nginx.pid").read_text().strip()
            subprocess.run(["kill", pid], check=False)
            time.sleep(0.3)
    finally:
        srv.shutdown()


@pytest.mark.skipif(NGINX is None, reason="nginx nicht vorhanden (wird nicht installiert)")
def test_live_probe_fremdes_netz_im_privat_modus(tmp_path):
    """Lieferauflage: fremdes Netz im Privat-Modus -> erklärende 403-Seite statt nacktem deny-403.

    Ein echter fremder Client steht in dieser Sandbox nicht zur Verfügung (nur 127.0.0.1) – die geo-Zone wird darum
    exakt wie vom Skript erzeugt übernommen, nur 127.0.0.1/::1 auf "0" (= nicht im Heimnetz) gesetzt. Das prüft
    denselben Code-Pfad (geo -> if -> 495 -> @hh_preview_denied), den ein echter fremder Client auslösen würde.
    """
    pytest.importorskip("cryptography")
    _make_cert(tmp_path)
    conf = _block(tmp_path, port="18451", access="private")
    conf = conf.replace("127.0.0.1 1;", "127.0.0.1 0;").replace("::1 1;", "::1 0;")
    r = _nginx_t(tmp_path, conf)
    assert r.returncode == 0, r.stderr

    nginx_proc = subprocess.run([NGINX, "-p", str(tmp_path), "-c", str(tmp_path / "nginx.conf")],
                                 capture_output=True, text=True)
    assert nginx_proc.returncode == 0, nginx_proc.stderr
    time.sleep(0.5)
    try:
        r = httpx.get("https://127.0.0.1:18451/", cookies={"hh_project_preview": "sess=ok"}, verify=False, timeout=5)
        assert r.status_code == 403
        assert "Netz nicht zugelassen" in r.text and "network not allowed" in r.text
    finally:
        pid = (tmp_path / "nginx.pid").read_text().strip()
        subprocess.run(["kill", pid], check=False)
        time.sleep(0.3)
