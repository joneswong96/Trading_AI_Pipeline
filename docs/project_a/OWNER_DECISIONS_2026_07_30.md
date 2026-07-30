# Owner decisions — 2026-07-30

These confirmed decisions define the next pure-policy implementation step. They
do not authorise runtime activation, database changes, provider calls, Telegram,
Notion, broker activity, or authentication changes.

- A Case is keyed by `level_id` plus `level_version`. Its fixed window starts at
  the first canonical 1m LIQ touch. A retouch within or at 600 seconds belongs
  to that Case and never resets the clock. A touch after 600 seconds starts a
  new generation and supersedes the former Case for new E1s.
- Every valid LIQ Case receives analysis. Normal product states are `WATCH` or
  `INSUFFICIENT_EVIDENCE`; `EVIDENCE_INVALID` is a technical evidence state,
  not a normal IGNORE recommendation.
- Each material executable E1 may lock an independent hypothetical trade at its
  confirmed-bar close. LONG uses the latest confirmed swing low below entry;
  SHORT uses the latest confirmed swing high above entry. Without one, use
  `WAIT_STRUCTURE` and create no invented trade. TP is exactly 1R and expiry is
  entry time plus 24 hours.
- Caller-provided chronologically ordered finest bars decide outcomes. First TP
  is `WIN`, first SL is `LOSE`, unresolved at expiry is `EXPIRED`, and a single
  smallest bar that reaches both is `AMBIGUOUS`; OHLC ordering is never guessed.
- `LIQ_BASELINE` routes to Sol. Normal `E1_DELTA` routes to Terra. Direction
  reversal, source conflict, or invalid evidence routes once to `SOL_REVIEW`;
  no recursive handoff is permitted.
- Uncalibrated confidence is explicitly labelled **AI ESTIMATE ONLY — NOT A
  CALIBRATED WIN RATE**, and uses the AI direction's `LONG WIN%` or `SHORT WIN%`
  label.
- Pine Script is not implementation authority. Project A may absorb its trading
  concepts only; it does not copy, execute, or depend on the Pine code.
