"""Explicit, disabled-by-default Project A durable-output dispatcher.

Run only after separate owner authorisation: ``python -m project_a_analysis.output_worker --once``.
No writer is constructed as enabled unless PROJECT_A_OUTPUTS_ENABLED is exactly ``1``.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import threading
from datetime import datetime, timezone

from capture.base import ROOT
from project_a.case_database import ACTIVE_CASE_DATABASE, require_case_database
from project_a.durable_outputs import DurableOutputDispatcher
from project_a.runtime import enforce_python_floor
from publish.notion_log import NotionLogger
from publish.telegram import TelegramPublisher

from .store import AnalysisStore


def writers_from_environment():
    if os.getenv("PROJECT_A_OUTPUTS_ENABLED") != "1":
        return {}
    telegram, notion = TelegramPublisher(), NotionLogger()
    writers = {}
    if telegram.enabled():
        writers["TELEGRAM"] = telegram.push
    if notion.enabled():
        writers["NOTION_CALL_LOG_V1"] = lambda call: notion.log(call, call.get("reason", ""))
    return writers


def main(argv=None) -> int:
    enforce_python_floor(component="project_a_analysis.output_worker")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.getenv("PROJECT_A_DB", str(ACTIVE_CASE_DATABASE)))
    parser.add_argument("--once", action="store_true", help="dispatch at most one destination")
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    args = parser.parse_args(argv)
    if not 0.2 <= args.poll_seconds <= 300:
        raise SystemExit("--poll-seconds must be between 0.2 and 300")
    # Loading is an explicit runtime action, never an import side effect.
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    if os.getenv("PROJECT_A_OUTPUTS_ENABLED") != "1":
        print(json.dumps({"ok": False, "status": "OUTPUTS_DISABLED"}))
        return 2
    writers = writers_from_environment()
    if not writers:
        print(json.dumps({"ok": False, "status": "OUTPUT_DESTINATIONS_UNCONFIGURED"}))
        return 2
    store = AnalysisStore(require_case_database(args.db, surface="project_a_analysis.output_worker"))
    dispatcher = DurableOutputDispatcher(store.database, writers)
    if args.once:
        dispatcher.dispatch_once(
            worker_id="project-a-output-worker", at=datetime.now(timezone.utc)
        )
        return 0
    stop = threading.Event()

    def request_stop(*_args):
        stop.set()

    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, request_stop)
    while not stop.is_set():
        dispatched = dispatcher.dispatch_once(
            worker_id="project-a-output-worker", at=datetime.now(timezone.utc)
        )
        if not dispatched:
            stop.wait(args.poll_seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
