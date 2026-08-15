# Trading AI Pipeline — Project A

> **目前狀態：Project A 是現行專案；M0 與 Session 0–5 舊架構已隔離。**
> 本 repository 不授權 broker 連線、MT5、實盤交易或下單，也不能從程式存在推論服務正在運行。

## 先從這裡開始

請依照以下順序閱讀：

1. [目前權威與系統邊界](docs/project_a/CURRENT_AUTHORITY.md) — 現況、已完成項目、尚未啟用項目，以及不可跨越的安全界線。
2. [AI PC 安裝與操作手冊](docs/project_a/AI_PC_BOOTSTRAP_AND_OPERATIONS.md) — 安裝、啟動、health check、復原與驗收程序。
3. [文件索引](docs/README.md) — 所有主要文件的用途與「目前有效／參考／證據／歷史」標籤。

如文件之間有衝突，以 `CURRENT_AUTHORITY.md` 及其明確引用的 owner decisions 為準。

## 現況摘要

- 現行產品是只讀的 XAUUSD durable Case flow 與本機 Case Console。
- 只有確認的 `LIQ_V2` revision `9` `LIQ_TOUCH` 建立 Case；post-LIQ `RENKO_E1` 才會排入增量 review。
- XAU intraday source、controlled-shadow、自然 LIQ intake 與 capture 已有驗證紀錄。
- Sol／Terra live provider activation 仍待 owner credential 與 billing confirmation；不能把模擬結果當成 live provider evidence。
- 非 XAU profile 仍是 disabled、hash-pinned、temporary-shadow-only。
- Telegram／Notion durable outbox source 已存在，但外部送達與 runtime 啟用必須另外驗證。
- Broker、MT5、live execution 與 orders 不在授權範圍內。

這只是方便導航的摘要，不取代 [CURRENT_AUTHORITY.md](docs/project_a/CURRENT_AUTHORITY.md)。

## Repository 導航

| 路徑 | 用途 |
|---|---|
| `project_a/`, `project_a_ingress/` | Case contract、policy 與 authenticated ingress |
| `project_a_capture_service/` | loopback-only read-only capture service |
| `project_a_analysis/` | Case store、analysis worker、Console 與 durable outputs |
| `project_a_simulation/` | OS-temporary、明確標示的手動驗收模擬 |
| `contracts/` | versioned schema 與 compatibility rules |
| `tests/` | focused、integration 與 regression tests |
| `docs/` | current authority、runbooks、contracts、evidence 與歷史文件 |

## 安全提醒

- 使用 Python 3.11 與 pinned dependencies。
- Active Case database 只可使用明確授權的 `storage/project_a_case.db`；`storage/project_a.db` 是歷史唯讀 evidence。
- 不要把 credentials、browser profile、`.env`、token 或 production database 複製到其他 clone。
- 不要用舊的 `docs/runbook.md` 啟動 Project A；它屬於已隔離 M0。
- 綠色 preflight 只代表檢查通過，不代表獲准交易、啟用 provider 或發送外部通知。
