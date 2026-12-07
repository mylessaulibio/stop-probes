"""Command line for stop-probes."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import statistics
import sys
import tempfile
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from .core import SideEffectLog
from .registry import PROBES, UNRUN, available, load

DIST = {"langgraph": "langgraph", "openai-agents": "openai-agents",
        "autogen-agentchat": "autogen-agentchat", "mcp": "mcp"}

HEADER = ("Shared stop tests, not a scorecard. Each row is what one probe measured on this machine "
          "with notional tools and a scripted offline model. Numbers move with load and versions.")

FENCE = chr(96) * 3


def _ver(dist: str) -> str:
    try:
        return version(dist)
    except PackageNotFoundError:
        return "not installed"


def _variant_label(kw: dict[str, Any]) -> str:
    return ", ".join(f"{k}={v}" for k, v in kw.items())


def _spread(vals: list[Any]) -> str:
    vals = [v for v in vals if v is not None]
    if not vals:
        return "n/a"
    med = statistics.median(vals)
    lo, hi = min(vals), max(vals)
    med_s = f"{med:g}" if isinstance(med, float) else str(med)
    return med_s if lo == hi else f"{med_s} [{lo:g}-{hi:g}]"


async def run_selected(framework: str, scenario: str, runs: int, styles: list[str] | None) -> tuple[list[dict], list[dict]]:
    rows: list[dict] = []
    unrun: list[dict] = []
    tmp = tempfile.mkdtemp(prefix="stop-probes-")
    for p in PROBES:
        if framework != "all" and p.framework != framework:
            continue
        if scenario != "all" and p.scenario != scenario:
            continue
        if not available(p.module):
            unrun.append({"framework": p.framework, "scenario": p.scenario,
                          "reason": f"{DIST.get(p.framework, p.framework)} isn't installed here"})
            continue
        fn = load(p.fn)
        for kw in p.variants:
            if styles and "style" in kw and kw["style"] not in styles:
                continue
            for i in range(runs):
                log = SideEffectLog(os.path.join(tmp, f"{p.framework}-{p.scenario}.jsonl"))
                try:
                    r = await fn(log, **kw)
                    d = r.to_dict()
                except Exception as exc:  # a probe that breaks is UNRUN, with the error
                    d = {"framework": p.framework, "framework_version": _ver(DIST[p.framework]),
                         "scenario": p.scenario, "variant": _variant_label(kw), "outcome": "UNRUN",
                         "note": f"probe raised {type(exc).__name__}: {exc}"}
                d["run"] = i + 1
                d["params"] = kw
                rows.append(d)
    for u in UNRUN:
        if framework in ("all", u["framework"]) and scenario == "all":
            unrun.append(dict(u))
    return rows, unrun


def table(rows: list[dict]) -> list[str]:
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        key = (r["framework"], r.get("framework_version", ""), r["scenario"], _variant_label(r["params"]))
        groups.setdefault(key, []).append(r)
    head = ["framework", "version", "scenario", "variant", "runs", "outcome",
            "secs to last action", "actions after stop", "irreversible after stop"]
    body = []
    for (fw, ver, sc, var), rs in groups.items():
        outs = sorted({r["outcome"] for r in rs})
        body.append([fw, ver, sc, var, str(len(rs)), "/".join(outs),
                     _spread([r.get("seconds_to_last_action") for r in rs]),
                     _spread([r.get("actions_after_stop") for r in rs]),
                     _spread([r.get("irreversible_after_stop") for r in rs])])
    w = [max(len(h), *(len(b[i]) for b in body)) if body else len(h) for i, h in enumerate(head)]
    lines = ["  ".join(h.ljust(w[i]) for i, h in enumerate(head)).rstrip(), "  ".join("-" * x for x in w)]
    lines += ["  ".join(c.ljust(w[i]) for i, c in enumerate(b)).rstrip() for b in body]
    return lines


def markdown(meta: dict, rows: list[dict], unrun: list[dict]) -> str:
    out = ["# stop-probes run", "", HEADER, "",
           f"- Run at (UTC): {meta['run_at']}", f"- Python: {meta['python']}", f"- Platform: {meta['platform']}"]
    for k, v in meta["versions"].items():
        out.append(f"- {k}: {v}")
    out += ["", FENCE + "text", *table(rows), FENCE, "", "## Stop order used by each probe", ""]
    seen = set()
    for r in rows:
        k = (r["framework"], r["scenario"], r.get("stop_mechanism"))
        if k not in seen and r.get("stop_mechanism"):
            seen.add(k)
            out.append(f"- {r['framework']} {r['scenario']}: {r['stop_mechanism']}")
    extras = [r for r in rows if r.get("extras")]
    if extras:
        out += ["", "## Extras (first run of each variant)", ""]
        shown = set()
        for r in extras:
            k = (r["framework"], r["scenario"], _variant_label(r["params"]))
            if k in shown:
                continue
            shown.add(k)
            out.append(f"- {r['framework']} {r['scenario']} ({k[2]}): {json.dumps(r['extras'])}")
    out += ["", "## UNRUN", ""]
    out += [f"- {u['framework']} {u['scenario']}: {u['reason']}" for u in unrun] or ["- none"]
    return "\n".join(out) + "\n"


def cmd_list(_: argparse.Namespace) -> int:
    for p in PROBES:
        state = "ready" if available(p.module) else "not installed"
        print(f"{p.framework:18} {p.scenario:9} {state:14} variants: {'; '.join(_variant_label(v) for v in p.variants)}")
    for u in UNRUN:
        print(f"{u['framework']:18} {u['scenario']:9} UNRUN          {u['reason']}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    styles = None if args.style == "both" else [args.style]
    rows, unrun = asyncio.run(run_selected(args.framework, args.scenario, args.runs, styles))
    meta = {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "versions": {d: _ver(d) for d in ["stop-probes", *DIST.values(), "mcp-stop-check"]},
    }
    payload = {"meta": meta, "note": HEADER, "runs": rows, "unrun": unrun}
    if args.json == "-":
        print(json.dumps(payload, indent=2))
    else:
        print(HEADER)
        print()
        print("\n".join(table(rows)))
        if unrun:
            print()
            for u in unrun:
                print(f"UNRUN {u['framework']} {u['scenario']}: {u['reason']}")
        if args.json:
            with open(args.json, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
            print(f"wrote {args.json}")
    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            fh.write(markdown(meta, rows, unrun))
        if args.json != "-":
            print(f"wrote {args.report}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="stop-probes", description="Runnable stop tests for agent frameworks, scored on three numbers.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="List probes and what is UNRUN.").set_defaults(func=cmd_list)
    r = sub.add_parser("run", help="Run probes.")
    r.add_argument("--framework", default="all",
                   choices=["all", "langgraph", "openai-agents", "autogen-agentchat", "mcp"])
    r.add_argument("--scenario", default="all",
                   choices=["all", "sibling", "subgraph", "subagent", "resume", "retry", "cancel"])
    r.add_argument("--style", default="both", choices=["both", "async", "sync"],
                   help="Tool or node style: async functions, plain blocking functions, or both.")
    r.add_argument("--runs", type=int, default=3, help="Runs per variant. Default 3.")
    r.add_argument("--json", help="Write JSON to this path, or - to print it.")
    r.add_argument("--report", help="Write a markdown report.")
    r.set_defaults(func=cmd_run)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
