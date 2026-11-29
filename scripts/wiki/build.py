"""Baut das GitHub-Wiki aus den Repos (Ziel hydrahive2-modules/ziele/wiki-automatik.md, WK1–WK3).

Aufruf: python3 scripts/wiki/build.py <kern-checkout> <modul-checkout> <wiki-ordner>
Schreibt <Seite>.md, Home.md, _Sidebar.md, _Footer.md. Fehlende Artikel → Seite fehlt, Lücke im Protokoll.
Datenschutz-Treffer → Abbruch (Exit 1), dann wird nichts veröffentlicht.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pages import LEGEND, SECTIONS, label, optional_note  # noqa: E402

FORBIDDEN = [
    (r"\b192\.168\.\d+\.\d+\b", "private IP"), (r"\b10\.\d+\.\d+\.\d+\b", "private IP"),
    (r"\b172\.(1[6-9]|2\d|3[01])\.\d+\.\d+\b", "private IP"),
    (r"hydrahive-master|hydratest\b", "Rechnername"), (r"/srv/|/home/\w", "interner Pfad"),
    (r"\bTill(s)?\b", "Personenname"), (r"\bbibi\b|\bmaske\b", "Benutzername"),
    (r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|\bsk-[A-Za-z0-9-]{20,}", "Token"),
]
#: Projektgeschichte: der Gründer darf auf dieser Seite namentlich genannt werden.
ALLOW_NAME_IN = {"Was-ist-HydraHive"}


def check_public(slug: str, text: str) -> list[str]:
    hits = []
    for pat, label in FORBIDDEN:
        if label == "Personenname" and slug in ALLOW_NAME_IN:
            continue
        for m in re.finditer(pat, text):
            line = text[: m.start()].count("\n") + 1
            hits.append(f"{slug}:{line}: {label}: …{text[max(0, m.start() - 30): m.end() + 30]!r}…")
    return hits


def source_path(core: Path, mods: Path, src: tuple[str, str]) -> Path:
    kind, name = src
    if kind == "core":
        return core / "frontend" / "src" / "i18n" / "help" / "de" / f"{name}.md"
    if kind == "mod":
        return mods / name / "frontend" / "help" / "de" / f"{name}.md"
    return HERE / "texts" / f"{name}.md"


#: Bild im Artikel: nur `bilder/<datei>` direkt im Ordner, nur Rasterformate (kein SVG), keine versteckten Dateien.
IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
SAFE_IMAGE = re.compile(r"\Abilder/([A-Za-z0-9][A-Za-z0-9._-]*\.(?:webp|png|jpe?g|gif))\Z")
IMAGE_EXT = (".webp", ".png", ".jpg", ".jpeg", ".gif")
MAX_IMAGE_BYTES = 300 * 1024                                       # Spec §3.2: Ziel < 150 KB, ab 300 KB Lücke


def image_ok(file: Path) -> str:
    """'' wenn ``file`` ein echtes Bild ist, sonst der Grund. Review #811: keine Symlinks (sonst landet das Ziel
    ungeprüft im öffentlichen Wiki) und Inhalt passend zur Endung (Magic Bytes), nicht nur der Dateiname."""
    if file.is_symlink() or file.parent.is_symlink() or not file.is_file():   # auch kein verlinkter bilder/-Ordner
        return "kein normales Bild"
    if file.stat().st_size > MAX_IMAGE_BYTES:
        return f"zu groß ({file.stat().st_size // 1024} KB, höchstens {MAX_IMAGE_BYTES // 1024} KB)"
    head = file.read_bytes()[:12]
    ext = file.suffix.lower()
    good = {".webp": head[:4] == b"RIFF" and head[8:12] == b"WEBP", ".png": head[:8] == b"\x89PNG\r\n\x1a\n",
            ".jpg": head[:3] == b"\xff\xd8\xff", ".jpeg": head[:3] == b"\xff\xd8\xff",
            ".gif": head[:6] in (b"GIF87a", b"GIF89a")}.get(ext, False)
    return "" if good else "Inhalt ist kein Bild dieses Typs"


def image_dirs(core: Path, mods: Path, src: tuple[str, str]) -> tuple[Path, str] | None:
    """→ (Quellordner der Bilder, Zielordner im Wiki) für Kern- bzw. Modul-Artikel; Rahmentexte haben keine Bilder."""
    kind, name = src
    if kind == "core":
        return core / "frontend" / "src" / "i18n" / "help" / "de" / "bilder", "bilder"
    if kind == "mod":
        return mods / name / "frontend" / "help" / "de" / "bilder", f"bilder/{name}"
    return None


def rewrite_images(raw: str, dirs: tuple[Path, str] | None, slug: str) -> tuple[str, list[tuple[Path, str]], list[str]]:
    """Bildpfade im Markdown auf den Wiki-Ordner umschreiben (B1).

    → (neuer Text, [(Quelldatei, Ziel relativ zum Wiki)], Lücken). Fehlende oder unzulässige Bilder werden zum
    Alt-Text und als Lücke gemeldet; externe http(s)-Bilder bleiben unangetastet und werden nie kopiert.
    """
    used: list[tuple[Path, str]] = []
    gaps: list[str] = []

    def rep(m: re.Match) -> str:
        alt, ref = m.group(1), m.group(2)
        if re.match(r"https?://", ref):
            return m.group(0)
        ok = SAFE_IMAGE.match(ref)
        if not ok or dirs is None:
            gaps.append(f"{slug}: Bild nicht zulässig ({ref})")
            return alt
        srcdir, dest = dirs
        file = srcdir / ok.group(1)
        if not file.exists() and not file.is_symlink():
            gaps.append(f"{slug}: Bild fehlt ({ref})")
            return alt
        why = image_ok(file)
        if why:
            gaps.append(f"{slug}: Bild {why} ({ref})")
            return alt
        rel = f"{dest}/{ok.group(1)}"
        used.append((file, rel))
        return f"![{alt}]({rel})"

    return IMAGE.sub(rep, raw), used, gaps


def footer_note(src: tuple[str, str]) -> str:
    kind, name = src
    if kind == "core":
        where = f"Kern-Repo `frontend/src/i18n/help/de/{name}.md`"
    elif kind == "mod":
        where = f"Modul-Repo `{name}/frontend/help/de/{name}.md`"
    else:
        return ""
    return f"\n---\n*Quelle: In-App-Hilfe von HydraHive ({where}). Korrekturen bitte dort.*\n"


def page_md(title: str, raw: str, src: tuple[str, str], slug: str = "") -> str:
    body = re.sub(r"\A# [^\n]*\n+", "", raw).strip()            # H1 kommt aus dem Wiki-Titel
    note = optional_note(slug)
    return f"# {title}\n\n{note + chr(10) * 2 if note else ''}{body}\n{footer_note(src)}"


def build(core: Path, mods: Path, wiki: Path) -> tuple[list[str], list[str], list[str]]:
    """→ (geschriebene Seiten, Lücken, Datenschutz-Treffer)."""
    written, gaps, problems = [], [], []
    shutil.rmtree(wiki / "bilder", ignore_errors=True)               # nur noch referenzierte Bilder, nichts Altes
    for _, pages in SECTIONS:
        for slug, title, src in pages:
            path = source_path(core, mods, src)
            if not path.is_file() or not path.read_text(encoding="utf-8").strip():
                gaps.append(f"{slug}: kein Artikel ({src[0]}:{src[1]})")
                continue
            raw, used, img_gaps = rewrite_images(path.read_text(encoding="utf-8"), image_dirs(core, mods, src), slug)
            gaps += img_gaps
            for file, rel in used:
                (wiki / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, wiki / rel)
            md = page_md(title, raw, src, slug)
            problems += check_public(slug, md)
            (wiki / f"{slug}.md").write_text(md, encoding="utf-8")
            written.append(slug)
    present = set(written)
    (wiki / "_Sidebar.md").write_text(sidebar(present), encoding="utf-8")
    home = home_md(present)
    (wiki / "Home.md").write_text(home, encoding="utf-8")
    footer = (HERE / "texts" / "_Footer.md").read_text(encoding="utf-8")
    (wiki / "_Footer.md").write_text(footer, encoding="utf-8")
    problems += check_public("Home", home) + check_public("_Footer", footer)
    return written, gaps, problems


def _short(title: str) -> str:
    return title.split(" ", 1)[1] if " " in title else title


def sidebar(present: set[str]) -> str:
    lines = ["**[[🏠 Start|Home]]**", ""]
    for name, pages in SECTIONS:
        items = [f"- [[{label(s, _short(t))}|{s}]]" for s, t, _ in pages if s in present]
        if items:
            lines += [f"**{name}**", *items, ""]
    return "\n".join([*lines, f"_{LEGEND}_", ""])


def home_md(present: set[str]) -> str:
    parts = [(HERE / "texts" / "Home.md").read_text(encoding="utf-8").rstrip(), "", f"_{LEGEND}_", ""]
    for name, pages in SECTIONS:
        items = [f"- [[{label(s, t)}|{s}]]" for s, t, _ in pages if s in present]
        if items:
            parts += [f"## {name}", *items, ""]
    return "\n".join(parts)


def remove_stale(wiki: Path, written: list[str]) -> list[str]:
    """Seiten, die es nicht mehr gibt (z. B. früher aus Discord), aus dem Wiki entfernen."""
    keep = set(written) | {"Home", "_Sidebar", "_Footer"}
    gone = []
    for p in wiki.glob("*.md"):
        if p.stem not in keep:
            p.unlink()
            gone.append(p.stem)
    return sorted(gone)


def main(argv: list[str]) -> int:
    core, mods, wiki = (Path(a) for a in argv[1:4])
    wiki.mkdir(parents=True, exist_ok=True)
    written, gaps, problems = build(core, mods, wiki)
    gone = remove_stale(wiki, written)
    print(f"{len(written)} Seiten geschrieben")
    for g in gaps:
        print(f"LÜCKE: {g}")
    for g in gone:
        print(f"ENTFERNT: {g}")
    if problems:
        print("DATENSCHUTZ – Bau abgebrochen:\n" + "\n".join(problems))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
