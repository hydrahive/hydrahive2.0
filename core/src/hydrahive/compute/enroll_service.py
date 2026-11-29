"""Atomic and retry-safe compute-node enrollment orchestration."""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from hydrahive.compute import audit, enrollment, identity
from hydrahive.compute._node_codec import dump_json, row_to_node
from hydrahive.compute.models import ComputeNode
from hydrahive.db._utils import now_iso, uuid7
from hydrahive.db.connection import db

RECOVERY_WINDOW_MINUTES = 10


@dataclass(frozen=True)
class EnrollmentResult:
    node: ComputeNode
    certificate_pem: str
    ca_certificate_pem: str
    certificate_fingerprint: str
    certificate_expires_at: str


def _recovered_result(
    conn: sqlite3.Connection,
    *,
    token_id: str,
    csr_sha256: str,
) -> EnrollmentResult | None:
    row = conn.execute(
        """SELECT r.csr_sha256, r.certificate_pem, r.certificate_expires_at,
                  r.recovery_until, n.*
           FROM compute_enrollment_results r
           JOIN compute_nodes n ON n.node_id = r.node_id
           WHERE r.token_id = ?""",
        (token_id,),
    ).fetchone()
    if row is None:
        return None
    if row["recovery_until"] <= now_iso() or row["csr_sha256"] != csr_sha256:
        raise enrollment.EnrollmentError()
    ca = identity.ensure_compute_ca()
    node = row_to_node(row)
    return EnrollmentResult(
        node=node,
        certificate_pem=row["certificate_pem"],
        ca_certificate_pem=ca.certificate_pem.decode("ascii"),
        certificate_fingerprint=node.certificate_fingerprint or "",
        certificate_expires_at=row["certificate_expires_at"],
    )


def _recover_or_fail(conn: sqlite3.Connection, *, token_id: str, csr_sha256: str) -> EnrollmentResult:
    recovered = _recovered_result(conn, token_id=token_id, csr_sha256=csr_sha256)
    if recovered is None:
        raise enrollment.EnrollmentError()
    return recovered


def enroll_node(
    *,
    token: str,
    csr_pem: str,
    protocol_version: int,
    agent_version: str,
    capabilities: dict[str, object],
    resources: dict[str, object],
) -> EnrollmentResult:
    digest = enrollment.token_digest(token)
    csr_bytes = csr_pem.encode("utf-8")
    csr_sha256 = hashlib.sha256(csr_bytes).hexdigest()
    with db() as conn:
        state = enrollment.lookup_token(conn, digest, now=now_iso())
        if state.consumed:
            return _recover_or_fail(conn, token_id=state.token_id, csr_sha256=csr_sha256)
        requested_name = state.requested_name

    if protocol_version != 1:
        raise enrollment.EnrollmentError()
    if not agent_version or len(agent_version) > 64 or not agent_version.isprintable():
        raise enrollment.EnrollmentError()
    capabilities_json = dump_json(capabilities, "capabilities")
    resources_json = dump_json(resources, "resources")
    node_id = uuid7()
    issued = identity.issue_node_certificate(
        csr_bytes,
        node_id=node_id,
        expected_common_name=requested_name,
    )

    with db(immediate=True) as conn:
        timestamp = now_iso()
        state = enrollment.lookup_token(conn, digest, now=timestamp)
        if state.consumed:
            return _recover_or_fail(conn, token_id=state.token_id, csr_sha256=csr_sha256)
        enrollment.mark_consumed(conn, state.token_id, now=timestamp)
        recovery_until = (
            (datetime.now(UTC) + timedelta(minutes=RECOVERY_WINDOW_MINUTES)).isoformat().replace("+00:00", "Z")
        )
        conn.execute(
            """INSERT INTO compute_nodes (
                   node_id, name, kind, status, certificate_fingerprint,
                   protocol_version, agent_version, capabilities_json,
                   resources_json, labels_json, created_at, updated_at
               ) VALUES (?, ?, 'agent', 'pending', ?, ?, ?, ?, ?, '{}', ?, ?)""",
            (
                node_id,
                requested_name,
                issued.fingerprint,
                protocol_version,
                agent_version,
                capabilities_json,
                resources_json,
                timestamp,
                timestamp,
            ),
        )
        conn.execute(
            """INSERT INTO compute_enrollment_results
                   (token_id, csr_sha256, node_id, certificate_pem,
                    certificate_expires_at, recovery_until, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                state.token_id,
                csr_sha256,
                node_id,
                issued.certificate_pem.decode("ascii"),
                issued.expires_at,
                recovery_until,
                timestamp,
            ),
        )
        audit.record_in_connection(
            conn,
            actor=f"enrollment:{state.token_id}",
            action="node.enrolled",
            node_id=node_id,
            details={"agent_version": agent_version, "protocol_version": protocol_version},
        )
        node = row_to_node(conn.execute("SELECT * FROM compute_nodes WHERE node_id = ?", (node_id,)).fetchone())
    return EnrollmentResult(
        node=node,
        certificate_pem=issued.certificate_pem.decode("ascii"),
        ca_certificate_pem=issued.ca_certificate_pem.decode("ascii"),
        certificate_fingerprint=issued.fingerprint,
        certificate_expires_at=issued.expires_at,
    )
