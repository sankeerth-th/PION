from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from app.modules.posters.auth import hash_password  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1]:
        print("Usage: python ../scripts/generate_image_creation_password_hash.py <password>", file=sys.stderr)
        return 2
    print(f"IMAGE_CREATION_PASSWORD_HASH={hash_password(sys.argv[1])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
