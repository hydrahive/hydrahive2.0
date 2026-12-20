"""Text fürs Embedding auf das Token-Limit kürzen (Task 36caf245).

Vorher wurde nach Zeichen gekürzt (24.000, Annahme „~6000 Tokens“). Gemessen 09.10.2026: ein tool_call mit
24.000 Zeichen = 9.644 Tokens > 8.192 (Limit text-embedding-3-small) → OpenAI lehnte das ganze 32er-Paket ab,
der Nachtrag hing dauerhaft. Jetzt: nach Tokens kürzen (cl100k_base, Tokenizer der OpenAI-Embedding-Modelle).
"""
from __future__ import annotations

import logging
from functools import lru_cache

logger = logging.getLogger(__name__)

MAX_TOKENS = 8000            # Puffer unter 8.192
FALLBACK_CHARS = 12_000      # ohne Tokenizer: 24.000 Zeichen waren schon zu viel → halbiert (≥ 1,5 Zeichen/Token)


@lru_cache(maxsize=1)
def _encoder():
    try:
        import tiktoken
        return tiktoken.get_encoding("cl100k_base")
    except Exception as e:  # noqa: BLE001 — Tokenizer fehlt/offline: vorsichtig nach Zeichen kürzen
        logger.warning("Tokenizer nicht verfügbar (%s) – kürze Embedding-Texte nach Zeichen", e)
        return None


def clip_for_embedding(text: str, max_tokens: int = MAX_TOKENS) -> str:
    """Höchstens ``max_tokens`` Tokens. Kurze Texte (≤ max_tokens Bytes) gehen ohne Zählen durch.

    Bytes statt Zeichen: ein Token deckt mindestens ein Byte, aber ein Zeichen kann mehrere Tokens kosten (Emoji,
    CJK) – ``len(text) <= max_tokens`` ließ solche Texte ungekürzt durch."""
    if not text or len(text.encode("utf-8")) <= max_tokens:
        return text
    enc = _encoder()
    if enc is None:
        return text[:FALLBACK_CHARS]
    toks = enc.encode(text, disallowed_special=())
    if len(toks) <= max_tokens:
        return text
    return enc.decode(toks[:max_tokens])


TAIL_TOKENS = 2000           # Fenstergröße für alles hinter dem Kopf (kleiner = treffsicherer als ein 8000er-Vektor)
TAIL_OVERLAP = 200           # Überlappung zum Vorgänger, damit ein Gedanke an der Grenze nicht zerreißt
FALLBACK_TAIL_CHARS = 6000   # ohne Tokenizer (≥ 1,5 Zeichen/Token → ≤ 4000 Tokens)
FALLBACK_TAIL_OVERLAP = 600


def split_tail(text: str, max_tokens: int = MAX_TOKENS) -> list[str]:
    """Alles, was ``clip_for_embedding`` abschneidet, als überlappende Fenster – ``[]`` wenn nichts fehlt.

    Kopf (``clip_for_embedding``) + diese Fenster decken den Text lückenlos ab; das erste Fenster beginnt
    ``TAIL_OVERLAP`` Tokens vor dem Ende des Kopfes. Die Daten selbst bleiben unverändert, nur der Vektor-Index
    bekommt zusätzliche Einträge (Task c7fb2a82)."""
    if not text or len(text.encode("utf-8")) <= max_tokens:
        return []
    enc = _encoder()
    if enc is None:
        return _split_chars(text)
    toks = enc.encode(text, disallowed_special=())
    if len(toks) <= max_tokens:
        return []
    out: list[str] = []
    pos = max_tokens - TAIL_OVERLAP
    while pos < len(toks):
        out.append(enc.decode(toks[pos:pos + TAIL_TOKENS]))
        if pos + TAIL_TOKENS >= len(toks):
            break
        pos += TAIL_TOKENS - TAIL_OVERLAP
    return out


def _split_chars(text: str) -> list[str]:
    if len(text) <= FALLBACK_CHARS:
        return []
    out: list[str] = []
    pos = FALLBACK_CHARS - FALLBACK_TAIL_OVERLAP
    while pos < len(text):
        out.append(text[pos:pos + FALLBACK_TAIL_CHARS])
        if pos + FALLBACK_TAIL_CHARS >= len(text):
            break
        pos += FALLBACK_TAIL_CHARS - FALLBACK_TAIL_OVERLAP
    return out
