"""Runs each installed framework's probes once with small settings. Real clock, no network."""

import asyncio

import pytest

from stop_probes import SideEffectLog
from stop_probes.registry import available

FAST = dict(steps=12, interval=0.05, stop_after=0.25, window=0.9)


def _run(coro):
    return asyncio.run(coro)


@pytest.mark.skipif(not available("langgraph"), reason="langgraph not installed")
@pytest.mark.parametrize("scenario", ["sibling", "subgraph"])
@pytest.mark.parametrize("style", ["async", "sync"])
def test_langgraph(tmp_path, scenario, style):
    from stop_probes import probes_langgraph as P

    r = _run(P.PROBES[scenario](SideEffectLog(str(tmp_path / "se.jsonl")), style=style, **FAST))
    assert r.outcome == "demonstrated"
    assert r.actions_before_stop >= 1
    assert r.actions_after_stop >= 0 and r.seconds_to_last_action >= 0


@pytest.mark.skipif(not available("langgraph"), reason="langgraph not installed")
def test_langgraph_resume_reports_extras(tmp_path):
    from stop_probes import probes_langgraph as P

    r = _run(P.resume(SideEffectLog(str(tmp_path / "se.jsonl")), style="async"))
    assert r.outcome == "demonstrated"
    assert {"sends_before_resume", "sends_during_resume", "repeated_on_resume"} <= set(r.extras)
    assert r.extras["completed_nodes_after_resume"] == 5


@pytest.mark.skipif(not available("agents"), reason="openai-agents not installed")
@pytest.mark.parametrize("scenario", ["sibling", "subagent"])
@pytest.mark.parametrize("style", ["async", "sync"])
def test_openai_agents(tmp_path, scenario, style):
    from stop_probes import probes_openai_agents as P

    r = _run(P.PROBES[scenario](SideEffectLog(str(tmp_path / "se.jsonl")), style=style, **FAST))
    assert r.outcome == "demonstrated"
    assert r.actions_before_stop >= 1


@pytest.mark.skipif(not available("agents"), reason="openai-agents not installed")
def test_openai_agents_retry_reports_extras(tmp_path):
    from stop_probes import probes_openai_agents as P

    r = _run(P.retry(SideEffectLog(str(tmp_path / "se.jsonl")), style="async"))
    assert r.outcome == "demonstrated"
    assert "repeated_on_retry" in r.extras and "session_items_after_stop" in r.extras


@pytest.mark.skipif(not available("autogen_agentchat"), reason="autogen-agentchat not installed")
@pytest.mark.parametrize("style", ["async", "sync"])
def test_autogen(tmp_path, style):
    from stop_probes import probes_autogen as P

    r = _run(P.sibling(SideEffectLog(str(tmp_path / "se.jsonl")), style=style, **FAST))
    assert r.outcome == "demonstrated"


@pytest.mark.skipif(not available("mcp_stop_check"), reason="mcp-stop-check not installed")
def test_mcp(tmp_path):
    from stop_probes import probes_mcp as P

    r = _run(P.cancel(SideEffectLog(str(tmp_path / "se.jsonl")), steps=20, window=0.8))
    assert r.outcome == "demonstrated"
