"""nginx-Block der Testseite (ziele/testbetrieb-projektagenten.md E2, vorher projekt-testumgebung.md §4 Etappe E1b):
installer/lib/nginx-project-preview.sh.

Netzprüfung macht das Backend live (preview_access.browser_reachable) – nginx sperrt selbst kein Netz mehr und zeigt
je Grund (X-Preview-Reason) eine erklärende Seite. Die Testpfade für Zertifikat und Schlüssel tragen bewusst keine
üblichen Endungen (Schutz vor Geheimnis-Zugriffen).
"""
from __future__ import annotations

import http.server
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "installer/lib/nginx-project-preview.sh"
MARKERS = ("hh_project_preview_auth", "hh_project_preview_reason")
GRUENDE = ("net_denied", "session_missing", "session_expired", "ticket_invalid", "ticket_expired", "access_revoked",
           "port_unassigned")


def _block(tmp: Path, backend: str = "127.0.0.1:8001", port: str | None = None) -> str:
    script = f'source "{LIB}"; hh_project_preview_block "$@"'
    args = ["bash", "-c", script, "_", str(tmp / "zert"), str(tmp / "schluessel"), backend, str(tmp / "cache"),
            str(tmp / "logs" / "preview.log")] + ([port] if port else [])
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def _location(conf: str, head: str) -> str:
    start = conf.index(head)
    return conf[start:conf.index("\n    }\n", start)]


def test_eigener_port_8445_mit_tls(tmp_path):
    conf = _block(tmp_path)
    assert "listen 8445 ssl;" in conf and "listen [::]:8445 ssl;" in conf
    assert f"ssl_certificate     {tmp_path / 'zert'};" in conf
    for m in MARKERS:
        assert m in conf


def test_port_als_argument(tmp_path):
    conf = _block(tmp_path, port="8443")
    assert "listen 8443 ssl;" in conf and "listen 8445" not in conf


def test_nginx_meldet_netz_entscheidet_nicht(tmp_path):
    """nginx ordnet nur ein (geo → X-HH-Preview-Home, überschreibend); entscheiden tut das Backend live."""
    conf = _block(tmp_path)
    assert "deny all" not in conf and "allow " not in conf
    assert "geo $hh_preview_home {" in conf and "default 0;" in conf and "    192.168.0.0/16 1;" in conf
    for head in ("location = /__hh_preview_auth {", "location = /__hh_preview_login {"):
        assert "proxy_set_header X-HH-Preview-Home $hh_preview_home;" in _location(conf, head)


def test_drosselung_vor_der_pruefung_und_kein_authorization_zur_testseite(tmp_path):
    conf = _block(tmp_path)
    assert "limit_req_zone $binary_remote_addr zone=hh_preview_gate" in conf
    assert "limit_req zone=hh_preview_gate" in conf
    root = _location(conf, "location / {")
    assert 'proxy_set_header Authorization "";' in root and 'proxy_set_header Proxy-Authorization "";' in root


def test_jede_anfrage_per_auth_request_und_grund_aus_der_antwort(tmp_path):
    root = _location(_block(tmp_path), "location / {")
    assert "auth_request /__hh_preview_auth;" in root
    assert "auth_request_set $hh_preview_port $upstream_http_x_preview_port;" in root
    assert "auth_request_set $hh_preview_reason $upstream_http_x_preview_reason;" in root
    assert "proxy_pass http://127.0.0.1:$hh_preview_port;" in root
    assert "error_page 401 = @hh_preview_denied;" in root and "error_page 502 504 = @hh_preview_down;" in root


def test_keine_cookies_zur_testseite_kein_set_cookie_zurueck(tmp_path):
    root = _location(_block(tmp_path), "location / {")
    assert 'proxy_set_header Cookie "";' in root
    assert "proxy_hide_header Set-Cookie;" in root


def test_websocket_wird_durchgereicht(tmp_path):
    conf = _block(tmp_path)
    root = _location(conf, "location / {")
    assert "proxy_set_header Upgrade $http_upgrade;" in root and "proxy_set_header Connection $hh_preview_conn;" in root
    assert "map $http_upgrade $hh_preview_conn {" in conf


def test_pruefstelle_intern_cache_je_cookie_und_adresse_5s(tmp_path):
    auth = _location(_block(tmp_path), "location = /__hh_preview_auth {")
    assert "internal;" in auth
    assert "proxy_pass http://127.0.0.1:8001/api/project-preview/auth;" in auth
    assert "proxy_set_header Cookie $http_cookie;" in auth
    assert "proxy_set_header X-Forwarded-For $remote_addr;" in auth            # überschreibt, nie anhängen
    assert 'proxy_cache_key "$http_cookie|$remote_addr";' in auth            # ganzer Cookie-Kopf (Review #904 B3)
    assert "proxy_cache_valid 200 5s;" in auth and "401" not in auth.split("proxy_cache_valid", 1)[1]


