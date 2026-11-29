-- Browser-Erweiterung (E1): Kopplungs-Codes (einmalig, befristet) und Browser-Schlüssel (hhb_, eigener Typ).
-- Code und Schlüssel liegen nur als HMAC-Digest in der Datenbank, nie im Klartext.
-- user_id ist die feste Nutzer-ID; username wird beim Koppeln mitgespeichert, damit eine Umbenennung
-- (oder ein neu angelegter Namensvetter) den Schlüssel ungültig macht.
CREATE TABLE IF NOT EXISTS browser_pairing_codes (
    code_id      TEXT PRIMARY KEY,
    code_hmac    TEXT NOT NULL UNIQUE,
    user_id      TEXT NOT NULL,
    expires_at   TEXT NOT NULL,
    consumed_at  TEXT,
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS browser_keys (
    key_id        TEXT PRIMARY KEY,
    user_id       TEXT NOT NULL,
    username      TEXT NOT NULL,
    device_name   TEXT NOT NULL,
    key_hmac      TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    last_seen_at  TEXT,
    revoked_at    TEXT
);

CREATE INDEX IF NOT EXISTS idx_browser_keys_user ON browser_keys(user_id);
