import shutil
from datetime import datetime, timezone
from pathlib import Path

from project_foundation.database import (
    get_connection,
)

from project_foundation.version_manager import (
    BACKUPS_DIR,
    get_version,
    initialize_storage,
)

from project_foundation.integrity import (
    calculate_sha256,
    verify_integrity,
)

from project_foundation.audit import (
    write_audit_event,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------
# REQUEST RESTORE
# ---------------------------------------------------------

def request_restore(
    version_id: int,
    requested_by: str,
    reason: str = "",
):
    """
    Request restoration of an older version.

    This DOES NOT restore the file.
    """

    version = get_version(version_id)

    if version is None:
        raise ValueError(
            "Version does not exist."
        )

    requested_at = utc_now()

    with get_connection() as conn:

        cursor = conn.execute(
            """
            INSERT INTO restore_requests (
                item_id,
                version_id,
                requested_by,
                requested_at,
                status,
                reason
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                version["item_id"],
                version_id,
                requested_by,
                requested_at,
                "pending",
                reason,
            ),
        )

        conn.commit()

        request_id = cursor.lastrowid

    write_audit_event(
        event_type="RESTORE_REQUESTED",
        actor=requested_by,
        item_id=version["item_id"],
        version_id=version_id,
        restore_request_id=request_id,
        details=reason,
    )

    return request_id


# ---------------------------------------------------------
# APPROVE RESTORE
# ---------------------------------------------------------

def approve_restore(
    request_id: int,
    approved_by: str,
):
    """
    Admin/supervisor approval step.
    """

    approved_at = utc_now()

    with get_connection() as conn:

        request = conn.execute(
            """
            SELECT *
            FROM restore_requests
            WHERE id = ?
            """,
            (request_id,),
        ).fetchone()

        if request is None:
            raise ValueError(
                "Restore request does not exist."
            )

        if request["status"] != "pending":
            raise ValueError(
                "Restore request is not pending."
            )

        conn.execute(
            """
            UPDATE restore_requests
            SET status = 'approved',
                approved_by = ?,
                approved_at = ?
            WHERE id = ?
            """,
            (
                approved_by,
                approved_at,
                request_id,
            ),
        )

        conn.commit()

    write_audit_event(
        event_type="RESTORE_APPROVED",
        actor=approved_by,
        item_id=request["item_id"],
        version_id=request["version_id"],
        restore_request_id=request_id,
        details="Restore request approved.",
    )

    return True


# ---------------------------------------------------------
# GET RESTORE REQUEST
# ---------------------------------------------------------

def get_restore_request(
    request_id: int,
):

    with get_connection() as conn:

        row = conn.execute(
            """
            SELECT *
            FROM restore_requests
            WHERE id = ?
            """,
            (request_id,),
        ).fetchone()

    if row is None:
        return None

    return dict(row)


# ---------------------------------------------------------
# PERFORM RESTORE
# ---------------------------------------------------------

def restore_version(
    request_id: int,
    current_file: str | Path,
    actor: str,
):
    """
    Restore an approved previous version.

    Workflow:

    1. Check approval
    2. Verify stored version integrity
    3. Backup current file
    4. Restore selected version
    5. Verify restored SHA-256
    6. Write audit trail
    """

    initialize_storage()

    request = get_restore_request(
        request_id
    )

    if request is None:
        raise ValueError(
            "Restore request does not exist."
        )

    # Critical security check
    if request["status"] != "approved":
        raise PermissionError(
            "Restore has not been approved."
        )

    version = get_version(
        request["version_id"]
    )

    if version is None:
        raise ValueError(
            "Requested version does not exist."
        )

    stored_version = Path(
        version["stored_path"]
    )

    if not stored_version.exists():
        raise FileNotFoundError(
            "Stored version file is missing."
        )

    # -----------------------------------------------------
    # VERIFY STORED VERSION BEFORE RESTORING IT
    # -----------------------------------------------------

    if not verify_integrity(
        stored_version,
        version["sha256"],
    ):

        write_audit_event(
            event_type="INTEGRITY_FAILED",
            actor=actor,
            item_id=version["item_id"],
            version_id=version["id"],
            restore_request_id=request_id,
            details=(
                "Stored version failed "
                "SHA-256 verification."
            ),
        )

        raise ValueError(
            "Stored version failed integrity verification."
        )

    current = Path(current_file).resolve()

    current.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # -----------------------------------------------------
    # BACKUP CURRENT FILE
    # -----------------------------------------------------

    backup_path = None

    if current.exists():

        timestamp = datetime.now(
            timezone.utc
        ).strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        item_backup_dir = (
            BACKUPS_DIR
            / f"item_{version['item_id']}"
        )

        item_backup_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        backup_path = (
            item_backup_dir
            / f"{timestamp}_{current.name}"
        )

        shutil.copy2(
            current,
            backup_path,
        )

        backup_hash = calculate_sha256(
            backup_path
        )

        write_audit_event(
            event_type="BACKUP_CREATED",
            actor=actor,
            item_id=version["item_id"],
            version_id=version["id"],
            restore_request_id=request_id,
            details=(
                f"Backup: {backup_path}; "
                f"SHA256: {backup_hash}"
            ),
        )

    # -----------------------------------------------------
    # RESTORE VERSION
    # -----------------------------------------------------

    shutil.copy2(
        stored_version,
        current,
    )

    # -----------------------------------------------------
    # VERIFY RESTORED FILE
    # -----------------------------------------------------

    restored_hash = calculate_sha256(
        current
    )

    if restored_hash != version["sha256"]:

        write_audit_event(
            event_type="INTEGRITY_FAILED",
            actor=actor,
            item_id=version["item_id"],
            version_id=version["id"],
            restore_request_id=request_id,
            details=(
                "Restored file hash does not "
                "match stored version hash."
            ),
        )

        raise ValueError(
            "Restore integrity verification failed."
        )

    # -----------------------------------------------------
    # MARK REQUEST COMPLETED
    # -----------------------------------------------------

    with get_connection() as conn:

        conn.execute(
            """
            UPDATE restore_requests
            SET status = 'completed'
            WHERE id = ?
            """,
            (request_id,),
        )

        conn.commit()

    write_audit_event(
        event_type="RESTORE_COMPLETED",
        actor=actor,
        item_id=version["item_id"],
        version_id=version["id"],
        restore_request_id=request_id,
        details=(
            f"Restored v"
            f"{version['version_number']:03d}; "
            f"SHA256 verified."
        ),
    )

    return {
        "status": "restored",
        "request_id": request_id,
        "version_number": version[
            "version_number"
        ],
        "restored_file": str(current),
        "backup_file": (
            str(backup_path)
            if backup_path
            else None
        ),
        "sha256": restored_hash,
        "integrity_verified": True,
    }