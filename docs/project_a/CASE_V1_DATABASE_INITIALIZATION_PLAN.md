# Dedicated Case V1 database initialization plan

Status: **PLAN ONLY / REQUIRES SEPARATE JONES APPROVAL / DO NOT EXECUTE NOW**.

## Authority boundary

- Active Case V1 database: `storage/project_a_case.db`.
- Historical pre-Case evidence: `storage/project_a.db`.
- Capture service database: `storage/project_a_capture_service.db`.

The historical database is read-only evidence. Never rename, migrate, initialize,
or write Case data to it. This plan does not authorize ingress, capture, provider,
notification, TradingView, broker, or order activity.

## Future approved procedure

1. Confirm no Case DB already exists; stop if it does:

   ```powershell
   $runtime='C:\Users\jones.w\TradingSys\trading-auto'
   $caseDb="$runtime\storage\project_a_case.db"
   if (Test-Path -LiteralPath $caseDb) { throw 'Case V1 DB already exists; stop for review' }
   ```

2. Fingerprint the historical DB without opening it for write. Record the result;
   do not copy, rename, migrate, or repair it:

   ```powershell
   Get-FileHash -Algorithm SHA256 "$runtime\storage\project_a.db"
   Get-Item "$runtime\storage\project_a.db" | Select-Object FullName,Length,LastWriteTimeUtc
   ```

3. Confirm provider and all outputs remain disabled in the approved environment.
   Stop if any provider key, output enablement, broker, writer, or order flag is
   present. Do not print secret values.

4. Initialize only the new dedicated DB through the current `AnalysisStore`:

   ```powershell
   Set-Location $runtime
   py -3.11 -c "from project_a_analysis.store import AnalysisStore; AnalysisStore(r'$caseDb')"
   ```

5. Verify `project_a_case_*` schema metadata and required indexes using a
   read-only SQLite connection. Stop if the schema checksum, index list, or
   disabled-output state differs from current authority.

6. Only after the dedicated DB verification, separately approve and start a
   current worker using the command below. It must remain provider-disabled and
   no ingress may be enabled by this action alone.

## Future worker and Console commands

```powershell
python -m project_a_analysis.worker --db C:\Users\jones.w\TradingSys\trading-auto\storage\project_a_case.db --poll-seconds 15
python -m project_a_analysis.console --db C:\Users\jones.w\TradingSys\trading-auto\storage\project_a_case.db health
```

## Rollback boundary

If a future approved initialization or worker start must be rolled back, stop
only the newly verified runtime. Preserve the historical DB untouched. Any
removal of `storage/project_a_case.db` requires separate explicit approval after
the new runtime is stopped and its exact path is re-verified. Never use the
historical DB as a rollback target.
