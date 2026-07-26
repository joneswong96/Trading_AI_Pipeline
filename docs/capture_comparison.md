> **HISTORICAL / NON-AUTHORITATIVE / NOT FOR CURRENT PROJECT A.** This artifact documents the retired M0 or Session 0–5 architecture. It is retained for Git-history inspection only and must not define active Project A instructions, configuration, startup, schemas, prompts, runtime, notifications, or outputs. Current authority: `docs/project_a/CURRENT_AUTHORITY.md`.
# Capture 雙路穩定性對比（Step 1c）

> 產生時間：2026-06-14 12:31 （AEDT）
> **用途：Jones 揀主力路線用。本報告淨係出數據，唔落結論。**

| 路線 | 成功率 | 平均耗時(成功) | 最差耗時 | 失敗原因 |
|---|---|---|---|---|
| playwright | 10/10 | 24.9s | 29.8s | — |
| tv_mcp_cdp | 10/10 | 6.6s | 6.7s | — |

## 逐次明細

### playwright

| # | ok | 耗時 | error |
|---|---|---|---|
| 1 | ✅ | 29.8s | — |
| 2 | ✅ | 24.5s | — |
| 3 | ✅ | 24.1s | — |
| 4 | ✅ | 24.9s | — |
| 5 | ✅ | 23.9s | — |
| 6 | ✅ | 24.0s | — |
| 7 | ✅ | 24.4s | — |
| 8 | ✅ | 24.1s | — |
| 9 | ✅ | 24.8s | — |
| 10 | ✅ | 24.5s | — |

### tv_mcp_cdp

| # | ok | 耗時 | error |
|---|---|---|---|
| 1 | ✅ | 6.7s | — |
| 2 | ✅ | 6.6s | — |
| 3 | ✅ | 6.5s | — |
| 4 | ✅ | 6.6s | — |
| 5 | ✅ | 6.6s | — |
| 6 | ✅ | 6.6s | — |
| 7 | ✅ | 6.6s | — |
| 8 | ✅ | 6.5s | — |
| 9 | ✅ | 6.6s | — |
| 10 | ✅ | 6.7s | — |
