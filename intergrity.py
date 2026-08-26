import hashlib
from pathlib import Path


def calculate_sha256(file_path: str | Path) -> str:
    """
    Calculate the SHA-256 hash of a file.

    The file is read in chunks so large files do not
    have to be loaded entirely into memory.
    """

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(
            f"File does not exist: {path}"
        )

    if not path.is_file():
        raise ValueError(
            f"Path is not a file: {path}"
        )

    sha256 = hashlib.sha256()

    with path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            sha256.update(chunk)

    return sha256.hexdigest()


def verify_integrity(
    file_path: str | Path,
    expected_hash: str,
) -> bool:
    """
    Compare the current SHA-256 with the expected value.
    """

    current_hash = calculate_sha256(file_path)

    return current_hash.lower() == expected_hash.lower()