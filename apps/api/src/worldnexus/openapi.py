"""Print the OpenAPI document as JSON: ``python -m worldnexus.openapi``.

The document is the API contract (ADR-0008); the frontend client is generated
from it. No database or Redis connection is opened.
"""

import json
import sys

from worldnexus.main import create_app


def main() -> None:
    json.dump(create_app().openapi(), sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
