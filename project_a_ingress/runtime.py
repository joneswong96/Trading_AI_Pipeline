"""Explicit Project A live-ingress runtime; no legacy imports or secret argv."""
from __future__ import annotations

from project_a.case_database import ACTIVE_CASE_DATABASE
from project_a_ingress.app import create_case_ingress
from project_a_ingress.credentials import current_user_backend, read_ingress_token


def build_live_app():
    token = read_ingress_token(current_user_backend())
    return create_case_ingress(
        enabled=True, live=True, database_path=ACTIVE_CASE_DATABASE, bearer_token=token,
        # One-shot A-NATURAL gates remain available only for bounded acceptance
        # tests.  The production ingress continuously projects valid LIQ Cases.
        campaign_id=None,
    )
