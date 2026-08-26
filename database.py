import sqlite3
from pathlib import Path


# ---------------------------------------------------------
# PATHS
# ---------------------------------------------------------

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent

# IMPORTANT:
# Every module imports this exact DB_PATH.
# This prevents different modules from creating database.db
# in different working directories.
DB_PATH = PROJECT_ROOT / "database.db"


# ---------------------------------------------------------
# DATABASE CONNECTION
# ---------------------------------------------------------

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # Enable foreign-key enforcement for every connection.
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# ---------------------------------------------------------
# INITIALIZE DATABASE
# ---------------------------------------------------------

def init_db():
    with get_connection() as conn:

        # Existing items table
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        # Wednesday: versions
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                item_id INTEGER,

                original_filename TEXT NOT NULL,
                stored_path TEXT NOT NULL,

                version_number INTEGER NOT NULL,

                sha256 TEXT NOT NULL,

                created_at TEXT NOT NULL,
                created_by TEXT NOT NULL,

                status TEXT NOT NULL DEFAULT 'approved',

                UNIQUE(item_id, version_number),

                FOREIGN KEY(item_id)
                    REFERENCES items(id)
                    ON DELETE SET NULL
            )
            """
        )

        # Wednesday: restore approval requests
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS restore_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                item_id INTEGER,
                version_id INTEGER NOT NULL,

                requested_by TEXT NOT NULL,
                requested_at TEXT NOT NULL,

                approved_by TEXT,
                approved_at TEXT,

                status TEXT NOT NULL DEFAULT 'pending',

                reason TEXT,

                FOREIGN KEY(item_id)
                    REFERENCES items(id)
                    ON DELETE SET NULL,

                FOREIGN KEY(version_id)
                    REFERENCES versions(id)
                    ON DELETE CASCADE
            )
            """
        )

        # Wednesday: audit trail
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                event_type TEXT NOT NULL,

                item_id INTEGER,
                version_id INTEGER,
                restore_request_id INTEGER,

                actor TEXT NOT NULL,
                details TEXT,

                created_at TEXT NOT NULL
            )
            """
        )

        conn.commit()


# ---------------------------------------------------------
# EXISTING ITEM FUNCTIONS
# ---------------------------------------------------------

def insert_item(name: str, description: str = "") -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO items (name, description)
            VALUES (?, ?)
            """,
            (name, description),
        )

        conn.commit()

        return cursor.lastrowid


def list_items():
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM items
            ORDER BY id DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]


def get_item(item_id: int):
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM items
            WHERE id = ?
            """,
            (item_id,),
        ).fetchone()

        return dict(row) if row else None


def update_item(
    item_id: int,
    name: str,
    description: str = "",
) -> bool:

    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE items
            SET name = ?,
                description = ?
            WHERE id = ?
            """,
            (
                name,
                description,
                item_id,
            ),
        )

        conn.commit()

        return cursor.rowcount > 0


def delete_item(item_id: int) -> bool:

    with get_connection() as conn:
        cursor = conn.execute(
            """
            DELETE FROM items
            WHERE id = ?
            """,
            (item_id,),
        )

        conn.commit()

        return cursor.rowcount > 0