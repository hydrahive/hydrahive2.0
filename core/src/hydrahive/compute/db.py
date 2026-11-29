"""Parameterized read access for the compute-node registry.

Nodes entstehen nur über ``enroll_service.enroll_node``; Statuswechsel liegen in
``_node_status`` (hier re-exportiert). Direktes Anlegen/Ändern/Löschen gibt es nur
noch als Test-Helfer (``core/tests/_compute_nodes.py``).
"""

from __future__ import annotations

from hydrahive.compute._node_codec import row_to_node
from hydrahive.compute._node_status import approve_node, revoke_node, transition_node_status
from hydrahive.compute.models import ComputeNode
from hydrahive.db.connection import db

LOCAL_NODE_ID = "local"


def get_node(node_id: str) -> ComputeNode | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM compute_nodes WHERE node_id = ?", (node_id,)).fetchone()
    return row_to_node(row) if row else None


def list_nodes() -> list[ComputeNode]:
    with db() as conn:
        rows = conn.execute(
            """SELECT * FROM compute_nodes
               ORDER BY CASE WHEN node_id = ? THEN 0 ELSE 1 END, name, node_id""",
            (LOCAL_NODE_ID,),
        ).fetchall()
    return [row_to_node(row) for row in rows]
