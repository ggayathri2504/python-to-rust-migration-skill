---
name: python-to-rust-migration
description: Convert a Python backend (FastAPI, Flask, Django, workers, libraries) to Rust and prove it behaves the same, using the running Python system as the oracle and nested verification loops. Use whenever someone asks to port, rewrite, migrate or convert Python services or modules to Rust, to check parity between a Python and a Rust implementation, to shadow-test a rewrite, or to debug why a Rust port behaves differently from the Python original, even if they never say "verification".
---

# Python to Rust migration with verification loops

Writing the Rust is the quick part. Earning trust that it behaves like the Python is the slow part. With AI coding agents, a first version of the core path can appear in days, yet still pass most of its tests while matching only a fraction of real production inputs, because tests cover what someone thought of and traffic does not. So build the verifier first, and treat "done" as something the verifier and a human decide, not something you announce.

## Ground rules

These protect the verification signal. A loop that can edit its own judge proves nothing.

1. **Port what Python does, not what it should do.** Never guess behaviour: run the Python and look. Keep its bugs and log them in `migration/MEMORY.md` for a human to decide on later.
2. **Do not edit the oracle to get a pass.** Python source, cases, normalizers, expected values and assertions change only with human approval. The case set is locked by hash.
3. **Do not fake a match.** No hardcoded outputs, copied-in data that production fetches from a service, or special-casing of test inputs. Matching output is necessary, not sufficient.
4. **Report what was checked, not more.** "412/412 cases match across 18 of 23 routes" is a result. "Migration complete" is not.
5. **Humans own the gates:** the plan, intended differences, new normalizers, merges, and anything touching production.

## Workflow

Keep all state in `migration/` in the repo, so a fresh agent or a restarted job can resume: `inventory.md`, `parity.json`, `cases/`, `LEDGER.md`, `MEMORY.md`. Read `LEDGER.md` and `MEMORY.md` before doing anything.

### Phase 0: Discover
Map every entry point (routes, consumers, cron jobs), and for each: inputs, outputs, side effects (DB writes, billing, queues, external calls), sources of nondeterminism, and dependencies with no obvious Rust equivalent. Write `migration/inventory.md` and `migration/routes.json` (a JSON list of route names). Copy `assets/MEMORY.template.md` to `migration/MEMORY.md`.

### Phase 1: Decide scope (human gate)
Measure where CPU and latency actually go. Present: full rewrite, service by service, or hot path via PyO3. A partial rewrite can be undone by boundary crossings: if every request or chunk of data crosses the Python/Rust boundary several times, the overhead can eat most of the gain. Agree what "parity" means, what may differ, and the performance target. Stop for approval.

### Phase 2: Build the verifier before porting
Read `references/verification.md`. Add checkpoints on both sides (validate, resolve settings, build payload, call dependency, serialize response), stub or record dependencies, collect cases, then:

```bash
python migration/scripts/parity.py selftest --config migration/parity.json
python migration/scripts/parity.py lock     --config migration/parity.json   # after human review of cases
```

`scripts/` means this skill's folder: copy it to `migration/scripts/` so CI and other agents can run it, and run commands from the repo root. List the adapters in `locked_files` so editing them breaks the lock. In `assets/parity.example.json`, delete the sample normalizer unless you need it.

`selftest` runs Python against itself. If Python does not match Python, the signal is noise; fix that first.

### Phase 3: Port in slices
Read `references/porting-rules.md` first. Take one vertical slice (one route, or one pipeline stage) at a time, leaf logic before handlers. Port its tests and add cases for it before moving on.

### Phase 4: Inner loop (seconds, local, autonomous)

```
run parity -> pick the largest fingerprint group at the EARLIEST step
  -> state a hypothesis -> write a case that reproduces that fingerprint
  -> confirm it fails -> fix the Rust -> rerun the case, then everything
  -> add a regression test -> record in LEDGER.md and MEMORY.md
```

```bash
(cd rust && cargo build --release) && python migration/scripts/parity.py run --config migration/parity.json
```

- Fix earliest differences first: they hide later ones. Expect new groups to appear after a fix.
- If the case does not reproduce the fingerprint, the hypothesis is wrong. Do not edit code on it.
- After 5 failed hypotheses on one group, stop, write what you ruled out in `LEDGER.md`, and escalate.
- A fix that needs missing infrastructure (a service client, say) is recorded as a known blocker and linked to later groups. Do not work around it.

### Phase 5: Gate each slice
All must pass before a slice is called verified:

```bash
(cd rust && cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test && cargo build --release)
python migration/scripts/parity.py run --config migration/parity.json --require-lock
python migration/scripts/audit_tests.py --python tests/ --rust rust/
python migration/scripts/drift_check.py --base origin/main --python app/ --rust rust/
```

Adjust paths and the base branch to the repo. Always rebuild before `parity.py`, or it may pass a stale binary. `drift_check.py` sees committed changes only; without git, report it as not run.

Then get an independent review: a separate agent or person who gets the diff and the Python, not your reasoning. Ask it to find behaviour differences, weakened tests and shortcuts. Add what it finds as cases. If no independent reviewer is available, report the review as not run.

### Phase 6: Outer loop (hours to days, production)
Local cases are only requests someone thought of. Read `references/production.md` before shadowing or rollout. Needs explicit human approval; propose the plan, do not deploy on your own. A group closes only when its fingerprint is gone from shadowed traffic on the new build; if it remains, go back to Phase 4.

### Phase 7: Memory loop (continuous)
Every review correction or repeated mistake becomes three things: a rule in `MEMORY.md`, a search for the same mistake elsewhere, and a test or lint that fails if it returns. While Python keeps changing, parity is a moving target: run `drift_check.py` in CI and re-record cases (with approval) when Python behaviour changes on purpose.

## Report format

```
## Slice: <name>   Status: ported | verified locally | verified in shadow | blocked
- Parity: <matched>/<total> cases, <routes covered>/<routes total> routes
- Gates: fmt, clippy, tests, lock, test audit, drift (pass/fail/not run)
- Open fingerprint groups: <step, count, hypothesis>
- Intended differences (approved by): ...
- Not verified: ...
- Needs a human: ...
```

## Running with multiple agents
One coordinator triages fingerprint groups and assigns one worker per group, each in its own worktree or sandbox with both codebases. `LEDGER.md` records owner, status, evidence and PR. Under an orchestrator such as Temporal, make each loop iteration one activity and keep state in these files or the workflow history, not in an agent's context.