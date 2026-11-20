"""Export the OpenAPI document (the Swagger deliverable).

python -m cue_api.openapi          # write docs/api/openapi.json
python -m cue_api.openapi --check  # fail if the committed file is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import REPO_ROOT, Settings
from .main import create_app

OUTPUT = REPO_ROOT / "docs" / "api" / "openapi.json"


def render() -> str:
    app = create_app(Settings(_env_file=None))
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="only verify the file is current")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    text = render()
    current = args.output.read_text("utf-8") if args.output.exists() else None
    if args.check:
        if current != text:
            print(f"stale: {args.output}", file=sys.stderr)
            return 1
        return 0
    if current != text:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
