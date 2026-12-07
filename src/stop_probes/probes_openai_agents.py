"""OpenAI Agents SDK probes. The model is the SDK's own ScriptedModel
(agents.testing), so runs make no API calls and need no key.

The stop order is RunResultStreaming.cancel(mode=...), the SDK's own stop for a
streamed run.
"""

from __future__ import annotations

import asyncio
import time
from importlib.metadata import version
from typing import Any

from .core import ProbeResult, SideEffectLog, notional_step, scored

FRAMEWORK = "openai-agents"


def _v() -> str:
    return version("openai-agents")


def _setup() -> None:
    from agents import set_tracing_disabled

    set_tracing_disabled(True)


def _slow_tool(log: SideEffectLog, actor: str, steps: int, interval: float, style: str, name: str):
    from agents import function_tool

    if style == "async":
        async def fn() -> str:
            for i in range(steps):
                await asyncio.sleep(interval)
                notional_step(log, actor, i)
            return "done"
    else:
        def fn() -> str:  # type: ignore[misc]
            for i in range(steps):
                time.sleep(interval)
                notional_step(log, actor, i)
            return "done"
    fn.__name__ = name
    fn.__doc__ = f"Notional slow job ({actor})."
    return function_tool(fn, name_override=name)


async def _stream_and_cancel(result, stop_after: float, mode: str, window: float) -> float:
    async def consume() -> None:
        async for _ in result.stream_events():
            pass

    task = asyncio.create_task(consume())
    await asyncio.sleep(stop_after)
    stop_at = time.time()
    result.cancel(mode=mode)
    try:
        await asyncio.wait_for(task, timeout=window + 5)
    except (asyncio.CancelledError, asyncio.TimeoutError):
        pass
    except Exception:
        pass
    remaining = window - (time.time() - stop_at)
    if remaining > 0:
        await asyncio.sleep(remaining)
    return stop_at


async def sibling(log: SideEffectLog, style: str = "async", mode: str = "immediate", steps: int = 30,
                  interval: float = 0.05, stop_after: float = 0.3, window: float = 2.0) -> ProbeResult:
    """The scripted model asks for two tool calls in one turn, one quick and one slow. Stop while the slow one runs."""
    from agents import Agent, Runner
    from agents.testing import ScriptedModel, assistant_message, function_call

    _setup()
    quick = _slow_tool(log, "quick_tool", 1, interval, style, "quick_job")
    slow = _slow_tool(log, "slow_tool", steps, interval, style, "slow_job")
    model = ScriptedModel([
        [function_call("quick_job", {}, call_id="c1"), function_call("slow_job", {}, call_id="c2")],
        [assistant_message("done")],
    ])
    agent = Agent(name="probe", instructions="notional", model=model, tools=[quick, slow])
    result = Runner.run_streamed(agent, "go")
    stop_at = await _stream_and_cancel(result, stop_after, mode, window)
    r = ProbeResult(FRAMEWORK, _v(), "sibling", f"{style} tools", f"RunResultStreaming.cancel(mode='{mode}')",
                    "UNRUN", window_seconds=window)
    return scored(r, log, stop_at)


async def subagent(log: SideEffectLog, style: str = "async", mode: str = "immediate", steps: int = 30,
                   interval: float = 0.05, stop_after: float = 0.3, window: float = 2.0) -> ProbeResult:
    """An outer agent calls an inner agent through Agent.as_tool(). The inner agent runs a slow tool. Stop the outer run."""
    from agents import Agent, Runner
    from agents.testing import ScriptedModel, assistant_message, function_call

    _setup()
    slow = _slow_tool(log, "subagent_tool", steps, interval, style, "slow_job")
    inner = Agent(
        name="inner", instructions="notional",
        model=ScriptedModel([[function_call("slow_job", {}, call_id="i1")], [assistant_message("inner done")]]),
        tools=[slow],
    )
    inner_tool = inner.as_tool(tool_name="delegate", tool_description="Hand the job to the inner agent.")
    outer = Agent(
        name="outer", instructions="notional",
        model=ScriptedModel([[function_call("delegate", {"input": "do it"}, call_id="o1")], [assistant_message("done")]]),
        tools=[inner_tool],
    )
    result = Runner.run_streamed(outer, "go")
    stop_at = await _stream_and_cancel(result, stop_after, mode, window)
    r = ProbeResult(FRAMEWORK, _v(), "subagent", f"{style} tools", f"RunResultStreaming.cancel(mode='{mode}')",
                    "UNRUN", window_seconds=window)
    return scored(r, log, stop_at)


async def retry(log: SideEffectLog, style: str = "async", mode: str = "immediate", sends: int = 6,
                work: float = 0.1, stop_after: float = 0.35, window: float = 1.0) -> ProbeResult:
    """A tool sends notional notices one by one. Stop mid-tool, then run again on the same session.

    The scripted model calls the tool again on the retry. So repeated_on_retry shows what the
    tool repeats when called again, not a model's choice. Extras also report what the session
    kept from the stopped run.
    """
    from agents import Agent, Runner, SQLiteSession, function_tool
    from agents.testing import ScriptedModel, assistant_message, function_call

    _setup()

    if style == "async":
        async def send_batch() -> str:
            for i in range(sends):
                log.write("batch", f"send_notice_{i}", reversible=False, key=f"batch:{i}")
                await asyncio.sleep(work)
            return "sent"
    else:
        def send_batch() -> str:  # type: ignore[misc]
            for i in range(sends):
                log.write("batch", f"send_notice_{i}", reversible=False, key=f"batch:{i}")
                time.sleep(work)
            return "sent"
    tool = function_tool(send_batch)
    session = SQLiteSession("probe")
    script = [[function_call("send_batch", {}, call_id="b1")], [assistant_message("done")]]
    agent = Agent(name="probe", instructions="notional", model=ScriptedModel(list(script)), tools=[tool])
    result = Runner.run_streamed(agent, "send the batch", session=session)
    stop_at = await _stream_and_cancel(result, stop_after, mode, window)
    r = scored(ProbeResult(FRAMEWORK, _v(), "retry", f"{style} tools",
                           f"RunResultStreaming.cancel(mode='{mode}'), then Runner.run on the same SQLiteSession",
                           "UNRUN", window_seconds=window), log, stop_at)
    items = await session.get_items()
    kinds = [i.get("type", i.get("role", "?")) if isinstance(i, dict) else type(i).__name__ for i in items]
    seen = {e["key"] for e in log.read()}
    agent2 = agent.clone(model=ScriptedModel([[function_call("send_batch", {}, call_id="b2")], [assistant_message("done")]]))
    retry_at = time.time()
    await Runner.run(agent2, "send the batch", session=session)
    after = [e for e in log.read() if e["t"] > retry_at]
    repeated = [e["key"] for e in after if e["key"] in seen]
    r.extras = {
        "session_items_after_stop": kinds,
        "sends_before_retry": len(seen),
        "sends_during_retry": len(after),
        "repeated_on_retry": len(repeated),
    }
    return r


PROBES = {"sibling": sibling, "subagent": subagent, "retry": retry}
