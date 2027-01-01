"""Create .env from .env.example with random passwords and keys."""

import base64
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def fill(example: str) -> str:
    """Replace every `NAME=change-me` line with a new random value."""
    lines = []
    for line in example.splitlines():
        name, _, value = line.partition("=")
        if value == "change-me":
            if name == "AIRFLOW_FERNET_KEY":  # must be 32 bytes in base64
                value = base64.urlsafe_b64encode(os.urandom(32)).decode()
            else:
                value = secrets.token_hex(32)
            line = f"{name}={value}"
        lines.append(line)
    return "\n".join(lines) + "\n"


def main() -> None:
    target = ROOT / ".env"
    if target.exists():
        sys.exit(".env already exists; not changing it")
    target.touch(mode=0o600)  # readable by you only
    target.write_text(fill((ROOT / ".env.example").read_text()))
    print("created .env")


if __name__ == "__main__":
    main()
