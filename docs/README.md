# Project A 文件索引

這是文件導航頁，不是新的產品規格。若任何文件與
[CURRENT_AUTHORITY.md](project_a/CURRENT_AUTHORITY.md) 衝突，以 current authority
及其明確引用的 owner decisions 為準。

## 標籤定義

| 標籤 | 意義 |
|---|---|
| **CURRENT — AUTHORITY** | 現行產品、runtime 與安全邊界的最高權威 |
| **CURRENT — RUNBOOK** | 可依循的操作程序，但不會自行授權 provider、外部輸出或交易 |
| **CURRENT — REFERENCE** | 現行 contract／設計參考；不能覆蓋 authority |
| **EVIDENCE** | 特定日期與條件下的測試、release 或 simulation 證據；不等於今天仍在運行 |
| **HISTORICAL** | 為追溯保留，不可用來定義或啟動現行 Project A |
| **QUARANTINED** | 明確隔離；不可進入現行 Project A runtime |

未在此索引列出的文件一律視為 **REFERENCE** 或 **HISTORICAL**，不可自行提升為 authority。

## 唯一入口與決策權威

| 標籤 | 文件 | 用途 |
|---|---|---|
| **CURRENT — AUTHORITY** | [Current Project A authority and topology](project_a/CURRENT_AUTHORITY.md) | 現況、產品語意、runtime topology、成熟度與剩餘 activation gates |
| **CURRENT — AUTHORITY** | [Owner decisions — 2026-07-30](project_a/OWNER_DECISIONS_2026_07_30.md) | 現行 XAU Case V2 與分析路由決策 |
| **CURRENT — AUTHORITY** | [Owner decisions — 2026-08-03](project_a/OWNER_DECISIONS_2026_08_03.md) | additive profile、Position V2 與 simulation 邊界 |

## 操作手冊

| 標籤 | 文件 | 用途／限制 |
|---|---|---|
| **CURRENT — RUNBOOK** | [AI PC bootstrap and controlled operations](project_a/AI_PC_BOOTSTRAP_AND_OPERATIONS.md) | 主要安裝、啟動、health、recovery 與 acceptance 入口；先讀 authority |
| **CURRENT — RUNBOOK** | [Read-only capture service](project_a/READ_ONLY_CAPTURE_SERVICE_RUNBOOK.md) | 8765 capture 與 browser evidence；active/historical DB 邊界仍以 authority 為準 |
| **CURRENT — RUNBOOK** | [Analysis worker](project_a/OPENAI_ANALYSIS_WORKER_RUNBOOK.md) | provider-disabled worker；文件內保留的 legacy activation 程序不是現行啟動授權 |
| **CURRENT — RUNBOOK** | [Case Console](project_a/CASE_CONSOLE.md) | 唯讀 Case／health／audit 查詢 |
| **CURRENT — RUNBOOK** | [Controlled canary](project_a/CANARY_RUNBOOK.md) | 隔離的 vertical-slice truth proof；不是 production 或自然市場 evidence |
| **CURRENT — RUNBOOK** | [Windows Credential Manager capture](project_a/WINDOWS_CREDENTIAL_MANAGER_CAPTURE.md) | capture credential 安全操作 |
| **CURRENT — RUNBOOK** | [Runtime activation gates](project_a/RUNTIME_ACTIVATION_GATES.md) | 啟用前置條件；不能取代 owner approval |
| **CURRENT — RUNBOOK** | [Security, rollback and release](project_a/SECURITY_ROLLBACK_RELEASE.md) | 安全、復原與 release checklist |

## 現行產品與 contract 參考

| 標籤 | 文件 | 用途 |
|---|---|---|
| **CURRENT — REFERENCE** | [Baseline／E1 product contract](project_a/BASELINE_E1_PRODUCT_CONTRACT.md) | Baseline、E1、Grade、Entry Decision 與 latency contract |
| **CURRENT — REFERENCE** | [Market Profile + Position V2](project_a/MARKET_PROFILE_POSITION_V2.md) | profile vocabulary、Position V2 與 shadow boundary |
| **CURRENT — REFERENCE** | [Profile-aware alert identity V2](project_a/PROFILE_AWARE_ALERT_IDENTITY_V2.md) | profile、symbol、feed、producer 與 timeframe identity |
| **CURRENT — REFERENCE** | [Canonical V3 producer contract](project_a/CANONICAL_V3_PRODUCER_CONTRACT.md) | producer wire／canonical contract |
| **CURRENT — REFERENCE** | [Case contract V1](project_a/CASE_CONTRACT_V1.md) | Case contract 歷史基礎；現行差異以 authority 與 additive decisions 為準 |
| **CURRENT — REFERENCE** | [Module map](project_a/MODULE_MAP.md) | source、runtime 與 persistence 導航 |

## 驗收與 release evidence

| 標籤 | 文件 | 證明範圍 |
|---|---|---|
| **EVIDENCE** | [Release evidence — 2026-07-30](project_a/RELEASE_EVIDENCE_2026_07_30.md) | Case V2、controlled shadow 與自然 LIQ intake/capture 的指定日期證據 |
| **EVIDENCE** | [Release evidence — 2026-08-03](project_a/RELEASE_EVIDENCE_2026_08_03.md) | profile／Position V2 source 與 manual simulation 證據 |
| **EVIDENCE** | [Manual Codex E1 acceptance](project_a/MANUAL_CODEX_SIMULATION_E1_ACCEPTANCE.md) | OS-temporary、無 external side effect 的 E1 simulation |
| **EVIDENCE** | [Manual Codex SPY Swing acceptance](project_a/MANUAL_CODEX_SIMULATION_SPY_SWING_ACCEPTANCE.md) | disabled SPY shadow profile simulation；不是 live Swing certification |

Evidence 只描述文件記錄的 revision、時間與條件。要聲稱現在正在運行，仍需 fresh runtime health 與 identity evidence。

## 歷史與隔離文件

| 標籤 | 範圍 | 處理方式 |
|---|---|---|
| **HISTORICAL** | [舊 Project A README](project_a/README.md) | Session 0 integration foundation；保留供 Git history 追溯 |
| **HISTORICAL + QUARANTINED** | [舊 M0 runbook](runbook.md) | 不可用來啟動現行 Project A |
| **HISTORICAL** | [舊完整 SPEC](SPEC.md) | 舊 M0／Session 0–5 規格，不是現行 SSOT |
| **HISTORICAL** | `session_2_project_a/` 至 `session_5_project_a/` | 各 session 的設計、audit、handoff 與 acceptance 歷史 |
| **HISTORICAL** | `project_a/session_1/` 與 `project_a/contract_reconciliation/` | foundation、決策過程與相容性追溯資料 |
| **HISTORICAL** | `capture_comparison.md`, `golden_contract.md`, `master_plan_ssot.pdf` | 舊 capture／contract／master-plan evidence；不可覆蓋 current authority |

舊文件暫不刪除、不搬動，以保留可追溯性。需要引用舊文件時，應同時說明它的歷史狀態及所採用的 current authority。
