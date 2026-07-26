> **HISTORICAL / NON-AUTHORITATIVE / NOT FOR CURRENT PROJECT A.** This artifact documents the retired M0 or Session 0–5 architecture. It is retained for Git-history inspection only and must not define active Project A instructions, configuration, startup, schemas, prompts, runtime, notifications, or outputs. Current authority: `docs/project_a/CURRENT_AUTHORITY.md`.
> **LEGACY / NON-AUTHORITATIVE / NOT FOR CURRENT RUNTIME.** This document predates the 5B-R5 ontology retirement and describes the superseded Project A Session-2/3 SNR/HPA wire model. The current runtime is the durable Case/Renko pipeline where SNR = Liquidity Levels V2 and HPA is removed. Retained for historical inspection only.

# Session 1 Runtime Activation Gate

No TradingView operation is performed during offline convergence.

When runtime activation is separately authorized:

1. Compile `indicators/pine/snr_dashboard_project_a_v1.pine` in the approved
   isolated TradingView profile.
2. With Project A OFF, compare the title, plots, bands, background, drawings,
   4-by-29 table, defaults, historical bars, and realtime bar against the
   immutable Session B baseline.
3. Confirm OFF produces no Project A alert.
4. On XAUUSD 1m only, enable the shadow flag and use `Any alert() function call`
   with once-per-bar-close.
5. Inspect messages as Wire Event V1. Confirm there is no `received_at`,
   canonical hash, receipt identity, geometry, lifecycle, or Analysis Ready
   output.
6. Exercise support candidate, resistance candidate, simultaneous-direction
   ambiguity, telemetry, recalculation, and disabled-mode cases.
7. Confirm all HTF/HPA readiness evidence remains absent until a separately
   ratified confirmed-bar source exists.
8. Record Pine compile result and before/after visual evidence without
   configuring a live or production webhook.

Successful offline tests do not claim completion of these runtime gates.