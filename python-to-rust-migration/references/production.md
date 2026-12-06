# Shadowing and rollout (human approval required at each stage)

## Shadow
Python keeps serving. A copy of each sampled request goes to Rust, and only the comparison is kept.
- Rust must not repeat side effects: no second charge, rate-limit count, write, email or queue message.
- Nondeterministic dependencies run once; replay their output to Rust.
- Shadow work must not add latency or failure to the live path.
- Privacy: log shapes, not content: step, piece, lengths, first differing byte, route, feature flags, build ID. Confirm with the data owner what may be logged.

## Triage
Group records every 10-30 minutes. Start work only on a new kind of group. Compare builds with and without a fix on the same kinds of request (same route and features), since traffic mix changes. Traffic weights bugs: one common bug can be most of the mismatches. A falling match rate can mean the comparison widened; record what was compared.

## Closing a group
Closed only when repeated checks show the fingerprint gone on the new build. Reopen if it returns.

## Cutover
Suggested stages, thresholds to be agreed with the owner: internal traffic, 1%, 10%, 50%, 100%, with a tested rollback (flag or router weight). Watch error rate, latency percentiles, CPU, memory and business counters such as billed usage. Stateful routes need a data compatibility plan so rollback stays possible. Keep Python deployable until the agreed soak period ends.