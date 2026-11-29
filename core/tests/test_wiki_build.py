"""Wiki und PDF-Handbuch aus den Repos (Ziel hydrahive2-modules/ziele/wiki-automatik.md, WK1–WK4)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
WIKI = REPO / "scripts" / "wiki"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"wiki_{name}", WIKI / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(WIKI))
    spec.loader.exec_module(mod)
    return mod


build = _load("build")
pdf_html = _load("pdf_html")
pages = _load("pages")


@pytest.fixture
def repos(tmp_path):
    """Kern- und Modul-Checkout mit je einem Artikel für jede Seite aus pages.py – außer zwei absichtlichen Lücken."""
    core, mods = tmp_path / "core", tmp_path / "mods"
    missing = {("core", "vault"), ("mod", "vr")}
    for _, items in pages.SECTIONS:
        for slug, title, (kind, name) in items:
            if kind == "text" or (kind, name) in missing:
                continue
            p = (core / "frontend/src/i18n/help/de" / f"{name}.md" if kind == "core"
                 else mods / name / "frontend/help/de" / f"{name}.md")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f"# {name} – Titel\n\nText zu {name}. Siehe auch **{slug}**.\n\n*Stand: {name} 1.0*\n")
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "Alt-aus-Discord.md").write_text("alt")
    return core, mods, wiki


def test_baut_kern_und_modul_seiten_mit_seitenleiste(repos):
    core, mods, wiki = repos
    written, gaps, problems = build.build(core, mods, wiki)
    assert problems == []
    assert "Buddy" in written and "Haushaltsbuch" in written                  # Kern + Modul
    buddy = (wiki / "Buddy.md").read_text()
    assert buddy.startswith("# 🤖 Buddy") and "# buddy – Titel" not in buddy   # H1 aus dem Wiki-Titel
    assert "Kern-Repo `frontend/src/i18n/help/de/buddy.md`" in buddy
    assert "Modul-Repo `haushaltsbuch/frontend/help/de/haushaltsbuch.md`" in (wiki / "Haushaltsbuch.md").read_text()
    side = (wiki / "_Sidebar.md").read_text()
    assert side.index("**🚀 Einstieg**") < side.index("**🖥️ Server & Betrieb**")
    assert "PDF" in (wiki / "Home.md").read_text()


def test_keine_discord_quelle_im_werkzeug():
    for f in ("build.py", "pages.py", "pdf_html.py"):
        src = (WIKI / f).read_text(encoding="utf-8").lower()
        assert "discord.com/channels" not in src and "handbuch-2026" not in src and "/_work" not in src, f
    kinds = {src[0] for _, items in pages.SECTIONS for _, _, src in items}
    assert kinds <= {"core", "mod", "text"}


def test_luecke_seite_fehlt_bau_laeuft(repos):
    core, mods, wiki = repos
    written, gaps, problems = build.build(core, mods, wiki)
    assert "Vault" not in written and "HydraVR" not in written
    assert any(g.startswith("Vault:") for g in gaps) and any(g.startswith("HydraVR:") for g in gaps)
    assert "[[" + "Vault" not in (wiki / "_Sidebar.md").read_text()            # nicht verlinkt
    assert problems == []


def test_alte_seiten_werden_entfernt(repos):
    core, mods, wiki = repos
    written, _, _ = build.build(core, mods, wiki)
    gone = build.remove_stale(wiki, written)
    assert gone == ["Alt-aus-Discord"] and not (wiki / "Alt-aus-Discord.md").exists()
    assert (wiki / "Home.md").exists() and (wiki / "_Sidebar.md").exists()


@pytest.mark.parametrize("leak", ["Server 192.168.178.2", "auf hydrahive-master", "unter /srv/hh-arbeit",
                                  "Token ghp_abcdefghijklmnopqrstuvwxyz12", "frag Till"])
def test_datenschutz_bricht_ab(repos, leak, capsys):
    core, mods, wiki = repos
    p = core / "frontend/src/i18n/help/de/buddy.md"
    p.write_text(p.read_text() + f"\n{leak}\n")
    assert build.main(["x", str(core), str(mods), str(wiki)]) == 1
    assert "DATENSCHUTZ" in capsys.readouterr().out


def test_ohne_treffer_exit_0(repos):
    core, mods, wiki = repos
    assert build.main(["x", str(core), str(mods), str(wiki)]) == 0


def test_echte_artikel_des_repos_sind_sauber():
    """Die Kern-Hilfe dieses Checkouts besteht die Datenschutz-Prüfung (Modul-Repo prüft der Workflow)."""
    hits = []
    for p in (REPO / "frontend/src/i18n/help/de").glob("*.md"):
        hits += build.check_public(p.stem, p.read_text(encoding="utf-8"))
    for p in (WIKI / "texts").glob("*.md"):
        hits += build.check_public(p.stem, p.read_text(encoding="utf-8"))
    assert hits == []


def test_pdf_dokument_mit_inhalt_und_spruengen(repos):
    core, mods, wiki = repos
    build.build(core, mods, wiki)
    doc = pdf_html.document(wiki, lambda md: f"<pre>{md}</pre>", "23.11.2026")
    assert "HydraHive-Handbuch" in doc and "Stand: 23.11.2026" in doc and "<h1>Inhalt</h1>" in doc
    assert 'id="p-buddy"' in doc and 'href="#p-buddy"' in doc
    assert 'id="p-home"' in doc
    assert "[[" not in doc.replace("[[🏠", "")                                 # alle Wiki-Links aufgelöst
    assert doc.index('id="p-was-ist-hydrahive"') < doc.index('id="p-hydravr"' if 'id="p-hydravr"' in doc
                                                             else 'id="p-vibe"')


def test_unbekannter_wikilink_wird_text():
    assert pdf_html.wikilinks("[[Gibts nicht|Nirgends]] und [[Buddy]]", {"Buddy"}) == \
        "Gibts nicht und [Buddy](#p-buddy)"


def test_workflow_baut_wiki_und_pdf_und_haengt_an_festen_release():
    wf = (REPO / ".github/workflows/wiki.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch" in wf and "schedule" in wf and "frontend/src/i18n/help/de/**" in wf
    assert "scripts/wiki/build.py . _modules _wiki" in wf and "repository: hydrahive/hydrahive2-modules" in wf
    assert "pdf_html.py" in wf and "pdf_print.py" in wf
    assert "gh release upload handbuch HydraHive-Handbuch.pdf --clobber" in wf
    assert "contents: write" in wf
    # Wiki-Startseite verlinkt genau diese Adresse
    home = (WIKI / "texts" / "Home.md").read_text(encoding="utf-8")
    assert "releases/download/handbuch/HydraHive-Handbuch.pdf" in home


def test_geschichte_beginnt_2025():
    """Till, 28.11.2026: HydraHive begann 2025, nicht 2026 – „Anfang 2026“ unterschlug ein Jahr Entwicklung
    (ClaudeBrain, OctopOS, HydraHive 1). HydraHive 2 startete am 28.04.2026 (erster Commit des Repos)."""
    text = (WIKI / "texts" / "Was-ist-HydraHive.md").read_text(encoding="utf-8")
    assert "begann 2025" in text
    assert "Anfang 2026" not in text
    assert "28. April 2026" in text


# --- Optionale Module markieren (Till 28.11.2026: „die Leute denken meist, dass sie das alles installieren“) ----------

def test_modul_seiten_haben_hinweis_oben_kernseiten_nicht(repos):
    core, mods, wiki = repos
    build.build(core, mods, wiki)
    haushalt = (wiki / "Haushaltsbuch.md").read_text()
    assert haushalt.splitlines()[2].startswith("> 🧩 **Optionales Modul**")
    assert "Einstellungen → Module" in haushalt.splitlines()[2]
    assert "Optionales Modul" not in (wiki / "Buddy.md").read_text()


def test_zusatz_module_des_servers_haben_eigenen_hinweis(repos):
    core, mods, wiki = repos
    build.build(core, mods, wiki)
    vms = (wiki / "VMs.md").read_text()
    assert vms.splitlines()[2].startswith("> 🧩 **Optionales Zusatz-Modul**")
    assert "System → Erweiterungen" in vms.splitlines()[2]
    assert "Optional" not in (wiki / "Kommunikation.md").read_text().splitlines()[2]


def test_seitenleiste_und_startseite_markieren_optionales_mit_legende(repos):
    core, mods, wiki = repos
    build.build(core, mods, wiki)
    side, home = (wiki / "_Sidebar.md").read_text(), (wiki / "Home.md").read_text()
    for text in (side, home):
        assert "Haushaltsbuch 🧩|Haushaltsbuch]]" in text
        assert "Virtuelle Maschinen 🧩|VMs]]" in text
        assert "Buddy – dein persönlicher Assistent|Buddy]]" in text      # Kern ohne Zeichen
        assert "🧩 = optional" in text


def test_jede_modulseite_ist_optional_markiert():
    """Neue Module bekommen die Markierung von selbst: alle (mod, …)-Seiten gelten als optional."""
    for _, items in pages.SECTIONS:
        for slug, _, (kind, _) in items:
            assert (kind == "mod") <= pages.is_optional(slug), slug


def test_pdf_inhaltsverzeichnis_zeigt_markierung(repos):
    core, mods, wiki = repos
    build.build(core, mods, wiki)
    doc = pdf_html.document(wiki, render=lambda md: md, today="28.11.2026")
    toc = doc.split('<div class="toc">', 1)[1].split("</div>", 1)[0]
    assert "Haushaltsbuch 🧩" in toc and "🧩 = optional" in toc


def test_kein_kernseiten_titel_nutzt_das_optional_zeichen():
    """Review #809: 🧩 heißt „optional“ – ein Kern-Titel mit 🧩 sähe wie eine optionale Seite aus."""
    for _, items in pages.SECTIONS:
        for slug, title, _ in items:
            if not pages.is_optional(slug):
                assert pages.MARK not in title, slug


