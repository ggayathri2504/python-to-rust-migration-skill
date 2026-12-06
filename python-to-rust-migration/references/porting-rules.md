# Python behaviours that a Rust port tends to change

Verify each against your code by running Python; versions and libraries differ.

| Area | Python | Rust trap |
|---|---|---|
| JSON non-ASCII | `json.dumps` escapes by default (`ensure_ascii=True`), emoji become surrogate pairs | `serde_json` writes them raw |
| JSON spacing | default `", "` and `": "` | `serde_json` is compact |
| JSON key order | dicts keep insertion order | `serde_json::Value` sorts keys unless `preserve_order`; `HashMap` is random |
| JSON NaN/Infinity | emitted by default | not representable, becomes null or error |
| Floats | `repr` style: `1e-07`, `1.0` | different exponent formatting |
| Integers | unbounded | overflow; decide checked behaviour and error |
| Division, modulo | `//` and `%` floor | `/` and `%` truncate toward zero |
| `round()` | ties to even | `f64::round` rounds ties away from zero |
| String length, slicing | code points; slices clamp | bytes; slicing can panic |
| `strip`, `lower`, `split` | Unicode rules | check `trim`, `to_lowercase`, `split_whitespace` on edge input |
| Truthiness | `x or default` also replaces 0, "", [] | `unwrap_or` replaces only `None` |
| Missing vs null | often distinct (`model_fields_set`) | `Option<T>` merges them; use a double Option or custom type |
| Validation | Pydantic coerces `"1"` to int in lax mode, ignores extra fields by default | serde rejects the string; match each model's config |
| Error bodies | framework shape (FastAPI 422 `detail` list) | clients parse it; reproduce it |
| Datetimes | `isoformat()` gives `+00:00`, naive values exist | chrono may print `Z` |
| Regex | `re` has lookaround and backrefs, Unicode `\d` | `regex` crate lacks the former |
| Sorting | `sorted` is stable | `sort_unstable` is not |
| Exceptions | broad `except` swallows and continues | `?` aborts; preserve fallbacks |
| Defaults | mutable defaults and module globals persist state | decide shared state explicitly |
| HTTP framework | header casing, trailing-slash redirects, body limits, timeouts | configure Axum/Actix to match |
| Async | one event loop, `await` points only | true parallelism exposes races; blocking calls stall Tokio workers |

## Dependencies
For each Python library choose: a Rust crate (verify behaviour), call the service that owns it, keep it in Python behind PyO3 or RPC, or reimplement. Tokenizers, ORMs, shared internal libraries, logging and metrics are the usual hard ones. List them in the inventory; observability is part of parity.

## Rust conventions
No `unwrap`/`expect`/panic on request paths. No `unsafe` without approval. Typed errors mapped to the Python responses. Every mismatch fixed gets a test that fails on the old code.