"""G3: Hybrid-Suche (Wort + Bedeutung, RRF) in datamining_search (docs/specs/datamining-gesamtindex.md §3.3 Punkt 3)."""
from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest

from hydrahive.db import _mirror_hybrid as hy
from hydrahive.db import _mirror_search as ms
from hydrahive.db._mirror_scope import Scope


def _row(key, **kw):
    return {"id": f"ev-{key}", "doc_key": key, "session_id": "s", "snippet": key, **kw}


# ── G2: RRF ───────────────────────────────────────────────────────────────────

def test_rrf_summe_mit_k60_und_reihenfolge():
    word = [_row("a", rank=0.9), _row("b", rank=0.5), _row("c", rank=0.1)]
    sem = [_row("c", similarity=0.8), _row("a", similarity=0.7), _row("d", similarity=0.6)]
    out = hy.fuse(word, sem, limit=10)
    assert [r["doc_key"] for r in out] == ["a", "c", "b", "d"]
    assert out[0]["rank"] == round(1 / 61 + 1 / 62, 6)       # a: Wort 1, Bedeutung 2
    assert out[1]["rank"] == round(1 / 63 + 1 / 61, 6)       # c: Wort 3, Bedeutung 1
    assert hy.RRF_K == 60


def test_treffer_aus_nur_einer_liste_bleiben_mit_herkunft():
    out = hy.fuse([_row("a", rank=0.9)], [_row("d", similarity=0.6)], limit=10)
    by = {r["doc_key"]: r for r in out}
    assert set(by) == {"a", "d"}
    assert by["a"]["match"] == ["word"] and by["d"]["match"] == ["semantic"]
    assert by["a"]["word_rank"] == 0.9 and by["d"]["similarity"] == 0.6


def test_beide_listen_herkunft_und_wortzeile_gewinnt_ausschnitt():
    out = hy.fuse([_row("a", rank=0.9, snippet="wort")], [_row("a", similarity=0.7, snippet="bedeutung")], limit=5)
    assert len(out) == 1 and out[0]["match"] == ["word", "semantic"] and out[0]["snippet"] == "wort"


def test_gleichstand_stabil_wort_vor_bedeutung_dann_schluessel():
    # x: Wort 1, y: Bedeutung 1 → gleiche Summe; Wort-Liste zuerst. Zweimal gleich.
    for _ in range(2):
        out = hy.fuse([_row("y2", rank=1), _row("x", rank=1)][1:], [_row("y", similarity=1)], limit=5)
        assert [r["doc_key"] for r in out] == ["x", "y"]
    out = hy.fuse([], [_row("b", similarity=1), _row("a", similarity=1)], limit=5)
    assert [r["doc_key"] for r in out] == ["b", "a"]


def test_mehrere_stuecke_eines_dokuments_zaehlen_einmal_bester_rang():
    sem = [_row("r:t1", id="t1:0", similarity=0.9), _row("r:t1", id="t1:1", similarity=0.8), _row("z", similarity=0.7)]
    out = hy.fuse([], sem, limit=5)
    assert [r["doc_key"] for r in out] == ["r:t1", "z"]
    assert out[1]["rank"] == round(1 / 62, 6)                 # z rückt auf Rang 2 (Stück 2 zählt nicht)


def test_limit_und_kein_doc_key_im_ergebnis_der_suche():
    out = hy.fuse([_row(str(i), rank=1) for i in range(10)], [], limit=3)
    assert len(out) == 3


# ── G3: Rückfall ──────────────────────────────────────────────────────────────

class _Conn:
    def __init__(self, word=(), sem=()):
        self.word, self.sem, self.calls, self.executed = list(word), list(sem), [], []

    async def fetch(self, sql, *args):
        self.calls.append((sql, args))
        if "embedding <=>" in sql:
            return self.sem
        # doc_key nur, wenn die Abfrage ihn liefert (Hybrid-Wortteil), sonst wie die echte Wortsuche ohne
        return [{**r, "doc_key": r["id"]} if "AS doc_key" in sql else r for r in self.word]

    async def execute(self, sql, *args):
        self.executed.append(sql)

    def transaction(self):
        conn = self

        class _T:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *a):
                return False
        return _T()


class _Pool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        conn = self.conn

        class _A:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *a):
                return False
        return _A()


WORD = [{"id": "e1", "session_id": "s", "snippet": "x", "rank": 0.5}]
SC = Scope(username="till", scope="project", projects=("P1",), max_level="normal")


def _search(conn, **kw):
    with patch.object(ms, "_pool", return_value=_Pool(conn)):
        return asyncio.run(ms.search_events("teddy kuchen", username="till", limit=5, scope=SC, **kw))


def _word_only():
    conn = _Conn(word=WORD)
    return _search(conn), conn


@pytest.mark.parametrize("case", ["kein_modell", "embed_none", "embed_fehler", "timeout", "schalter_aus"])
def test_rueckfall_identisch_zur_wortsuche(case, monkeypatch):
    expected, ref = _word_only()
    monkeypatch.setattr(hy, "EMBED_TIMEOUT_S", 0.05)

    async def slow(*a, **k):
        await asyncio.sleep(1)
        return [0.1]

    async def boom(*a, **k):
        raise RuntimeError("API weg")

    async def none(*a, **k):
        return None
    model = "" if case == "kein_modell" else "m"
    fn = {"timeout": slow, "embed_fehler": boom}.get(case, none)
    if case == "schalter_aus":
        monkeypatch.setenv("DATAMINING_HYBRID", "0")
        fn = slow
    conn = _Conn(word=WORD, sem=[{"id": "zz", "doc_key": "zz", "snippet": "y", "similarity": 0.9}])
    with patch("hydrahive.llm._config.load_config", return_value={"embed_model": model}), \
         patch("hydrahive.llm.embed.aembed", side_effect=fn):
        got = _search(conn, hybrid=True)
    assert got == expected
    assert [c[0] for c in conn.calls] == [c[0] for c in ref.calls]   # dieselbe Wort-Abfrage, keine Vektor-Abfrage


