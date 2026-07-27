"""Inactive-by-default authenticated Case-only ingress composition root."""

from .app import CASE_INGRESS_PATH, CaseIngressIsolationError, create_case_ingress

__all__ = ("CASE_INGRESS_PATH", "CaseIngressIsolationError", "create_case_ingress")
