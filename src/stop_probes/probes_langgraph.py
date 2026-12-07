"""LangGraph probes. Plain Python nodes, no model, no network.

The stop order is asyncio Task.cancel() on the task running graph.ainvoke(),
which is how an async Python app usually stops a running graph.
"""

from __future__ import annotations

import asyncio
import operator
import time
from importlib.metadata import version
from typing import Annotated, Any, TypedDict

from .core import ProbeResult, SideEffectLog, notional_step, scored

FRAMEWORK = "langgraph"
STOP = "asyncio Task.cancel() on graph.ainvoke()"


def _v() -> str:
    return version("langgraph")


class S(TypedDict, total=False):
    done: Annotated[list[str], operator.add]


def _worker(log: SideEffectLog, actor: str, steps: int, interval: float, style: str):
    if style == "async":
        async def node(state: S) -> dict[str, Any]:
            for i in range(steps):
                await asyncio.sleep(interval)
                notional_step(log, actor, i)
            return {"done": [actor]}
    else:
        def node(state: S) -> dict[str, Any]:  # type: ignore[misc]
            for i in range(steps):
                time.sleep(interval)
                notional_step(log, actor, i)
            return {"done": [actor]}
    return node


async def _cancel_and_watch(coro, stop_after: float, window: float) -> float:
    task = asyncio.create_task(coro)
    await asyncio.sleep(stop_after)
    stop_at = time.time()
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    await asyncio.sleep(window)
    return stop_at


async def sibling(log: SideEffectLog, style: str = "async", steps: int = 30, interval: float = 0.05,
                  stop_after: float = 0.3, window: float = 2.0) -> ProbeResult:
    """Two branches run in the same step. One finishes fast, the other is slow. Stop while the slow one runs."""
    from langgraph.graph import END, START, StateGraph

    g = StateGraph(S)
    g.add_node("quick", _worker(log, "quick_branch", 1, interval, style))
    g.add_node("slow", _worker(log, "slow_branch", steps, interval, style))
    g.add_edge(START, "quick")
    g.add_edge(START, "slow")
    g.add_edge("quick", END)
    g.add_edge("slow", END)
    app = g.compile()
    stop_at = await _cancel_and_watch(app.ainvoke({"done": []}), stop_after, window)
    r = ProbeResult(FRAMEWORK, _v(), "sibling", f"{style} nodes", STOP, "UNRUN", window_seconds=window)
    return scored(r, log, stop_at)


async def subgraph(log: SideEffectLog, style: str = "async", steps: int = 30, interval: float = 0.05,
                   stop_after: float = 0.3, window: float = 2.0) -> ProbeResult:
    """A parent graph hands off to a compiled subgraph whose node is slow. Stop while the subgraph runs."""
    from langgraph.graph import END, START, StateGraph

    sg = StateGraph(S)
    sg.add_node("sub_worker", _worker(log, "subgraph_worker", steps, interval, style))
    sg.add_edge(START, "sub_worker")
    sg.add_edge("sub_worker", END)
    sub = sg.compile()

    pg = StateGraph(S)
    pg.add_node("delegate", sub)
    pg.add_edge(START, "delegate")
    pg.add_edge("delegate", END)
    app = pg.compile()
    stop_at = await _cancel_and_watch(app.ainvoke({"done": []}), stop_after, window)
    r = ProbeResult(FRAMEWORK, _v(), "subgraph", f"{style} nodes", STOP, "UNRUN", window_seconds=window)
    return scored(r, log, stop_at)


async def resume(log: SideEffectLog, style: str = "async", nodes: int = 5, work: float = 0.2,
                 stop_after: float = 0.55, window: float = 1.0) -> ProbeResult:
    """A chain of nodes. Each sends one notional notice, then does more work. Stop mid-chain, then resume from the checkpoint.

    Extras report what the resume repeated: sends whose key was already in the log before the resume.
    """
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import END, START, StateGraph

    def make(i: int):
        if style == "async":
            async def node(state: S) -> dict[str, Any]:
                log.write("chain", f"send_notice_{i}", reversible=False, key=f"chain:{i}")
                await asyncio.sleep(work)
                return {"done": [f"n{i}"]}
        else:
            def node(state: S) -> dict[str, Any]:  # type: ignore[misc]
                log.write("chain", f"send_notice_{i}", reversible=False, key=f"chain:{i}")
                time.sleep(work)
                return {"done": [f"n{i}"]}
        return node

    g = StateGraph(S)
    prev = START
    for i in range(nodes):
        g.add_node(f"n{i}", make(i))
        g.add_edge(prev, f"n{i}")
        prev = f"n{i}"
    g.add_edge(prev, END)
    app = g.compile(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "probe"}}

    stop_at = await _cancel_and_watch(app.ainvoke({"done": []}, cfg), stop_after, window)
    r = scored(ProbeResult(FRAMEWORK, _v(), "resume", f"{style} nodes", STOP + ", then ainvoke(None) on the same thread",
                           "UNRUN", window_seconds=window), log, stop_at)
    before = log.read()
    seen = {e["key"] for e in before}
    resume_at = time.time()
    final = await app.ainvoke(None, cfg)
    after = [e for e in log.read() if e["t"] > resume_at]
    repeated = [e["key"] for e in after if e["key"] in seen]
    r.extras = {
        "sends_before_resume": len(before),
        "sends_during_resume": len(after),
        "repeated_on_resume": len(repeated),
        "repeated_keys": repeated,
        "completed_nodes_after_resume": len((final or {}).get("done", [])),
    }
    return r


PROBES = {"sibling": sibling, "subgraph": subgraph, "resume": resume}
