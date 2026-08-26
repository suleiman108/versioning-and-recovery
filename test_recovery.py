import sqlite3

import pytest

import project_foundation.database as database
import project_foundation.audit as audit
import project_foundation.version_manager as version_manager

from project_foundation.database import (
    init_db,
    insert_item,
)

from project_foundation.integrity import (
    calculate_sha256,
)

from project_foundation.version_manager import (
    create_version,
)

from project_foundation.recovery import (
    request_restore,
    approve_restore,
    restore_version,
)


@pytest.fixture
def isolated_environment(
    tmp_path,
    monkeypatch,
):

    test_db = tmp_path / "test.db"

    # Make database module use test DB
    monkeypatch.setattr(
        database,
        "DB_PATH",
        test_db,
    )

    # Make audit module use test folders
    audit_dir = tmp_path / "audit_logs"

    monkeypatch.setattr(
        audit,
        "AUDIT_DIR",
        audit_dir,
    )

    monkeypatch.setattr(
        audit,
        "AUDIT_FILE",
        audit_dir / "audit.jsonl",
    )

    # Make version manager use test storage
    storage = tmp_path / "storage"

    monkeypatch.setattr(
        version_manager,
        "STORAGE_DIR",
        storage,
    )

    monkeypatch.setattr(
        version_manager,
        "CURRENT_DIR",
        storage / "current",
    )

    monkeypatch.setattr(
        version_manager,
        "VERSIONS_DIR",
        storage / "versions",
    )

    monkeypatch.setattr(
        version_manager,
        "BACKUPS_DIR",
        storage / "backups",
    )

    # recovery.py imported BACKUPS_DIR directly,
    # so patch that module too.
    import project_foundation.recovery as recovery

    monkeypatch.setattr(
        recovery,
        "BACKUPS_DIR",
        storage / "backups",
    )

    init_db()

    return tmp_path


def test_sha256_changes_when_file_changes(
    isolated_environment,
):

    file = (
        isolated_environment
        / "document.txt"
    )

    file.write_text(
        "Version one",
        encoding="utf-8",
    )

    hash1 = calculate_sha256(file)

    file.write_text(
        "Version two",
        encoding="utf-8",
    )

    hash2 = calculate_sha256(file)

    assert hash1 != hash2


def test_create_multiple_versions(
    isolated_environment,
):

    item_id = insert_item(
        "Test Document",
        "Wednesday recovery test",
    )

    file = (
        isolated_environment
        / "report.txt"
    )

    file.write_text(
        "Version one",
        encoding="utf-8",
    )

    version1 = create_version(
        item_id,
        file,
        "tester",
    )

    file.write_text(
        "Version two",
        encoding="utf-8",
    )

    version2 = create_version(
        item_id,
        file,
        "tester",
    )

    assert (
        version1["version_number"]
        == 1
    )

    assert (
        version2["version_number"]
        == 2
    )

    assert (
        version1["sha256"]
        != version2["sha256"]
    )


def test_restore_requires_approval(
    isolated_environment,
):

    item_id = insert_item(
        "Protected Document"
    )

    file = (
        isolated_environment
        / "protected.txt"
    )

    file.write_text(
        "Original",
        encoding="utf-8",
    )

    version = create_version(
        item_id,
        file,
        "tester",
    )

    file.write_text(
        "Changed",
        encoding="utf-8",
    )

    request_id = request_restore(
        version["version_id"],
        requested_by="tester",
        reason="Recovery test",
    )

    with pytest.raises(
        PermissionError
    ):
        restore_version(
            request_id,
            file,
            actor="tester",
        )


def test_approved_restore_succeeds(
    isolated_environment,
):

    item_id = insert_item(
        "Recovery Document"
    )

    file = (
        isolated_environment
        / "recovery.txt"
    )

    # V1
    file.write_text(
        "ORIGINAL VERSION",
        encoding="utf-8",
    )

    version1 = create_version(
        item_id,
        file,
        "tester",
    )

    original_hash = (
        version1["sha256"]
    )

    # Change current file
    file.write_text(
        "MODIFIED VERSION",
        encoding="utf-8",
    )

    modified_hash = calculate_sha256(
        file
    )

    assert (
        modified_hash
        != original_hash
    )

    # Request restore
    request_id = request_restore(
        version1["version_id"],
        requested_by="tester",
        reason="Restore original version",
    )

    # Approve restore
    approve_restore(
        request_id,
        approved_by="admin",
    )

    # Execute restore
    result = restore_version(
        request_id,
        file,
        actor="admin",
    )

    restored_hash = calculate_sha256(
        file
    )

    assert (
        restored_hash
        == original_hash
    )

    assert (
        file.read_text(
            encoding="utf-8"
        )
        == "ORIGINAL VERSION"
    )

    assert (
        result[
            "integrity_verified"
        ]
        is True
    )

    assert (
        result["backup_file"]
        is not None
    )