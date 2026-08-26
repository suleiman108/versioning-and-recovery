import shutil
from datetime import datetime, timezone
from pathlib import Path

from project_foundation.database import (
    PROJECT_ROOT,
    get_connection,
)

from project_foundation.integrity import (
    calculate_sha256,
)

from project_foundation.audit import (
    write_audit_event,
)


STORAGE_DIR = PROJECT_ROOT / "storage"
CURRENT_DIR = STORAGE_DIR / "current"
VERSIONS_DIR = STORAGE_DIR / "versions"
BACKUPS_DIR = STORAGE_DIR / "backups"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def initialize_storage():
    """
    Create the storage directories if they do not exist.
    """

    CURRENT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    VERSIONS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    BACKUPS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


def get_next_version_number(
    item_id: int,
) -> int:

    with get_connection() as conn:

        row = conn.execute(
            """
            SELECT MAX(version_number)
            AS latest_version
            FROM versions
            WHERE item_id = ?
            """,
            (item_id,),
        ).fetchone()

    latest = row["latest_version"]

    if latest is None:
        return 1

    return latest + 1


def create_version(
    item_id: int,
    source_file: str | Path,
    created_by: str = "system",
):
    """
    Store an immutable version of a file.
    """

    initialize_storage()

    source = Path(source_file).resolve()

    if not source.exists():
        raise FileNotFoundError(
            f"Source file does not exist: {source}"
        )

    if not source.is_file():
        raise ValueError(
            "Source must be a file."
        )

    version_number = get_next_version_number(
        item_id
    )

    # Example:
    # storage/versions/item_1/v001/

    item_directory = (
        VERSIONS_DIR
        / f"item_{item_id}"
    )

    version_directory = (
        item_directory
        / f"v{version_number:03d}"
    )

    version_directory.mkdir(
        parents=True,
        exist_ok=False,
    )

    destination = (
        version_directory
        / source.name
    )

    # Preserve file metadata where possible.
    shutil.copy2(
        source,
        destination,
    )

    file_hash = calculate_sha256(
        destination
    )

    created_at = utc_now()

    with get_connection() as conn:

        cursor = conn.execute(
            """
            INSERT INTO versions (
                item_id,
                original_filename,
                stored_path,
                version_number,
                sha256,
                created_at,
                created_by,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item_id,
                source.name,
                str(destination),
                version_number,
                file_hash,
                created_at,
                created_by,
                "approved",
            ),
        )

        conn.commit()

        version_id = cursor.lastrowid

    write_audit_event(
        event_type="VERSION_CREATED",
        actor=created_by,
        item_id=item_id,
        version_id=version_id,
        details=(
            f"Created version "
            f"v{version_number:03d}"
        ),
    )

    return {
        "version_id": version_id,
        "item_id": item_id,
        "version_number": version_number,
        "filename": source.name,
        "stored_path": str(destination),
        "sha256": file_hash,
        "created_at": created_at,
    }


def list_versions(
    item_id: int,
):

    with get_connection() as conn:

        rows = conn.execute(
            """
            SELECT *
            FROM versions
            WHERE item_id = ?
            ORDER BY version_number DESC
            """,
            (item_id,),
        ).fetchall()

    return [
        dict(row)
        for row in rows
    ]


def get_version(
    version_id: int,
):

    with get_connection() as conn:

        row = conn.execute(
            """
            SELECT *
            FROM versions
            WHERE id = ?
            """,
            (version_id,),
        ).fetchone()

    if row is None:
        return None

    return dict(row)