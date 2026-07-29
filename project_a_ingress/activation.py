"""Non-disclosing local activation helper for the Project A Case ingress."""
from __future__ import annotations

import argparse
import json

import httpx

from .app import AUTH_FIELD, PUBLIC_CASE_INGRESS_PATH
from .clipboard import put_text
from .credentials import create_ingress_token, current_user_backend, read_ingress_token


def create() -> None:
    """Create the current-user vault credential without returning its value."""
    create_ingress_token(current_user_backend())


def probe() -> dict[str, int]:
    """Exercise fixed local ingress outcomes without disclosing the vault value."""
    token = read_ingress_token(current_user_backend())
    try:
        with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
            missing = client.post("http://127.0.0.1:8000" + PUBLIC_CASE_INGRESS_PATH, content=b"{}")
            wrong = client.post(
                "http://127.0.0.1:8000" + PUBLIC_CASE_INGRESS_PATH,
                content=json.dumps({AUTH_FIELD: "wrong"}, separators=(",", ":")).encode(),
            )
            malformed = client.post(
                "http://127.0.0.1:8000" + PUBLIC_CASE_INGRESS_PATH,
                content=json.dumps({AUTH_FIELD: token, "producer_id": "invalid"}, separators=(",", ":")).encode(),
            )
            docs = client.get("http://127.0.0.1:8000/docs")
        return {
            "missing_auth": missing.status_code,
            "wrong_auth": wrong.status_code,
            "valid_auth_malformed": malformed.status_code,
            "docs": docs.status_code,
        }
    finally:
        token = ""


def clipboard() -> None:
    """Read from the vault and write the standard Windows clipboard in one process."""
    token = read_ingress_token(current_user_backend())
    try:
        put_text(token)
    finally:
        token = ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("create", "probe", "clipboard"))
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            create()
            print("credential_created")
        elif args.command == "probe":
            result = probe()
            if result != {"missing_auth": 401, "wrong_auth": 401, "valid_auth_malformed": 422, "docs": 404}:
                print("probe_failed")
                return 2
            print("ingress_probes_passed")
        else:
            clipboard()
            print("clipboard_prepared")
        return 0
    except Exception:
        # OS/library error strings are not safe credential surfaces.
        print("activation_failed")
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
