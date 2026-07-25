"""Deterministic Project A ingest configuration for the current Case/Renko path.

The Session-2/3 wire-event ingress (``ProjectAIngestService``, the legacy SNR/wire wire
model and its setup/thesis endpoints) was retired in the 5B-R5 ontology
retirement; git history preserves it. The current Case/Renko pipeline is fed by
``ProjectARawProducerAdapter`` (LIQ_V2/RENKO producers).
"""

from .config import ProjectAConfig

__all__ = ["ProjectAConfig"]