def test_readme_jede_markierte_zeile_und_kein_kern_mit_zeichen():
    """Review #809: Legende „ohne 🧩 = Kern“ – das Tasks-Modul muss in beiden Sprachen markiert sein."""
    for name, word in (("README.de.md", "Tasks-Board"), ("README.md", "Tasks board"),
                       ("README.de.md", "🧩 Samba-Shares"), ("README.md", "🧩 Samba shares")):   # Zusatz-Modul
        text = (REPO / name).read_text(encoding="utf-8")
        line = next((ln for ln in text.splitlines() if word in ln), "")
        assert "🧩" in line, (name, word)


# --- Bilder in Hilfe-Artikeln (docs/specs/handbuch-screenshots.md, Etappe S1: B1, B2) ---------------------------------

PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001"
                    "e221bc330000000049454e44ae426082")


def _core_article(core, name, body):
    p = core / "frontend/src/i18n/help/de" / f"{name}.md"
    p.write_text(f"# {name}\n\n{body}\n")


def _core_bild(core, name, data=PNG):
    p = core / "frontend/src/i18n/help/de/bilder" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def _mod_article(mods, name, body):
    p = mods / name / "frontend/help/de" / f"{name}.md"
    p.write_text(f"# {name}\n\n{body}\n")


def _mod_bild(mods, mod, name, data=PNG):
    p = mods / mod / "frontend/help/de/bilder" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def test_b1_kern_bild_wird_kopiert_und_nur_referenzierte(repos):
    core, mods, wiki = repos
    _core_article(core, "buddy", "Text\n\n![Der Buddy](bilder/buddy-start.png)\n")
    _core_bild(core, "buddy-start.png")
    _core_bild(core, "nicht-benutzt.png")
    written, gaps, problems = build.build(core, mods, wiki)
    assert problems == [] and (wiki / "bilder" / "buddy-start.png").read_bytes() == PNG
    assert not (wiki / "bilder" / "nicht-benutzt.png").exists()                      # nicht referenziert → nicht kopiert
    assert "![Der Buddy](bilder/buddy-start.png)" in (wiki / "Buddy.md").read_text()
    assert not any("Bild" in g for g in gaps)


