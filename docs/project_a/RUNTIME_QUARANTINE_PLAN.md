# Runtime quarantine plan — legacy M0 port 8000

Status: **PLAN ONLY / REQUIRES SEPARATE APPROVAL / DO NOT EXECUTE NOW**.

This plan quarantines the already-running legacy M0 service without changing
Project A. It is not a shutdown instruction for the current remediation.

## Recorded inspection baseline

At the 2026-07-26 alignment audit, port `8000` was bound to `0.0.0.0` by
`python.exe` PID `41216`, launched through `uv run --python 3.11
--with-requirements requirements.txt python -m ingest.webhook_server`. Its
`GET /health` response identified it as `{"service":"ingest","phase":1}`.
That module is legacy M0: it parses legacy alerts, writes legacy alert/wake
state, and can use its Telegram/Notion publishers when separately configured.
It is not an active Project A component.

Never reuse these PIDs without a new read-only inspection: PIDs are ephemeral.

## Approval-time procedure

1. Record `Get-NetTCPConnection -State Listen -LocalPort 8000` and resolve the
   exact owning process and command line. Stop if it is not the known legacy M0
   entrypoint.
2. Confirm active Project A needs only capture `127.0.0.1:8765`, CDP `9333`,
   the Analysis Worker, `storage/project_a_case.db`, and the local Console. Confirm
   no current source/runbook/service manager invokes port 8000.
3. Capture before-state evidence: listener/PID, worker heartbeat, capture health
   (authenticated only if separately authorised), DB paths, and disabled-output
   configuration. Do not submit alerts or invoke provider/output paths.
4. Stop only the verified exact listener PID:

   ```powershell
   Stop-Process -Id <verified-port-8000-pid>
   ```

5. Verify port 8000 has no listener, while 8765/9333 and the intended worker
   retain their expected state. Check `storage/project_a_case.db` was not changed by
   the stop except for any independently running worker heartbeat.
6. Preserve process logs and DB timestamps. Demonstrate zero new Telegram,
   Notion, writer, MT5, broker, or order records/output attempts during the
   change. The absence check must use the applicable local logs/outboxes and
   disabled-output configuration; do not send a probe notification.

## Rollback

Only after separate Jones approval to reactivate M0, use the preserved source
with an explicit acknowledgement:

```powershell
$env:M0_PARKED_REACTIVATION_ACK='JONES_APPROVED_M0_REACTIVATION'
uv run --python 3.11 --with-requirements requirements.txt python -m ingest.webhook_server
```

Record the returned listener PID and verify the service is legacy M0 on port
8000. This rollback does not make it part of Project A and does not authorise
notifications or output credentials.
