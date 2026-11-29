from __future__ import annotations

import base64
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from hydrahive.compute import enroll_service, enrollment
from hydrahive.db.connection import init_db
from hydrahive.settings import settings


@pytest.fixture
def enrollment_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    database = tmp_path / "enrollment.db"
    monkeypatch.setattr(settings, "sessions_db", database, raising=False)
    monkeypatch.setattr(settings, "secret_key", "test-secret-with-more-than-thirty-two-bytes", raising=False)
    init_db()
    return database


def _csr(common_name: str = "Node A") -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    return (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)]))
        .sign(key, hashes.SHA256())
        .public_bytes(serialization.Encoding.PEM)
        .decode("ascii")
    )


def _enroll(token: str, csr_pem: str | None = None, **overrides: object) -> enroll_service.EnrollmentResult:
    """Einziger Produktpfad für Token-Prüfung und -Verbrauch (Welle 3b)."""
    arguments: dict[str, object] = {
        "token": token,
        "csr_pem": csr_pem if csr_pem is not None else _csr(),
        "protocol_version": 1,
        "agent_version": "1.0.0",
        "capabilities": {},
        "resources": {},
    }
    arguments.update(overrides)
    return enroll_service.enroll_node(**arguments)  # type: ignore[arg-type]


def _token_state(database: Path, token_id: str) -> tuple[str | None, str | None]:
    with sqlite3.connect(database) as conn:
        consumed_at = conn.execute(
            "SELECT consumed_at FROM compute_enrollment_tokens WHERE token_id = ?", (token_id,)
        ).fetchone()[0]
        result_token = conn.execute(
            "SELECT token_id FROM compute_enrollment_results WHERE token_id = ?", (token_id,)
        ).fetchone()
    return consumed_at, (result_token[0] if result_token else None)


def _decode_token(token: str) -> bytes:
    return base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))


def test_enrollment_token_has_256_bits_and_only_hmac_is_stored(enrollment_db: Path) -> None:
    created = enrollment.create_token(requested_name="Node A", created_by="admin", ttl_seconds=600)

    assert len(_decode_token(created.token)) == 32
    with sqlite3.connect(enrollment_db) as conn:
        row = conn.execute(
            "SELECT token_hmac, requested_name, consumed_at FROM compute_enrollment_tokens WHERE token_id = ?",
            (created.token_id,),
        ).fetchone()
    assert row is not None
    assert row[0] != created.token
    assert len(row[0]) == 64
    assert row[1:] == ("Node A", None)


def test_enrollment_token_is_consumed_exactly_once(enrollment_db: Path) -> None:
    created = enrollment.create_token(requested_name="Node A", created_by="admin", ttl_seconds=600)

    consumed = _enroll(created.token)
    consumed_at, consumed_token_id = _token_state(enrollment_db, created.token_id)
    assert consumed_at is not None
    assert consumed_token_id == created.token_id
    assert consumed.node.name == "Node A"

    with pytest.raises(enrollment.EnrollmentError) as reused:
        _enroll(created.token)
    assert reused.value.code == "enrollment_invalid"


def test_wrong_and_expired_tokens_return_same_generic_error(enrollment_db: Path) -> None:
    created = enrollment.create_token(requested_name="Node A", created_by="admin", ttl_seconds=60)
    expired_at = (datetime.now(UTC) - timedelta(seconds=1)).isoformat().replace("+00:00", "Z")
    with sqlite3.connect(enrollment_db) as conn:
        conn.execute(
            "UPDATE compute_enrollment_tokens SET expires_at = ? WHERE token_id = ?",
            (expired_at, created.token_id),
        )
        conn.commit()

    errors: list[str] = []
    for token in (created.token, "x" * 43):
        with pytest.raises(enrollment.EnrollmentError) as exc_info:
            _enroll(token)
        errors.append(exc_info.value.code)
    assert errors == ["enrollment_invalid", "enrollment_invalid"]
    assert _token_state(enrollment_db, created.token_id) == (None, None)


@pytest.mark.parametrize("ttl", [0, 3601])
def test_enrollment_token_ttl_is_bounded(enrollment_db: Path, ttl: int) -> None:
    with pytest.raises(ValueError, match="ttl"):
        enrollment.create_token(requested_name="Node A", created_by="admin", ttl_seconds=ttl)


def test_retry_with_same_csr_recovers_same_node_and_certificate(enrollment_db: Path) -> None:
    created = enrollment.create_token(requested_name="Node A", created_by="admin", ttl_seconds=600)
    csr_pem = _csr()

    first = _enroll(created.token, csr_pem)
    retried = _enroll(created.token, csr_pem)

    assert retried.node.node_id == first.node.node_id
    assert retried.certificate_pem == first.certificate_pem
    assert retried.certificate_fingerprint == first.certificate_fingerprint
    with sqlite3.connect(enrollment_db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM compute_nodes WHERE name = 'Node A'").fetchone()[0] == 1


def test_recovery_is_refused_after_recovery_window(enrollment_db: Path) -> None:
    created = enrollment.create_token(requested_name="Node A", created_by="admin", ttl_seconds=600)
    csr_pem = _csr()
    _enroll(created.token, csr_pem)
    past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat().replace("+00:00", "Z")
    with sqlite3.connect(enrollment_db) as conn:
        conn.execute("UPDATE compute_enrollment_results SET recovery_until = ?", (past,))
        conn.commit()

    with pytest.raises(enrollment.EnrollmentError) as exc_info:
        _enroll(created.token, csr_pem)
    assert exc_info.value.code == "enrollment_invalid"


@pytest.mark.parametrize(
    "overrides",
    [{"protocol_version": 2}, {"protocol_version": 0}, {"agent_version": ""}, {"agent_version": "v" * 65}],
)
def test_protocol_and_agent_version_are_checked_without_consuming_token(
    enrollment_db: Path,
    overrides: dict[str, object],
) -> None:
    created = enrollment.create_token(requested_name="Node A", created_by="admin", ttl_seconds=600)

    with pytest.raises(enrollment.EnrollmentError) as exc_info:
        _enroll(created.token, **overrides)
    assert exc_info.value.code == "enrollment_invalid"
    assert _token_state(enrollment_db, created.token_id) == (None, None)

    assert _enroll(created.token).node.name == "Node A"


def test_token_expiring_between_checks_is_not_consumed(
    enrollment_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created = enrollment.create_token(requested_name="Node A", created_by="admin", ttl_seconds=600)
    original_issue = enroll_service.identity.issue_node_certificate

    def issue_then_expire(*args, **kwargs):
        issued = original_issue(*args, **kwargs)
        past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat().replace("+00:00", "Z")
        with sqlite3.connect(enrollment_db) as conn:
            conn.execute("UPDATE compute_enrollment_tokens SET expires_at = ?", (past,))
            conn.commit()
        return issued

    monkeypatch.setattr(enroll_service.identity, "issue_node_certificate", issue_then_expire)

    with pytest.raises(enrollment.EnrollmentError):
        _enroll(created.token)
    assert _token_state(enrollment_db, created.token_id) == (None, None)
