"""Top-level role dispatcher used by the Dockerfile entrypoint.

Reads ``$ROLE`` (``runtime`` | ``client`` | ``alert-source``) and hands off
to the matching package's ``main()``.
"""

from __future__ import annotations

import os
import sys


def main() -> None:  # pragma: no cover - exercised in docker only
    role = os.environ.get("ROLE", "runtime").strip().lower()
    if role in ("runtime", "server"):
        from arcp_example.runtime.main import main as run
    elif role in ("alert-source", "alert_source", "source"):
        from arcp_example.alert_source.main import main as run
    elif role in ("client", "dashboard"):
        from arcp_example.client.main import main as run
    else:
        print(f"unknown ROLE={role!r}; expected runtime|alert-source|client", file=sys.stderr)
        sys.exit(2)
    run()


if __name__ == "__main__":  # pragma: no cover
    main()
