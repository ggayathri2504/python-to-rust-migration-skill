#!/usr/bin/env python3
"""Differential parity check: Python (oracle) against Rust. Standard library only.

  parity.py selftest|lock|run --config migration/parity.json [--require-lock] [--show-content]

Relative cases_dir, routes_file and report paths resolve against the config's folder.
Commands in "cmd" run from the current directory.
Exit codes: 0 pass, 1 mismatch or incomplete coverage, 2 setup or harness error.
"""
import argparse, hashlib, json, re, subprocess, sys, urllib.error, urllib.request
from pathlib import Path


class HarnessError(Exception):
    pass


def load(config_path):
    base = Path(config_path).resolve().parent
    cfg = json.loads(Path(config_path).read_text())
    for rule in cfg.get("normalize", []):
        if not rule.get("reason", "").strip() or not rule.get("step"):
            raise HarnessError("every normalize rule needs a step and a reason")
    files = sorted((base / cfg.get("cases_dir", "cases")).glob("*.json"))
    if not files:
        raise HarnessError("no cases found; zero cases is not a pass")
    cases = [json.loads(f.read_text()) for f in files]
    ids = [c.get("id") for c in cases]
    if None in ids or len(set(ids)) != len(ids):
        raise HarnessError("each case needs a unique id")
    return base, cfg, files, cases


def digest(config_path, base, cfg, files):
    paths = [Path(config_path).resolve(), *files]
    if cfg.get("routes_file"):
        paths.append(base / cfg["routes_file"])
    for pattern in cfg.get("locked_files", []):
        matched = sorted(base.glob(pattern))
        if not matched:
            raise HarnessError(f"locked_files pattern matches nothing: {pattern}")
        paths.extend(matched)
    h = hashlib.sha256()
    for p in paths:
        data = p.read_bytes()
        h.update(f"{p.name}:{len(data)}:".encode() + data)
    return h.hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def observe(side, case, cfg):
    """Return {(step, piece): bytes} for one case on one side."""
    timeout = cfg.get("timeout_seconds", 30)
    inp = case["input"]
    out = {}
    if "cmd" in side:
        p = subprocess.run(side["cmd"], input=json.dumps(inp).encode(),
                           capture_output=True, timeout=timeout)
        if p.returncode != 0:
            raise HarnessError(f"adapter exited {p.returncode}")
        for c in json.loads(p.stdout)["checkpoints"]:
            v = c["value"]
            if not isinstance(v, str):
                v = json.dumps(v, sort_keys=True)
            key = (c["step"], c.get("piece", 0))
            if key in out:
                raise HarnessError(f"duplicate checkpoint {key}")
            out[key] = v.encode("utf-8", "surrogatepass")
    else:
        body = inp.get("body")
        req = urllib.request.Request(
            side["url"].rstrip("/") + inp.get("path", "/"),
            data=body.encode() if body is not None else None,
            headers=inp.get("headers", {}), method=inp.get("method", "GET"))
        try:
            resp = urllib.request.build_opener(NoRedirect).open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            resp = e
        out[("status", 0)] = str(resp.code).encode()
        for i, name in enumerate(cfg.get("compare_headers", ["content-type"])):
            out[("header:" + name, i)] = (resp.headers.get(name) or "<absent>").encode()
        out[("body", 0)] = resp.read()
    if not out:
        raise HarnessError("no checkpoints emitted")
    return out


def normalize(step, data, cfg):
    for r in cfg.get("normalize", []):
        if r["step"] == step:
            data = re.sub(r["regex"].encode(), r["replace"].encode(), data)
    return data


def first_diff(case, a, b, cfg, show):
    """First differing checkpoint in the oracle's emission order, or None."""
    keys = list(a) + [k for k in b if k not in a]
    for i, key in enumerate(keys):
        x, y = a.get(key), b.get(key)
        if x is not None and y is not None:
            x, y = normalize(key[0], x, cfg), normalize(key[0], y, cfg)
            if x == y:
                if list(b).index(key) == i:
                    continue
                kind = "order"
            else:
                kind = "value"
        else:
            kind = "missing_in_rust" if y is None else "extra_in_rust"
        x, y = x or b"", y or b""
        off = next((n for n, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
        rec = {"case": case["id"], "route": case.get("route", "?"), "step": key[0],
               "piece": key[1], "kind": kind, "first_diff_byte": off,
               "python_len": len(x), "rust_len": len(y)}
        if show:
            lo = max(off - 20, 0)
            rec["python_near"] = x[lo:off + 40].decode("utf-8", "replace")
            rec["rust_near"] = y[lo:off + 40].decode("utf-8", "replace")
        return rec
    return None


def fingerprint(r):
    return (r["route"], r["step"], r["piece"], r["kind"], r["first_diff_byte"],
            r["rust_len"] - r["python_len"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["selftest", "lock", "run"])
    ap.add_argument("--config", required=True)
    ap.add_argument("--require-lock", action="store_true")
    ap.add_argument("--show-content", action="store_true", help="synthetic cases only")
    args = ap.parse_args()
    base, cfg, files, cases = load(args.config)
    lock = base / "parity.lock"

    if args.command == "lock":
        lock.write_text(digest(args.config, base, cfg, files) + "\n")
        print(f"locked {len(cases)} cases")
        return 0
    if args.require_lock:
        if not lock.exists() or lock.read_text().strip() != digest(args.config, base, cfg, files):
            print("FAIL: cases, config, routes or locked files changed since lock (needs human review)")
            return 1

    other = cfg["python"] if args.command == "selftest" else cfg["rust"]
    diffs, errors, over_masked = [], [], []
    for case in cases:
        try:
            a = observe(cfg["python"], case, cfg)
            b = observe(other, case, cfg)
        except Exception as e:  # any failure to observe is a failure of the run
            errors.append({"case": case["id"], "error": f"{type(e).__name__}: {e}"})
            continue
        for (step, _), v in a.items():
            if len(v) > 20 and len(normalize(step, v, cfg)) < len(v) / 2:
                over_masked.append({"case": case["id"], "step": step})
        d = first_diff(case, a, b, cfg, args.show_content)
        if d:
            diffs.append(d)

    uncovered = []
    if cfg.get("routes_file"):
        routes = json.loads((base / cfg["routes_file"]).read_text())
        uncovered = sorted(set(routes) - {c.get("route") for c in cases})

    groups = {}
    for d in diffs:
        groups.setdefault(fingerprint(d), []).append(d)
    ranked = sorted(groups.values(), key=len, reverse=True)
    report = {
        "mode": args.command, "total": len(cases),
        "matched": len(cases) - len(diffs) - len(errors),
        "errors": errors, "uncovered_routes": uncovered, "over_masked": over_masked,
        "groups": [{"count": len(g), "example": g[0], "cases": [d["case"] for d in g][:20]}
                   for g in ranked],
    }
    (base / cfg.get("report", "parity-report.json")).write_text(json.dumps(report, indent=2))
    print(f"{report['matched']}/{len(cases)} matched, {len(groups)} fingerprint groups, "
          f"{len(errors)} errors, {len(uncovered)} routes without cases")
    for g in report["groups"][:10]:
        print(" ", g["count"], "x", json.dumps(g["example"]))
    for e in errors[:10]:
        print("  error", e)
    if uncovered:
        print("  uncovered:", uncovered)
    if over_masked:
        print("  normalizers erase over half of:", over_masked[:5])
    if errors:
        return 2
    return 1 if diffs or uncovered or over_masked else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (HarnessError, OSError, ValueError, KeyError, re.error) as e:
        print(f"HARNESS ERROR: {e!r}")
        sys.exit(2)