def test_b1_modul_bild_liegt_unter_bilder_modulname(repos):
    core, mods, wiki = repos
    _mod_article(mods, "haushaltsbuch", "![Buchungen](bilder/buchungen.png)")
    _mod_bild(mods, "haushaltsbuch", "buchungen.png")
    _core_article(core, "buddy", "![Gleicher Name](bilder/buchungen.png)")
    _core_bild(core, "buchungen.png", PNG + b"kern")
    build.build(core, mods, wiki)
    assert "![Buchungen](bilder/haushaltsbuch/buchungen.png)" in (wiki / "Haushaltsbuch.md").read_text()
    assert (wiki / "bilder/haushaltsbuch/buchungen.png").read_bytes() == PNG
    assert (wiki / "bilder/buchungen.png").read_bytes() == PNG + b"kern"             # kein Zusammenstoß Kern ↔ Modul


def test_b1_fehlendes_bild_ist_luecke_und_bau_laeuft(repos):
    core, mods, wiki = repos
    _core_article(core, "buddy", "![Fehlt](bilder/gibt-es-nicht.png)")
    written, gaps, problems = build.build(core, mods, wiki)
    assert "Buddy" in written and problems == []
    assert any(g.startswith("Buddy:") and "gibt-es-nicht.png" in g for g in gaps)
    assert "bilder/gibt-es-nicht.png" not in (wiki / "Buddy.md").read_text()          # keine kaputte Referenz im Wiki
    assert "Fehlt" in (wiki / "Buddy.md").read_text()                                 # Alt-Text bleibt


