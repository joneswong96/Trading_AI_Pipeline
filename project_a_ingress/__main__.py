"""Project A authenticated Case-only listener entrypoint."""
from __future__ import annotations

import uvicorn

from project_a.runtime import enforce_python_floor
from project_a_ingress.runtime import build_live_app


def main() -> None:
    enforce_python_floor(component="project_a_ingress")
    uvicorn.run(
        build_live_app(), host="127.0.0.1", port=8000,
        log_level="warning", access_log=False,
        server_header="project-a-case-ingress",
    )


if __name__ == "__main__":
    main()
