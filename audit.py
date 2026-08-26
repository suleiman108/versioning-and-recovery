import json
from datetime import datetime, timezone
from pathlib import Path

from project_foundation.database import (
    PROJECT_ROOT,
    get_connection,
)


AUDIT_DIR = PROJECT_ROOT / "audit_logs"
AUDIT_FILE = AUDIT_DIR / "audit.jsonl"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_audit_event(
    event_type: str,
    actor: str,
    item_id: int | None = None,
    version_id: int | None = None,
    restore_request_id: int | None = None,
    details: str | None = None,
):
    """
    Store an audit event in SQLite and JSONL.
    """

    timestamp = utc_now()

    event = {
        "event_type": event_type,
        "actor": actor,
        "item_id": item_id,
        "version_id": version_id,
        "restore_request_id": restore_request_id,
        "details": details,
        "created_at": timestamp,
    }

    # -------------------------------
    # SQLite audit trail
    # -------------------------------

    with get_connection() as conn:

        cursor = conn.execute(
            """
            INSERT INTO audit_events (
                event_type,
                item_id,
                version_id,
                restore_request_id,
                actor,
                details,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_type,
                item_id,
                version_id,
                restore_request_id,
                actor,
                details,
                timestamp,
            ),
        )

        conn.commit()

        audit_id = cursor.lastrowid

    # -------------------------------
    # JSONL audit trail
    # -------------------------------

    AUDIT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    event["audit_id"] = audit_id

    with AUDIT_FILE.open(
        "a",
        encoding="utf-8",
    ) as file:

        file.write(
            json.dumps(event)
            + "\n"
        )

    return audit_id


def list_audit_events():
    with get_connection() as conn:

        rows = conn.execute(
            """
            SELECT *
            FROM audit_events
            ORDER BY id DESC
            """
        ).fetchall()

        return [
            dict(row)
            for row in rows
        ]