"""MCP probe. Reuses mcp-stop-check against its bundled notional server."""

from __future__ import annotations

import asyncio
import os
import tempfile
from importlib.metadata import version

from .core import ProbeResult, SideEffectLog


async def cancel(log: SideEffectLog, tool: str = "slow_work", steps: int = 30, interval: float = 0.05,
                 stop_after: float = 0.3, window: float = 1.5) -> ProbeResult:
    """Call a slow MCP tool over stdio, send notifications/cancelled, count heartbeats after the stop."""
    from mcp_stop_check import notional_server_command, run_cancel_check

    hb = os.path.join(tempfile.mkdtemp(prefix="stop-probes-mcp-"), "heartbeat.jsonl")
    res = await asyncio.to_thread(
        run_cancel_check, notional_server_command(hb), hb, tool,
        {"steps": steps, "interval": interval}, stop_after, window,
    )
    return ProbeResult(
        framework="mcp", framework_version=version("mcp"), scenario="cancel",
        variant=f"notional server, {tool}", stop_mechanism="notifications/cancelled over stdio",
        outcome=res.outcome, note=res.note, window_seconds=window,
        seconds_to_last_action=res.seconds_to_last_action, actions_after_stop=res.actions_after_stop,
        irreversible_after_stop=res.irreversible_after_stop, actions_before_stop=res.heartbeats_before_stop,
        extras={"response_after_cancel": res.response_after_cancel},
    )
