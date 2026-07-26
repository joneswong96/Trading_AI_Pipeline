> **HISTORICAL / NON-AUTHORITATIVE / NOT FOR CURRENT PROJECT A.** This artifact documents the retired M0 or Session 0–5 architecture. It is retained for Git-history inspection only and must not define active Project A instructions, configuration, startup, schemas, prompts, runtime, notifications, or outputs. Current authority: `docs/project_a/CURRENT_AUTHORITY.md`.
> **LEGACY / NON-AUTHORITATIVE / NOT FOR CURRENT RUNTIME.** This document predates the 5B-R5 ontology retirement and describes the superseded Project A Session-2/3 SNR/HPA wire model. The current runtime is the durable Case/Renko pipeline where SNR = Liquidity Levels V2 and HPA is removed. Retained for historical inspection only.

# Session 1 Wire V1 engineering fixture manifest

Source artifact: `candidate_payloads.json`

Generator: `indicators.validation.project_a_sensor_reference.sample_sequence`

Contract: `PROJECT_A_WIRE_EVENT_V1`

| Key | Class / type | Meaning |
|---|---|---|
| `telemetry` | TELEMETRY / SNR_UPDATE | level-state fact change, no setup |
| `support_setup_candidate` | SETUP_CANDIDATE / SETUP_CANDIDATE | new down expansion toward eligible support |
| `resistance_setup_candidate` | SETUP_CANDIDATE / SETUP_CANDIDATE | new up expansion toward eligible resistance |
| `ambiguous_expansion_telemetry` | TELEMETRY / EXPANSION_UPDATE | simultaneous directions fail closed |

These are synthetic offline engineering fixtures, not captured TradingView
evidence and not Runtime Activation proof. They contain producer-owned Wire V1
fields only. They deliberately contain no trusted receipt time, canonical hash,
HPA authority, actionable geometry, lifecycle, or Analysis Ready event.