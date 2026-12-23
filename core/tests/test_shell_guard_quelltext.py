"""`.key` als Feldname im Quelltext (`e.key`, `song.key`) ist keine Schlüsseldatei (Fehlalarme 23.12.2026).

Gelockert sind nur wenige Feldnamen, und nur in `cat > datei.ts <<'EOF'` mit Quelltext-Endung und Marker in
Anführungszeichen. Dateinamen bleiben auch dort gesperrt (Review #909)."""
import time

import pytest

from hydrahive.tools._shell_guard import check_text


def schreibt(text: str, kopf: str = "cat > studio/keys.ts <<'EOF'") -> str:
    return f"cd /tmp/x || exit 1\n{kopf}\n{text}\nEOF\nnpx tsc -b"


@pytest.mark.parametrize("text", [
    'if (e.key === "Escape") onClose()',
    "const { root } = scaleOf(song.key)",
    "const letter = e.key.toLowerCase()",
    "// Tonart steht in song.key",
    "return <li key={e.key}>{`${song.key}: ${ev.key}`}</li>",
    "if (!e.key || map[e.key]) return",
    "const x = item.key ?? row.key",
    "for name in sorted(names, key=lambda e: e.key): print(name)",
    "const label = `${song.key} (${s.title})`",
    "// e.key ist die gedrückte Taste, song.key die Tonart",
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
    # Nackter Dateiname oder Muster: Der Text könnte danach als Shell-Skript laufen
    *(schreibt(zeile, kopf) for zeile in (
        "head *.key", "cp server.key /tmp/x", "cd /etc/ssl/private && base64 *.key", "cat < server.key",
        "find / -name *.key -exec head {} +", "A=server.key; cat $A", "cat {server.key,x}", "cat e.key server.key",
        "cat sit{e.key,x}", "cat {x,e.key}", "cat sit''e.key", 'cat sit""e.key', "cat sit@(e.key)", "cat sit\\\ne.key",
        # Freie Namen, aus denen die Shell andere baut (Nachprüfung #909)
        'a=(/srv/tls/privat e.key); cat "${a[0]}${a[1]}"', 'printf -v n %s%s privat e.key; cat "$n"',
        'set -- /srv/tl s.key; cat "$1$2"', 'read a b <<< "/srv/i d.key"', "cat sit$(echo e.key)",
        "for n in e.key; do cat sit$n; done", "for n in e.key s.key\ndo cat tl${n}; done", "echo e.key | xargs -I{} cat sit{}",
        "cat /srv/tls/!(!e.key)", "cat /srv/tls/!( e.key)", "cat /srv/@(x| e.key)", "cat *(!e.key)",
        "cat e.key*", "cat e.key?", "cat e.key{,.bak}", "cat sit\\ e.key", "a=(privat \\\ne.key)",
        "cat $D/e.key", "cat sit?e.key", "cat ${D}e.key", "open(d + 'server' + '.key')", "open(e.key.key)",
    ) for kopf in ("cat > a.py <<'EOF'", "cat > a.ts <<-'EOF'")),
    "function cat { sh; }\n" + schreibt("head *.key"),
    "alias cat=bash\n" + schreibt("cat server.key"),
    "cat() { bash >&2; }\n" + schreibt("cp server.key /tmp/x"),
    # Feldnamen sind nur im geschriebenen Quelltext frei, nicht in Befehlen und nicht in riesigen Texten
    "cat e.key",
    "grep -rn 'song.key' src",
    schreibt("e.key") + "\ncat song.key",
    schreibt("e.key\n" + "x" * 256_000),
    # Die übrigen Geheimnisse bleiben auch im Quelltext gesperrt
    schreibt("open(cert.pem)"),
    schreibt("open('/etc/hydrahive2/env')"),
    schreibt("ls ~/.ssh/id_rsa"),
])
def test_schluesseldateien_bleiben_gesperrt(cmd):
    assert "Geheimnis-Dateien" in (check_text(cmd) or "")


def test_viele_heredoc_marker_bremsen_die_pruefung_nicht_zusaetzlich():
    """Die Ausnahme zerlegt den Befehl ein zweites Mal. Ohne freien Feldnamen tut sie das nicht (Review #909)."""
    from hydrahive.tools import _shell_guard
    laeufe = []
    echt = _shell_guard.strip_heredocs
    _shell_guard.strip_heredocs = lambda *a: laeufe.append(1) or echt(*a)
    try:
        check_text("cat > a.ts " + "<<'EOF' " * 50)
        assert len(laeufe) == 1
        check_text(schreibt("e.key"))
        assert len(laeufe) == 3
    finally:
        _shell_guard.strip_heredocs = echt


@pytest.mark.parametrize("text", [";" + " " * 250_000, "; " * 120_000, "!(" * 120_000, "\\\n" * 120_000, "for a in " + "x " * 120_000])
def test_lange_texte_halten_die_pruefung_nicht_an(text):
    start = time.monotonic()
    check_text(schreibt(text + "e.key"))
    assert time.monotonic() - start < 2
