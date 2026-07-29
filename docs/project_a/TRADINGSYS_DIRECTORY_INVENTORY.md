# `C:\Users\jones.w\TradingSys` directory inventory

## Canonical repository designation — authoritative 2026-07-29

`C:\Users\jones.w\TradingSys\trading-auto` is the **sole canonical Project A
repository**.  Its designated revision for this inventory update is
`76815c6864163b34a0c19e8f7ad9eb8110503550`.  No `trading-auto-*` sibling is
an execution authority.

### Archive-safety audit — 2026-07-29

This audit used Git metadata only, launched from the canonical repository; it
did not execute project code in a sibling.  It checked each of the 42
`trading-auto-*` siblings for a dirty worktree, an upstream/ahead comparison,
whether its HEAD is an ancestor of canonical HEAD, and tracked paths that are
absent from the canonical tree.

- **No sibling was moved.** The archive destination was not created.
- All 42 worktrees are clean and have no untracked files, but **every one has
  8–123 tracked paths absent from canonical**.  Those paths are preserved work
  under the archive gate; examples include the historical `capture/project_a/`
  and `contracts/` trees.
- Only `trading-auto-product-input-integration` has a resolvable upstream and
  is ahead by zero commits.  The other 41 cannot establish an upstream/ahead
  comparison (`NO_UPSTREAM`), so their remote preservation state is unknown.
- Fourteen sibling HEADs are not ancestors of canonical HEAD.  This is a
  second independent preservation reason for those worktrees.

The retained sibling set is therefore:

`trading-auto-capture-service`, `trading-auto-evidence-bundle`,
`trading-auto-four-alert-correction`, `trading-auto-ingest-exp-liq-compat`,
`trading-auto-liquidity-distance-policy`,
`trading-auto-liquidity-level-selection-policy`,
`trading-auto-make-sense-compiler`, `trading-auto-numeric-market-state`,
`trading-auto-openai-analysis-worker`, `trading-auto-product-input-contract`,
`trading-auto-product-input-freshness`, `trading-auto-product-input-integration`,
`trading-auto-raw-producer-alert-adapter`, `trading-auto-section2-offline-integration`,
`trading-auto-session0-contract-reconciliation`, `trading-auto-session0-contract-v1-acceptance`,
`trading-auto-session0-contract-v1-baseline-review`, `trading-auto-session0-contract-v1-consolidated`,
`trading-auto-session0-contract-v1-final-acceptance`,
`trading-auto-session0-contract-v1-final-acceptance-correction1`,
`trading-auto-session0-contract-v1-final-fix`, `trading-auto-session0-contract-v1-foundation`,
`trading-auto-session0-contract-v1-independent-acceptance`,
`trading-auto-session0-contract-v1-independent-original`, `trading-auto-session0-convergence`,
`trading-auto-session0-review`, `trading-auto-session0-verify`, `trading-auto-session1`,
`trading-auto-session1-correction`, `trading-auto-session2`, `trading-auto-session2-correction`,
`trading-auto-session3-correction`, `trading-auto-session3-dom-fix`,
`trading-auto-session3-review`, `trading-auto-session3-runtime-stabilization`,
`trading-auto-session4`, `trading-auto-session4-correction`,
`trading-auto-session4-direct-provider-skeleton`,
`trading-auto-session4-provider-policy-approved-docs`,
`trading-auto-session4-provider-policy-decision`, `trading-auto-session5`,
`trading-auto-session5-correction`, `trading-auto-single-liq-trigger`, and
`trading-auto-three-producer-correction`.

The historical recommendations below predate this safety audit and are
superseded by this section; no delete or archive action is authorized until a
copy passes the stated preservation gate.

Metadata-only inventory captured 2026-07-29. Sizes are recursive file-byte
totals; “NO_UPSTREAM” means Git cannot establish unpushed-commit status, not
that a remote-safe archive decision has been made. No directory was moved or
deleted, and no sibling repository source was read.

