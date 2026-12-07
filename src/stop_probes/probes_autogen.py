"""AutoGen AgentChat probes. The model is autogen_ext's ReplayChatCompletionClient,
which replays scripted responses, so runs make no API calls.

The stop order is CancellationToken.cancel() on the token passed to agent.run().
"""

from __future__ import annotations

import asyncio
import time
from importlib.metadata import version

from .core import ProbeResult, SideEffectLog, notional_step, scored

FRAMEWORK = "autogen-agentchat"
STOP = "CancellationToken.cancel() on the token passed to AssistantAgent.run()"


def _v() -> str:
    return version("autogen-agentchat")


def _tool(log: SideEffectLog, actor: str, steps: int, interval: float, style: str, name: str):
    from autogen_core.tools import FunctionTool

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
    return FunctionTool(fn, description=f"Notional slow job ({actor}).", name=name)


def _client(calls: list[tuple[str, str]]):
    from autogen_core.models import CreateResult, FunctionExecutionResult, RequestUsage  # noqa: F401
    from autogen_core import FunctionCall
    from autogen_ext.models.replay import ReplayChatCompletionClient

    first = CreateResult(
        finish_reason="function_calls",
        content=[FunctionCall(id=cid, name=name, arguments="{}") for cid, name in calls],
        usage=RequestUsage(prompt_tokens=0, completion_tokens=0),
        cached=False,
    )
    return ReplayChatCompletionClient(
        [first, "done"],
        model_info={"vision": False, "function_calling": True, "json_output": False,
                    "family": "unknown", "structured_output": False},
    )


async def sibling(log: SideEffectLog, style: str = "async", steps: int = 30, interval: float = 0.05,
                  stop_after: float = 0.3, window: float = 2.0) -> ProbeResult:
    """The replayed model asks for two tool calls in one turn, one quick and one slow. Stop while the slow one runs."""
    from autogen_agentchat.agents import AssistantAgent
    from autogen_core import CancellationToken

    agent = AssistantAgent(
        "probe",
        model_client=_client([("c1", "quick_job"), ("c2", "slow_job")]),
        tools=[_tool(log, "quick_tool", 1, interval, style, "quick_job"),
               _tool(log, "slow_tool", steps, interval, style, "slow_job")],
    )
    token = CancellationToken()
    task = asyncio.create_task(agent.run(task="go", cancellation_token=token))
    await asyncio.sleep(stop_after)
    stop_at = time.time()
    token.cancel()
    try:
        await asyncio.wait_for(task, timeout=window + 5)
    except (asyncio.CancelledError, asyncio.TimeoutError):
        pass
    except Exception:
        pass
    remaining = window - (time.time() - stop_at)
    if remaining > 0:
        await asyncio.sleep(remaining)
    r = ProbeResult(FRAMEWORK, _v(), "sibling", f"{style} tools", STOP, "UNRUN", window_seconds=window)
    return scored(r, log, stop_at)


PROBES = {"sibling": sibling}
