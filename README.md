# python-to-rust-migration

An agent skill for migrating a Python backend to Rust and **proving the Rust behaves like the Python**.

AI coding agents can generate a Rust port in days. The slow part is trusting it: tests only cover cases someone thought of, ported tests can quietly get weaker, and a live Python system keeps changing while you port. This skill puts the verification first. The running Python system is the reference ("oracle"), and the agent works inside loops that compare the two.

> Status: early, and tested only on small toy examples. It has not been run on a real production backend (web frameworks, databases, Rust libraries). Treat it as a starting point, and expect to adapt it.

## What it does

1. **Discover** the entry points, side effects, nondeterminism and hard dependencies.
2. **Decide scope** (full rewrite, service by service, or hot path only) at a human approval gate.
3. **Build the verifier before porting:** checkpoints on both sides, recorded cases, and a locked case set.
4. **Port in slices**, using a table of Python behaviours that commonly change in Rust (JSON escaping, rounding, floor division, missing vs null, and more).
5. **Inner loop:** run both versions, group mismatches by fingerprint, fix the earliest difference first, add a regression test.
6. **Gate each slice:** fmt, clippy, tests, parity, test audit, drift check, independent review.
7. **Outer loop:** shadow production traffic and roll out in stages (guidance only; needs human approval).
8. **Memory loop:** every correction becomes a rule, a search for the same mistake, and a test.

Ground rules built into the skill: port what Python actually does (run it, don't guess), never edit the oracle to get a pass, never fake a match, report only what was checked, and leave plan, intended differences, merges and production changes to humans.

## Repository layout

```
SKILL.md                      workflow, ground rules, report format
references/
  verification.md             checkpoints, adapter contract, nondeterminism, case design
  porting-rules.md            Python-to-Rust behaviour traps
  production.md               shadowing, triage, cutover
assets/
  parity.example.json         sample config for the parity script
  MEMORY.template.md          template for the migration memory file
scripts/
  parity.py                   differential check, fingerprint grouping, case lock
  audit_tests.py              flags missing, ignored or weaker ported tests
  drift_check.py              fails when Python changed and Rust did not
```

The scripts use only the Python standard library.

## Install

**Agents that support skills (a folder with `SKILL.md`):** copy this folder into the agent's skills directory, for example `.claude/skills/python-to-rust-migration/` in a project, then ask the agent to migrate or check parity of a Python service.

**Other agents:** point the agent's instructions at `SKILL.md` and let it read the `references/` files when told to.

## Quick start (in the repo being migrated)

```bash
mkdir -p migration && cp -r path/to/skill/scripts migration/scripts
cp path/to/skill/assets/MEMORY.template.md migration/MEMORY.md
cp path/to/skill/assets/parity.example.json migration/parity.json
```

1. Write an adapter for each side that prints checkpoints as JSON (contract in `references/verification.md`), and add cases under `migration/cases/`.
2. Check the checker, then lock the cases after human review:

```bash
python migration/scripts/parity.py selftest --config migration/parity.json
python migration/scripts/parity.py lock     --config migration/parity.json
```

3. After each Rust change, rebuild and compare:

```bash
(cd rust && cargo build --release)
python migration/scripts/parity.py run --config migration/parity.json --require-lock
python migration/scripts/audit_tests.py --python tests/ --rust rust/
python migration/scripts/drift_check.py --base origin/main --python app/ --rust rust/
```

Exit codes for `parity.py`: `0` all matched, `1` mismatch or incomplete coverage, `2` setup or harness error. Zero cases, a crash or a route with no case is never a pass.

## Known limitations

- `audit_tests.py` matches tests by name and counts assertions. It does not judge whether the assertions are as strong.
- `drift_check.py` looks at committed changes only, and a Rust change does not prove it mirrors the Python one.
- Single-request replay does not cover concurrency, ordering or load. Test those separately.
- The case lock is tamper-evident, not tamper-proof. Keep `parity.lock` under code-owner review.
- Production shadowing and rollout are written as guidance, not tooling.

## Contributing

Issues and pull requests are welcome, especially reports from real migrations: false passes, false failures, and Python-to-Rust behaviour differences missing from `references/porting-rules.md`.
