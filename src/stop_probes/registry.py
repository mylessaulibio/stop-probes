"""Which probes exist, and which are UNRUN with a reason."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class Probe:
    framework: str
    scenario: str
    module: str          # python module that must import for the probe to run
    fn: str              # "module:function" inside stop_probes
    variants: list[dict[str, Any]]


STYLES = [{"style": "async"}, {"style": "sync"}]
AGENT_MODES = [{"style": s, "mode": m} for s in ("async", "sync") for m in ("immediate", "after_turn")]

PROBES: list[Probe] = [
    Probe("langgraph", "sibling", "langgraph", "probes_langgraph:sibling", STYLES),
    Probe("langgraph", "subgraph", "langgraph", "probes_langgraph:subgraph", STYLES),
    Probe("langgraph", "resume", "langgraph", "probes_langgraph:resume", STYLES),
    Probe("openai-agents", "sibling", "agents", "probes_openai_agents:sibling", AGENT_MODES),
    Probe("openai-agents", "subagent", "agents", "probes_openai_agents:subagent", AGENT_MODES),
    Probe("openai-agents", "retry", "agents", "probes_openai_agents:retry", AGENT_MODES),
    Probe("autogen-agentchat", "sibling", "autogen_agentchat", "probes_autogen:sibling", STYLES),
    Probe("mcp", "cancel", "mcp_stop_check", "probes_mcp:cancel",
          [{"tool": "slow_work"}, {"tool": "slow_work_blocking"}]),
]

# Scenarios this version meant to cover and didn't. Each says why.
UNRUN: list[dict[str, str]] = [
    {"framework": "autogen-agentchat", "scenario": "subagent",
     "reason": "Not built in this version. Only the sibling probe was written and run for AutoGen."},
    {"framework": "autogen-agentchat", "scenario": "retry",
     "reason": "Not built in this version. Only the sibling probe was written and run for AutoGen."},
    {"framework": "crewai", "scenario": "sibling, subagent, retry",
     "reason": ("Not built in this version. A CrewAI probe needs a scripted offline model and a stop call "
                "for a running crew. Neither was confirmed for crewai 1.15.50 on 2026-12-07.")},
    {"framework": "mcp", "scenario": "revoke",
     "reason": "See mcp-stop-check: over stdio there's no session token to revoke."},
]


def available(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def load(fn: str) -> Callable[..., Any]:
    import importlib

    mod, name = fn.split(":")
    return getattr(importlib.import_module(f"stop_probes.{mod}"), name)