def test_semantik_sql_fehler_faellt_auf_wortsuche_zurueck():
    expected, _ = _word_only()

    class _Bad(_Conn):
        async def fetch(self, sql, *args):
            if "embedding <=>" in sql:
                raise RuntimeError("column embedding does not exist")
            return await super().fetch(sql, *args)

    async def vec(*a, **k):
        return [0.1, 0.2]
    with patch("hydrahive.llm._config.load_config", return_value={"embed_model": "m"}), \
         patch("hydrahive.llm.embed.aembed", side_effect=vec):
        assert _search(_Bad(word=WORD), hybrid=True) == expected


def test_ohne_hybrid_flag_bleibt_oberflaeche_bei_wortsuche():
    async def vec(*a, **k):
        raise AssertionError("Oberfläche darf nicht einbetten")
    expected, _ = _word_only()
    with patch("hydrahive.llm.embed.aembed", side_effect=vec):
        assert _search(_Conn(word=WORD)) == expected


def test_hybrid_aktiv_fusioniert_und_nutzt_iterative_scan(monkeypatch):
    monkeypatch.setenv("DATAMINING_HYBRID", "1")   # Standard ist AUS (Till 06.12.)
    sem = [{"id": "e9", "doc_key": "e9", "session_id": "s", "snippet": "y", "similarity": 0.9}]
    conn = _Conn(word=WORD, sem=sem)

    async def vec(*a, **k):
        return [0.1, 0.2]
    with patch("hydrahive.llm._config.load_config", return_value={"embed_model": "m"}), \
         patch("hydrahive.llm.embed.aembed", side_effect=vec):
        got = _search(conn, hybrid=True)
    assert {r["id"] for r in got} == {"e1", "e9"}
    assert all("doc_key" not in r for r in got)
    assert any("iterative_scan" in s for s in conn.executed)


def test_standard_ist_aus_ohne_umgebungsvariable_nur_wortsuche(monkeypatch):
    """Till 06.12.: Hybrid erst nach Beobachtung einschalten – ohne DATAMINING_HYBRID bleibt alles wie heute."""
    monkeypatch.delenv("DATAMINING_HYBRID", raising=False)
    assert hy.enabled() is False
    expected, _ = _word_only()
    called = []

    async def vec(*a, **k):
        called.append(1)
        return [0.1]
    with patch("hydrahive.llm._config.load_config", return_value={"embed_model": "m"}), \
         patch("hydrahive.llm.embed.aembed", side_effect=vec):
        assert _search(_Conn(word=WORD), hybrid=True) == expected
    assert called == []                    # nicht einmal eingebettet (keine Embed-Kosten im Standard)
    monkeypatch.setenv("DATAMINING_HYBRID", "1")
    assert hy.enabled() is True


# ── G4: Sicht in BEIDEN Teilen ────────────────────────────────────────────────

GROUP = Scope(username="till", scope="project", projects=("P1",), max_level="normal",
              group_users=("anna",), master_agents=("m1",))


@pytest.mark.parametrize("sc,marker,param", [
    (SC, "project_id = ANY", ["P1"]),
    (GROUP, "username = ANY", ["anna"]),
])
def test_sicht_gilt_fuer_wort_und_bedeutungsteil(sc, marker, param, monkeypatch):
    monkeypatch.setenv("DATAMINING_HYBRID", "1")   # Standard ist AUS (Till 06.12.)
    conn = _Conn(word=WORD, sem=[])

    async def vec(*a, **k):
        return [0.1]
    with patch.object(ms, "_pool", return_value=_Pool(conn)), \
         patch("hydrahive.llm._config.load_config", return_value={"embed_model": "m"}), \
         patch("hydrahive.llm.embed.aembed", side_effect=vec):
        asyncio.run(ms.search_events("teddy", username="till", limit=5, scope=sc, hybrid=True))
    word_sql, word_args = next(c for c in conn.calls if "event_docs" in c[0])
    sem_sql, sem_args = next(c for c in conn.calls if "embedding <=>" in c[0])
    for sql, args in ((word_sql, word_args), (sem_sql, sem_args)):
        assert marker in sql, sql
        assert param in [a for a in args if isinstance(a, list)]
    assert "P1" not in sem_sql and "anna" not in sem_sql          # Werte nur als Parameter


def test_stufe_normal_sperrt_sensible_werkzeuge_auch_im_bedeutungsteil():
    from hydrahive.db._mirror_scope import where
    conds, _, _ = where(SC, 3, alias="e")          # $2 = username
    sql = hy.semantic_sql(SC, event_type=None, agent_name=None, username="till", from_date=None, to_date=None,
                          limit=5, dt=ms._dt)[0]
    for c in conds:
        assert c in sql


def test_ohne_nutzer_kein_treffer_im_bedeutungsteil():
    sql, _ = hy.semantic_sql(Scope(username=""), event_type=None, agent_name=None, username=None, from_date=None,
                             to_date=None, limit=5, dt=ms._dt)
    assert "FALSE" in sql