def test_login_zeigt_grund_bei_ablehnung(tmp_path):
    conf = _block(tmp_path)
    login = _location(conf, "location = /__hh_preview_login {")
    assert "proxy_pass http://127.0.0.1:8001/api/project-preview/login;" in login
    assert "proxy_intercept_errors on;" in login and "error_page 401 = @hh_preview_login_denied;" in login
    assert "set $hh_preview_reason $upstream_http_x_preview_reason;" in _location(conf, "location @hh_preview_login_denied {")


def test_jeder_grund_hat_text_de_und_en(tmp_path):
    conf = _block(tmp_path)
    de = conf[conf.index("map $hh_preview_reason $hh_preview_text_de"):conf.index("map $hh_preview_reason $hh_preview_text_en")]
    en = conf[conf.index("map $hh_preview_reason $hh_preview_text_en"):conf.index("log_format")]
    for grund in GRUENDE:
        assert f"    {grund} " in de and f"    {grund} " in en


def test_zugriffs_log_datensparsam_mit_vorgangs_id(tmp_path):
    conf = _block(tmp_path)
    fmt = conf[conf.index("log_format hh_preview_sparse"):conf.index(";\n", conf.index("log_format"))]
    assert "$request_id" in fmt and "$status" in fmt and "$hh_preview_reason" in fmt
    for verboten in ("$http_cookie", "$args", "$request_uri", "$remote_addr", "$query_string"):
        assert verboten not in fmt
    assert f"access_log {tmp_path / 'logs' / 'preview.log'} hh_preview_sparse;" in conf
    assert "add_header X-Request-Id $request_id always;" in conf


def test_hauptblock_csp_unveraendert():
    for rel in ("installer/modules/60-nginx.sh", "installer/modules-mac/60-nginx.sh"):
        assert "frame-src 'self' https://*:8444;" in (ROOT / rel).read_text()


# --- Installer und Update richten den Block ohne Handarbeit ein (T7) -----------------------------------------------


def test_linux_installer_haengt_den_block_an_die_hauptconfig():
    text = (ROOT / "installer/modules/60-nginx.sh").read_text()
    assert 'source "$(dirname "${BASH_SOURCE[0]}")/../lib/nginx-project-preview.sh"' in text
    call = text.index("hh_project_preview_block ")
    assert '"$TLS_DIR/hydrahive.crt"' in text[call:call + 200] and '>> "$CONF_FILE"' in text[call:call + 260]
    assert "/var/log/nginx/hh-project-preview.log" in text[call:call + 260]
    assert call < text.index("\nnginx -t\n")                       # vor der Prüfung und dem Reload
    assert ".venv/bin/python" not in text[call - 600:call]         # keine Einstellung beim Schreiben nötig


def test_mac_installer_haengt_den_block_vor_der_pruefung_an():
    text = (ROOT / "installer/modules-mac/60-nginx.sh").read_text()
    assert "/../lib/nginx-project-preview.sh\"" in text
    call = text.index("hh_project_preview_block ")
    assert '"${CERT_DIR}/server.crt"' in text[call:call + 200] and '>> "$NGINX_NEW"' in text[call:call + 300]
    assert "var/log/nginx/hh-project-preview.log" in text[call:call + 300]
    assert "brew --prefix)/var/cache/hydrahive-project-preview" in text
    assert call < text.index('-t >/dev/null 2>&1; then')            # vor nginx -t mit Rücknahme


@pytest.mark.parametrize("marker", MARKERS)
def test_update_sh_schreibt_config_neu_wenn_merkmal_fehlt(tmp_path, marker):
    """Echte Probe der update.sh-Zeile: alte Config ohne Merkmal → neu schreiben; mit Merkmal → nichts tun."""
    line = next(line.strip() for line in (ROOT / "installer/update.sh").read_text().splitlines()
                if f'grep -q "{marker}"' in line)
    assert "NEEDS_REWRITE=1" in line
    conf = tmp_path / "hydrahive2"
    for content, want in (("server { listen 443 ssl; }\n", "1"), (f"# {marker}\n", "0")):
        conf.write_text(content)
        r = subprocess.run(["bash", "-c", f'NEEDS_REWRITE=0; NGINX_CONF="$1"; {line}; echo $NEEDS_REWRITE', "_", str(conf)],
                           capture_output=True, text=True, check=True)
        assert r.stdout.strip() == want


