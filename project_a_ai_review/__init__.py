"""Project A model-output parser retained for the current analysis provider.

The Session-4 standalone shadow-review subsystem (the reviewer_v1 prompt and
``ReviewService`` with its legacy SNR/wire ontology) was retired in the 5B-R5 ontology
retirement; git history preserves it. Only the pure ``parse_model_json`` helper
(used by ``project_a_analysis.provider``) remains.
"""

from .parser import parse_model_json

__all__ = ["parse_model_json"]