@pytest.mark.parametrize("ref", ["bilder/../../geheim.png", "bilder/a/b.png", "/etc/passwd.png", "bilder/x.svg",
                                 "http://example.org/x.png", "bilder/.versteckt.png"])
def test_b1_unsichere_pfade_werden_nie_kopiert(repos, ref):
    core, mods, wiki = repos
    (core / "frontend/src/i18n/help/geheim.png").write_bytes(PNG)
    _core_article(core, "buddy", f"![x]({ref})")
    build.build(core, mods, wiki)
    assert not (wiki / "bilder").exists() or list((wiki / "bilder").rglob("*.*")) == []
    assert not (wiki.parent / "geheim.png").exists()


def test_b1_altes_bild_verschwindet_beim_neubau(repos):
    core, mods, wiki = repos
    _core_article(core, "buddy", "![a](bilder/a.png)")
    _core_bild(core, "a.png")
    build.build(core, mods, wiki)
    assert (wiki / "bilder/a.png").exists()
    _core_article(core, "buddy", "kein Bild mehr")
    build.build(core, mods, wiki)
    assert not (wiki / "bilder/a.png").exists()


def test_b1_luecke_steht_im_protokoll(repos, capsys):
    core, mods, wiki = repos
    _core_article(core, "buddy", "![Fehlt](bilder/weg.png)")
    assert build.main(["x", str(core), str(mods), str(wiki)]) == 0
    assert "LÜCKE: Buddy: Bild" in capsys.readouterr().out


def test_b2_pdf_bettet_bilder_als_data_url_ein(repos):
    core, mods, wiki = repos
    _core_article(core, "buddy", "Text\n\n![Der Buddy](bilder/buddy-start.png)\n")
    _core_bild(core, "buddy-start.png")
    _mod_article(mods, "haushaltsbuch", "![Buchungen](bilder/buchungen.png)")
    _mod_bild(mods, "haushaltsbuch", "buchungen.png")
    build.build(core, mods, wiki)
    doc = pdf_html.document(wiki, lambda md: f"<p>{md}</p>", "23.11.2026")
    import base64
    b64 = base64.b64encode(PNG).decode()
    assert doc.count(f'src="data:image/png;base64,{b64}"') == 2
    assert 'alt="Der Buddy"' in doc and 'alt="Buchungen"' in doc
    assert 'src="bilder/' not in doc and "](bilder/" not in doc