def test_update_mac_sh_kennt_die_merkmale():
    text = (ROOT / "installer/update-mac.sh").read_text()
    loop = next(line for line in text.splitlines() if line.strip().startswith("for marker in"))
    for m in MARKERS:
        assert m in loop.split("; do")[0].split()


# --- echtes nginx (T07) --------------------------------------------------------------------------------------------

NGINX = shutil.which("nginx") or ("/usr/sbin/nginx" if Path("/usr/sbin/nginx").exists() else None)
live = pytest.mark.skipif(NGINX is None, reason="nginx nicht vorhanden (wird nicht installiert)")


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


def _write_conf(tmp_path: Path, conf_text: str) -> Path:
    for d in ("cache", "logs"):
        (tmp_path / d).mkdir(exist_ok=True)
    (tmp_path / "site.conf").write_text(conf_text)
    main = tmp_path / "nginx.conf"
    main.write_text(
        f"pid {tmp_path}/nginx.pid;\nerror_log {tmp_path}/logs/error.log;\nevents {{}}\n"
        f"http {{\n  client_body_temp_path {tmp_path}/b; proxy_temp_path {tmp_path}/p;\n"
        f"  fastcgi_temp_path {tmp_path}/f; uwsgi_temp_path {tmp_path}/u; scgi_temp_path {tmp_path}/s;\n"
        f"  include {tmp_path}/site.conf;\n}}\n")
    return main


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@live
def test_nginx_t_akzeptiert_den_block(tmp_path):
    pytest.importorskip("cryptography")
    _make_cert(tmp_path)
    main = _write_conf(tmp_path, _block(tmp_path))
    r = subprocess.run([NGINX, "-t", "-p", str(tmp_path), "-e", str(tmp_path / "logs/error.log"), "-c", str(main)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


class _FakeBackend(http.server.BaseHTTPRequestHandler):
    """Antwortet wie /api/project-preview/auth und /login (X-Preview-Port bzw. 401 + X-Preview-Reason)."""

    def log_message(self, *a: object) -> None:
        pass

    def do_GET(self) -> None:          # noqa: N802 – BaseHTTPRequestHandler-API
        cookie = self.headers.get("Cookie", "")
        home = self.headers.get("X-HH-Preview-Home")
        if self.path.startswith("/api/project-preview/auth"):
            if home != "1":
                self.send_response(401)
                self.send_header("X-Preview-Reason", "net_denied")
            elif "s=ok" in cookie:
                self.send_response(200)
                self.send_header("X-Preview-Port", str(self.server.target_port))      # type: ignore[attr-defined]
            else:
                self.send_response(401)
                reason = next((g for g in GRUENDE if f"s={g}" in cookie), "session_missing")
                self.send_header("X-Preview-Reason", reason)
        elif self.path.startswith("/api/project-preview/login"):
            if "t=gut" in self.path:
                self.send_response(303)
                self.send_header("Location", "/")
                self.send_header("Set-Cookie", "hh_project_preview=s=ok")
            else:
                self.send_response(401)
                self.send_header("X-Preview-Reason", "ticket_expired" if "t=alt" in self.path else "net_denied")
        else:
            self.send_response(404)
        self.end_headers()


@live
def test_live_probe_erklaerende_seiten_je_grund(tmp_path):
    """Echtes nginx + nachgebautes Backend: jede Ablehnung zeigt ihren Text; Dienst aus → eigene 502-Seite."""
    pytest.importorskip("cryptography")
    _make_cert(tmp_path)
    backend_port, proxy_port, target_port = _free_port(), _free_port(), _free_port()   # target: nichts lauscht
    srv = http.server.HTTPServer(("127.0.0.1", backend_port), _FakeBackend)
    srv.target_port = target_port                                                    # type: ignore[attr-defined]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    main = _write_conf(tmp_path, _block(tmp_path, backend=f"127.0.0.1:{backend_port}", port=str(proxy_port)))
    started = subprocess.run([NGINX, "-p", str(tmp_path), "-e", str(tmp_path / "logs/error.log"), "-c", str(main)],
                             capture_output=True, text=True)
    assert started.returncode == 0, started.stderr
    time.sleep(0.5)
    base = f"https://127.0.0.1:{proxy_port}"
    try:
        def get(path: str = "/", cookie: str | None = None) -> httpx.Response:
            return httpx.get(base + path, cookies={"hh_project_preview": cookie} if cookie else None, verify=False,
                             timeout=5, follow_redirects=False)

        assert (r := get()).status_code == 401 and "Keine gültige Sitzung" in r.text
        assert (r := get(cookie="s=session_expired")).status_code == 401 and "abgelaufen" in r.text
        assert (r := get(cookie="s=net_denied")).status_code == 401 and "Netz ist nicht zugelassen" in r.text
        assert "network is not allowed" in r.text and "deny" not in r.text.lower()
        assert (r := get(cookie="s=access_revoked")).status_code == 401 and "keinen Zugriff mehr" in r.text
        assert (r := get(cookie="s=ok")).status_code == 502 and "antwortet nicht" in r.text
        assert (r := get("/__hh_preview_login?t=alt")).status_code == 401 and "Link ist abgelaufen" in r.text
        assert (r := get("/__hh_preview_login?t=weg")).status_code == 401 and "Netz ist nicht zugelassen" in r.text
        r = get("/__hh_preview_login?t=gut")
        assert r.status_code == 303 and "hh_project_preview=" in r.headers.get("set-cookie", "")
        assert r.headers.get("x-request-id")
        log = (tmp_path / "logs" / "preview.log").read_text()
        assert "reason=net_denied" in log and "t=gut" not in log and "s=ok" not in log      # keine Query/Cookies
    finally:
        pid = (tmp_path / "nginx.pid").read_text().strip()
        subprocess.run(["kill", pid], check=False)
        srv.shutdown()
        time.sleep(0.3)


def test_frontend_widerrufsfrist_passt_zum_cache():
    ts = (ROOT / "frontend/src/features/projects/preview.ts").read_text()
    assert "export const REVOKE_CACHE_SECONDS = 5" in ts and "proxy_cache_valid 200 5s;" in LIB.read_text()


@live
def test_live_kopfzeile_heimnetz_kommt_von_nginx_nicht_vom_client(tmp_path):
    """Ein Client kann X-HH-Preview-Home nicht selbst setzen: nginx überschreibt sie aus seiner geo-Liste. Hier gilt
    127.0.0.1 testweise als fremd → trotz mitgeschickter Kopfzeile „1“ kommt „Netz nicht zugelassen“."""
    pytest.importorskip("cryptography")
    _make_cert(tmp_path)
    backend_port, proxy_port = _free_port(), _free_port()
    srv = http.server.HTTPServer(("127.0.0.1", backend_port), _FakeBackend)
    srv.target_port = _free_port()                                                   # type: ignore[attr-defined]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    conf = _block(tmp_path, backend=f"127.0.0.1:{backend_port}", port=str(proxy_port)).replace(
        "    127.0.0.1/32 1;", "    127.0.0.1/32 0;")
    main = _write_conf(tmp_path, conf)
    started = subprocess.run([NGINX, "-p", str(tmp_path), "-e", str(tmp_path / "logs/error.log"), "-c", str(main)],
                             capture_output=True, text=True)
    assert started.returncode == 0, started.stderr
    time.sleep(0.5)
    try:
        r = httpx.get(f"https://127.0.0.1:{proxy_port}/", cookies={"hh_project_preview": "s=ok"},
                      headers={"X-HH-Preview-Home": "1"}, verify=False, timeout=5)
        assert r.status_code == 401 and "Netz ist nicht zugelassen" in r.text
    finally:
        subprocess.run(["kill", (tmp_path / "nginx.pid").read_text().strip()], check=False)
        srv.shutdown()
        time.sleep(0.3)


@pytest.mark.parametrize("rel", ["installer/modules/60-nginx.sh", "installer/modules-mac/60-nginx.sh"])
def test_hauptblock_sperrt_pruefstelle_und_leert_heimnetz_kopfzeile(rel):
    """Security-Review #904 N1: Über den Hauptport reichte /api/ die Kopfzeile X-HH-Preview-Home des Clients durch.
    Die Prüfstelle gibt es dort nicht (404), und /api/ leert die Kopfzeile zusätzlich."""
    text = (ROOT / rel).read_text()
    block = text[text.index("location ^~ /api/project-preview/ {"):]
    assert block.split("}", 1)[0].strip().endswith("return 404;")
    api = text[text.index("    location /api/ {"):]
    api = api[:api.index("\n    }\n")]
    assert 'proxy_set_header X-HH-Preview-Home "";' in api
    assert text.index("location ^~ /api/project-preview/") < text.index("    location /api/ {")


def test_update_kennt_merkmal_der_hauptblock_sperre():
    assert 'grep -q "hh_preview_gate_block"' in (ROOT / "installer/update.sh").read_text()
    loop = next(line for line in (ROOT / "installer/update-mac.sh").read_text().splitlines()
                if line.strip().startswith("for marker in"))
    assert "hh_preview_gate_block" in loop
