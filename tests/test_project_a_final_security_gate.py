"""Static final boundary proof for the active Project A runtime surface."""
from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).parents[1]
ACTIVE_ROOTS = (
    ROOT / "project_a",
    ROOT / "project_a_analysis",
    ROOT / "project_a_capture_service",
    ROOT / "project_a_ingress",
    ROOT / "ingest" / "project_a",
)
FORBIDDEN_IMPORT_ROOTS = {
    "MetaTrader5",
    "ccxt",
    "ib_insync",
    "alpaca_trade_api",
    "binance",
}
FORBIDDEN_CALLS = {
    "order_send",
    "place_order",
    "submit_order",
    "create_order",
    "market_buy",
    "market_sell",
}


def _active_python_files():
    for root in ACTIVE_ROOTS:
        yield from root.rglob("*.py")


def test_active_runtime_has_no_broker_sdk_or_order_placement_call():
    violations = []
    for path in _active_python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = {alias.name.split(".", 1)[0] for alias in node.names}
                if roots & FORBIDDEN_IMPORT_ROOTS:
                    violations.append((path, node.lineno, "broker import"))
            elif isinstance(node, ast.ImportFrom):
                root = (node.module or "").split(".", 1)[0]
                if root in FORBIDDEN_IMPORT_ROOTS:
                    violations.append((path, node.lineno, "broker import"))
            elif isinstance(node, ast.Call):
                function = node.func
                name = (
                    function.attr
                    if isinstance(function, ast.Attribute)
                    else function.id
                    if isinstance(function, ast.Name)
                    else ""
                )
                if name.lower() in FORBIDDEN_CALLS:
                    violations.append((path, node.lineno, f"order call {name}"))
    assert violations == []


def test_active_runtime_safety_contract_remains_shadow_and_zero_order():
    analysis_schema = (
        ROOT / "project_a_analysis" / "schema.py"
    ).read_text(encoding="utf-8")
    store = (ROOT / "project_a_analysis" / "store.py").read_text(
        encoding="utf-8"
    )
    assert "CHECK(mode='SHADOW')" in analysis_schema
    assert "CHECK(live_execution=0)" in analysis_schema
    assert "CHECK(order_placement=0)" in analysis_schema
    assert "CHECK(broker_enabled=0)" in analysis_schema
    assert "CHECK(order_enabled=0)" in analysis_schema
    assert '"live_execution": False' in store
    assert '"order_placement": False' in store