def test_b2_data_url_wird_erst_nach_dem_rendern_eingesetzt(repos):
    """Der echte Renderer (GitHub-API) filtert data:-URLs – deshalb erst nach dem Rendern einsetzen."""
    core, mods, wiki = repos
    _core_article(core, "buddy", "![Der Buddy](bilder/buddy-start.png)")
    _core_bild(core, "buddy-start.png")
    build.build(core, mods, wiki)
    seen = []

    def render(md):
        seen.append(md)
        return f"<p>{md}</p>".replace("data:", "gefiltert:")

    doc = pdf_html.document(wiki, render, "23.11.2026")
    assert all("data:image" not in m for m in seen)                                   # Renderer bekommt nie die Bilddaten
    assert 'src="data:image/png;base64,' in doc


def test_b2_fehlende_bilddatei_wird_alt_text(repos):
    core, mods, wiki = repos
    _core_article(core, "buddy", "kein Bild")
    build.build(core, mods, wiki)
    (wiki / "Buddy.md").write_text((wiki / "Buddy.md").read_text() + "\n![Weg](bilder/weg.png)\n")
    doc = pdf_html.document(wiki, lambda md: f"<p>{md}</p>", "23.11.2026")
    assert "weg.png" not in doc and "Weg" in doc


# --- Review #811: nur echte Bilder ins öffentliche Wiki --------------------------------------------------------------

def _bild_repo(repos, name: str, data: bytes | None = None, link_to: Path | None = None):
    core, mods, wiki = repos
    d = core / "frontend/src/i18n/help/de/bilder"
    d.mkdir(parents=True, exist_ok=True)
    if link_to is not None:
        (d / name).symlink_to(link_to)
    else:
        (d / name).write_bytes(data or b"")
    art = core / "frontend/src/i18n/help/de/buddy.md"
    art.write_text(art.read_text() + f"\n![Bild](bilder/{name})\n")
    return core, mods, wiki


WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 24


def test_symlink_im_bilderordner_wird_nicht_kopiert(repos, tmp_path):
    geheim = tmp_path / "geheim.txt"
    geheim.write_text("Server 192.168.1.5")
    core, mods, wiki = _bild_repo(repos, "link.png", link_to=geheim)
    written, gaps, problems = build.build(core, mods, wiki)
    assert not (wiki / "bilder" / "link.png").exists()
    assert any("link.png" in g for g in gaps)


def test_umbenannte_nicht_bilddatei_wird_nicht_kopiert(repos):
    core, mods, wiki = _bild_repo(repos, "falsch.webp", data=b"kein Bild, nur Text mit 10.0.0.1")
    _, gaps, _ = build.build(core, mods, wiki)
    assert not (wiki / "bilder" / "falsch.webp").exists()
    assert any("falsch.webp" in g for g in gaps)


def test_echtes_webp_wird_kopiert_und_zu_grosses_gemeldet(repos):
    core, mods, wiki = _bild_repo(repos, "ok.webp", data=WEBP)
    build.build(core, mods, wiki)
    assert (wiki / "bilder" / "ok.webp").read_bytes() == WEBP
    core, mods, wiki = _bild_repo(repos, "riesig.webp", data=WEBP + b"\x00" * (301 * 1024))
    _, gaps, _ = build.build(core, mods, wiki)
    assert not (wiki / "bilder" / "riesig.webp").exists()
    assert any("riesig.webp" in g and "groß" in g for g in gaps)


def test_pdf_mime_typ_fest_nach_endung(tmp_path):
    (tmp_path / "bilder").mkdir()
    (tmp_path / "bilder" / "a.webp").write_bytes(WEBP)
    md, tags = pdf_html.hide_images("![A](bilder/a.webp)", tmp_path)
    assert "data:image/webp;base64," in next(iter(tags.values()))


def test_verlinkter_bilderordner_wird_nicht_genutzt(repos, tmp_path):
    """Review #811 (kann): Ist ganz bilder/ ein Symlink, kämen sonst echte Bilder von außerhalb ins Wiki."""
    core, mods, wiki = repos
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    (fremd / "x.webp").write_bytes(WEBP)
    (core / "frontend/src/i18n/help/de/bilder").symlink_to(fremd)
    art = core / "frontend/src/i18n/help/de/buddy.md"
    art.write_text(art.read_text() + "\n![X](bilder/x.webp)\n")
    _, gaps, _ = build.build(core, mods, wiki)
    assert not (wiki / "bilder" / "x.webp").exists()
    assert any("x.webp" in g for g in gaps)
