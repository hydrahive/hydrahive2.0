"""`.key` als Feldname im Quelltext (`e.key`, `song.key`) ist keine Schlüsseldatei (Fehlalarme 23.12.2026).

Gelockert ist nur `cat > datei.ts <<'EOF'` mit Quelltext-Endung und Marker in Anführungszeichen."""
import pytest

from hydrahive.tools._shell_guard import check_text


def schreibt(text: str, kopf: str = "cat > studio/keys.ts <<'EOF'") -> str:
    return f"cd /tmp/x || exit 1\n{kopf}\n{text}\nEOF\nnpx tsc -b"


@pytest.mark.parametrize("text", [
    'if (e.key === "Escape") onClose()',
    "const { root } = scaleOf(song.key)",
    "const letter = e.key.toLowerCase()",
    "// Tonart steht in song.key",
])
@pytest.mark.parametrize("kopf", ["cat > studio/keys.ts <<'EOF'", 'cat >> a/b/Menu.tsx <<"EOF"', "cat > edit/scales.py <<'EOF'"])
def test_feldname_im_geschriebenen_quelltext_ist_frei(text, kopf):
    assert check_text(schreibt(text, kopf)) is None


@pytest.mark.parametrize("cmd", [
    "cat server.key",
    "cp tls/server.key /tmp/a.ts",
    "cat server.key > a.ts",
    # Schlüsseldatei im geschriebenen Quelltext: als Pfad oder als String
    schreibt('readFileSync("server.key")'),
    schreibt("readFileSync('/srv/tls/server.key', 'utf8')"),
    schreibt("const p = `${dir}/server.key`"),
    # Der Text wird ausgeführt oder von der Shell ausgewertet
    "python3 - <<'EOF'\nopen(d + name.key)\nEOF",
    "bash <<'EOF'\ncat server.key\nEOF",
    schreibt("$(cat server.key)", "cat > a.ts <<EOF"),
    # Andere Ziele und angehängte Befehle
    schreibt("cat server.key", "cat > a.sh <<'EOF'"),
    schreibt("x server.key", "cat > a.ts <<'EOF' | sh"),
    schreibt("x server.key", "cat > a.ts <<'EOF'; cat server.key"),
    # Nach dem Heredoc gilt wieder alles
    schreibt("e.key") + "\ncat server.key",
    # Die übrigen Geheimnisse bleiben auch im Quelltext gesperrt
    schreibt("open(cert.pem)"),
    schreibt("open('/etc/hydrahive2/env')"),
    schreibt("ls ~/.ssh/id_rsa"),
])
def test_schluesseldateien_bleiben_gesperrt(cmd):
    assert "Geheimnis-Dateien" in (check_text(cmd) or "")
