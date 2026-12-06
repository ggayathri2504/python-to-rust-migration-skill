# Building the verifier

## Why tests are not enough
- **Coupled tests:** tests that run Python in-process and mock services in memory must be rewritten for Rust, and a rewritten test can check less. Audits of ported tests routinely find weakened assertions. Prefer black-box tests that run unchanged against both versions.
- **Incomplete tests:** 20 on/off options give over a million combinations. Real traffic hits combinations nobody wrote.

## Checkpoints
Compare intermediate results, not only responses. The first step that differs locates the bug. Typical steps: `validate` (accept/reject, error shape), `resolve_config`, `build_payload` (piece by piece), `outbound_calls` (service, method, arguments, order, count), `db_writes`, `response` (status, headers, body), `stream_events`.

Instrument Python with a test-only hook or a thin adapter that calls the real functions. Do not reimplement Python logic in the adapter.

## Adapter contract for scripts/parity.py
Config (see `assets/parity.example.json`): each side is either `cmd` or `url`.

- `cmd`: run once per case. The case's `input` arrives as JSON on stdin. Print one JSON object and exit 0:
  `{"checkpoints": [{"step": "validate", "piece": 0, "value": "ok"}]}`
  Emit `value` as the exact string the code produces. Do not re-serialize it in the adapter; that erases the byte differences you are hunting. A non-string value is canonicalized with sorted keys, so use it only where order and formatting do not matter.
- `url`: `input` is `{"method","path","headers","body"}`. Compared: status, headers named in `compare_headers`, raw body.

Case file: `{"id": "chat-emoji-tool", "route": "POST /chat", "input": {...}}`

## Nondeterminism
Do not compare two live calls to a model, clock or random source. Call once, record, replay the same value to both. Inject clock, IDs and seeds. For an LLM backend, put the scripted reply in the case `input` and have both adapters use a fake model. Compare outbound requests exactly: a model accepts a slightly wrong prompt without any error.

Normalizing (masking) is the last resort, narrowly scoped, with a written reason. Masking a whole reply because it "varies" leaves every bug in it unchecked.

## Side effects
Both versions must never both charge, send or write for real. Stub them and record the intent as a checkpoint.

## Fingerprints
`route | step | piece | first differing byte | length difference`. One bug usually leaves one fingerprint, so thousands of failures collapse into a few groups. Records hold no content unless `--show-content` is passed, which is only for synthetic cases.

## Choosing cases
Start with existing tests, then add: each feature flag alone and in common pairs; every error path; empty, null, missing and wrong-type fields; unicode (emoji, combining marks, U+2028, NUL); big ints, floats like 1e-7 and -0.0; large payloads; timeouts and failing dependencies; retries and concurrency. Property-based generation (Hypothesis driving both sides) finds what hand-written cases miss. Concurrency, ordering and resource limits are not covered by single-request replay; test them under load.

## Check the checker
- `selftest` must pass (Python equals Python, and normalizers do not erase most of a value).
- Plant one deliberate bug in a scratch copy of the Rust and confirm `run` fails.
- Zero cases, a crash, a timeout or a route with no case is a failure, never a pass.
- `lock` is tamper-evident, not tamper-proof: keep `parity.lock` under code-owner review.