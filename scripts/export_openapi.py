"""Export FastAPI OpenAPI schema to apps/api/openapi.json without running a server."""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from apps.api.main import app  # noqa: E402


def main() -> None:
    target = ROOT_DIR / "apps" / "api" / "openapi.json"
    schema = app.openapi()
    target.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Exported OpenAPI schema ({len(schema.get('paths', {}))} paths) -> {target}")


if __name__ == "__main__":
    main()