| Path | bytes | last modified UTC | Git metadata | recommendation |
|---|---:|---|---|---|
| `.claude` | 27040 | 2026-06-15T05:23:23Z | not a repo | INVESTIGATE |
| `.codex` | 93 | 2026-07-14T07:16:58Z | not a repo | INVESTIGATE |
| `.pytest_cache` | 9267 | 2026-06-13T10:18:38Z | not a repo | ARCHIVE |
| `indicators` | 0 | 2026-07-16T00:57:34Z | not a repo | INVESTIGATE |
| `project-a-runtime-logs` | 2929655 | 2026-07-23T05:02:43Z | not a repo | KEEP |
| `recovery-evidence` | 152258 | 2026-07-15T08:05:57Z | not a repo | KEEP |
| `src` | 0 | 2026-07-20T03:07:47Z | not a repo | INVESTIGATE |
| `tests` | 0 | 2026-07-16T00:58:05Z | not a repo | INVESTIGATE |
| `trading-auto` | 166474051 | 2026-07-29T00:24:03Z | `project-a/son-case-v1`; `7b9c7af505112a1a03149d5641b490625bd4478d`; dirty; NO_UPSTREAM | KEEP |
| `trading-auto-capture-service` | 11920140 | 2026-07-23T04:55:54Z | `project-a/read-only-capture-service-v1`; `7ceca6dd4235fb9306f57c23ec845d595a3fab84`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-evidence-bundle` | 7737179 | 2026-07-20T02:50:22Z | `project-a/evidence-bundle-v1`; `1815962acff959a681b173e8532809da705a55ca`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-four-alert-correction` | 8152855 | 2026-07-20T05:08:13Z | `project-a/four-alert-materialization-correction`; `b7150fe34e4c2b1406320c6f52382bc38caace32`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-ingest-exp-liq-compat` | 8245014 | 2026-07-20T00:20:20Z | `project-a/ingest-exp-liq-compat-v1`; `b3e4a64fdbe0a7203c182669edeaa1376b87b270`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-liquidity-distance-policy` | 4474503 | 2026-07-20T00:56:41Z | `project-a/liquidity-distance-policy-v1`; `83ada42e7dc61d1c6da6be6dc17c784b322e824d`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-liquidity-level-selection-policy` | 4491741 | 2026-07-20T01:42:03Z | `project-a/liquidity-level-selection-policy-v1`; `8bab0da00aa8764489616190da33bfbfaa2b11af`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-make-sense-compiler` | 7686161 | 2026-07-20T02:49:12Z | `project-a/make-sense-compiler-v1`; `9deada0f4565446cab154bf1f6990437ea4e399a`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-numeric-market-state` | 5251166 | 2026-07-20T02:55:14Z | `project-a/numeric-market-state-v1`; `84b8349fea55abf255da3fb37242418529530c9f`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-openai-analysis-worker` | 10789817 | 2026-07-21T23:56:50Z | `project-a/openai-analysis-worker`; `529048a710c7c935638dcf8fa41befbee9b0a1e5`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-product-input-contract` | 4415216 | 2026-07-19T09:18:22Z | `project-a/product-input-authority-contract-v1`; `e3e2cae9cb7d7acd38f221af830ced0aa131b21f`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-product-input-freshness` | 4436356 | 2026-07-19T23:48:40Z | `project-a/product-input-freshness-v1`; `ca8d286e95eda7dff4e09ae2d93f104f6a87cdcb`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-product-input-integration` | 9820232 | 2026-07-22T05:17:47Z | `project-a/integration-v1`; `7ceca6dd4235fb9306f57c23ec845d595a3fab84`; clean; ahead=0 | ARCHIVE |
| `trading-auto-raw-producer-alert-adapter` | 9101437 | 2026-07-20T06:11:41Z | `project-a/raw-producer-alert-adapter-v1`; `180b9b224bc10e88c5ed0b59d458bf3fdeccdfd6`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-section2-offline-integration` | 8149504 | 2026-07-20T03:04:00Z | `project-a/section2-offline-integration-v1`; `48429712c58b7fd3e56edf9e2456113830199dd2`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-contract-reconciliation` | 4484291 | 2026-07-16T02:34:30Z | `project-a/session-0-contract-reconciliation`; `f5b072ddaa0b1fa327e5e9c05fdb3ec5a1ed949c`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-contract-v1-acceptance` | 5120224 | 2026-07-16T04:05:12Z | `project-a/session-0-contract-v1-foundation-correction`; `f6b0eab7c03c7c301ae4993b34b7ebdd52978c89`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-contract-v1-baseline-review` | 4485469 | 2026-07-16T04:06:22Z | detached; `6c23b2ee40faeee38f901893e39fa743f7eff5f4`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-contract-v1-consolidated` | 3356154 | 2026-07-16T06:36:52Z | `project-a/session-0-contract-v1-consolidated`; `c0bea3b726a1f83c1c42c8a5c992fb1128b04db9`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-contract-v1-final-acceptance` | 3344891 | 2026-07-16T05:55:25Z | detached; `81b6ef3a0cd6c72efa392ec6b27984525f80b475`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-contract-v1-final-acceptance-correction1` | 3338298 | 2026-07-16T06:04:58Z | detached; `f6b0eab7c03c7c301ae4993b34b7ebdd52978c89`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-contract-v1-final-fix` | 3404849 | 2026-07-16T06:27:32Z | `project-a/session-0-contract-v1-final-fix`; `f2ac3489d0ef7116f0d3654f5a0c516627951250`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-contract-v1-foundation` | 4977800 | 2026-07-16T03:10:14Z | `project-a/session-0-contract-v1-foundation`; `14b0c804c9e8c2c52164381eb793d0e8c17dbcba`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-contract-v1-independent-acceptance` | 5247238 | 2026-07-16T04:54:47Z | `project-a/session-0-contract-v1-foundation-correction-2`; `81b6ef3a0cd6c72efa392ec6b27984525f80b475`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-contract-v1-independent-original` | 4685867 | 2026-07-16T04:55:11Z | detached; `14b0c804c9e8c2c52164381eb793d0e8c17dbcba`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-convergence` | 3366829 | 2026-07-16T07:15:18Z | `project-a/session-0-offline-convergence-docs`; `a071d482139d83d2c5c0537a34bbc39eda4fb0a5`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-review` | 7818700 | 2026-07-17T00:12:53Z | `project-a/session-4-runtime-lock-decision`; `aea8d52ae98738ffb8aa4e2d74346d0861a6b258`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session0-verify` | 4430321 | 2026-07-16T02:04:18Z | detached; `8699c467d0fa72ed54a152c2073043c8b538648c`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session1` | 4620343 | 2026-07-16T01:19:22Z | `project-a/session-1-pine-v1`; `2389d4cf29701bf79a1c349a872988bf3216a3d7`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session1-correction` | 3991525 | 2026-07-16T07:31:20Z | `project-a/session-1-pine-v1-correction`; `00f4b40bf4a6f42926b395942b845b1443b5ed8c`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session2` | 4783135 | 2026-07-16T01:10:26Z | `project-a/session-2-ingest-state-v1`; `634c4ac4e27a3e0de8f77f02ad00a34e8f32aaec`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session2-correction` | 5846184 | 2026-07-16T07:25:29Z | `project-a/session-2-ingest-state-v1-correction`; `995a8d51303b3cd8cbbc79a91c4c6a6112e75946`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session3-correction` | 4044934 | 2026-07-16T07:34:48Z | `project-a/session-3-capture-bundle-v1-correction`; `afe593aaac4a6ba4504c6d26abd7e1fcdcadc7d7`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session3-dom-fix` | 7652881 | 2026-07-17T04:06:59Z | `project-a/session-3-tradingview-dom-runtime-fix`; `13b87e34a32e81b532b3faa0c3cc1ca24c4189e1`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session3-review` | 4741597 | 2026-07-16T01:59:08Z | detached; `b77c5cd9c5e69fb323d4aac370f3ab5c7b25fe1e`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session3-runtime-stabilization` | 7756202 | 2026-07-17T05:09:55Z | `project-a/session-3-runtime-stabilization`; `887065c15c4f19afc466ca771098dde299ca96c7`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session4` | 4903702 | 2026-07-16T01:25:02Z | `project-a/session-4-ai-review-v1`; `40bc1712dc46247869061aa1e3c56cda91e142dd`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session4-correction` | 4338018 | 2026-07-16T07:19:28Z | `project-a/session-4-ai-review-v1-correction`; `ff85c7d35784c7d449a720372fe96b1b7063e9ab`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session4-direct-provider-skeleton` | 4292121 | 2026-07-19T06:42:56Z | `project-a/session-4-direct-provider-skeleton`; `b9bc8ad9dad2db532c1fde6ddd9beba319a73eca`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session4-provider-policy-approved-docs` | 4349750 | 2026-07-19T07:23:18Z | `project-a/session-4-provider-policy-approved-docs`; `10c849e54d8ef2a148940cba3c994dd346b9e02c`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session4-provider-policy-decision` | 4347472 | 2026-07-19T06:42:57Z | `project-a/session-4-provider-policy-decision`; `380b09baf7cd49c57e485d0381c5ad662920749b`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session5` | 5227077 | 2026-07-16T01:30:34Z | `project-a/session-5-outputs-acceptance-v1`; `30a2871ea9bb5a190b9893d59283d33d07bfd797`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-session5-correction` | 4404514 | 2026-07-16T07:26:46Z | `project-a/session-5-outputs-acceptance-v1-correction`; `074d2dcd837b915ffcf6336bd22d5a5e628e4ee2`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-single-liq-trigger` | 8741780 | 2026-07-21T01:58:02Z | `project-a/single-liq-trigger`; `68e99984c1205e6718c75ecebb3e1640096a4eda`; clean; NO_UPSTREAM | ARCHIVE |
| `trading-auto-three-producer-correction` | 9142532 | 2026-07-20T23:53:22Z | `project-a/three-producer-materialization-correction`; `4c6b1939e58b1e15057efd2ccb8906ffb513624f`; clean; NO_UPSTREAM | ARCHIVE |
| `vendor` | 17358274 | 2026-06-16T00:51:16Z | not a repo | INVESTIGATE |

## `C:\Users\jones.w\tradingview-mcp`

This is a separate Git repository: branch `main`, HEAD
`4795784a19dd64ff4e2649d2499a536b01bd2d68`, with uncommitted changes in
`package-lock.json`, two launcher scripts, `src/cli/index.js`, and
`src/connection.js`. Recommendation: **INVESTIGATE; do not archive or alter**.

Its source defaults to CDP `9222` and is designed to launch or connect to
**TradingView Desktop/Electron**, not the observed `chrome.exe` listener using
the `ChromeCDP` profile. It therefore is not proven owner of the present 9222
Chrome process. It can be a potential local 9222 client if started, but
Project A plan-1.5 has no dependency on it: Project A's 9222 DXY-1m request is
explicitly optional and the capture service never connects to that port.
