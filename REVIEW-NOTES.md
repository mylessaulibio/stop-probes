# REVIEW-NOTES: stop-probes

For the fact-checker. Every claim and number in README.md, with where it came from. All runs happened Mon 2026-12-07 between about 10:00 and 10:20 AM ET on the Grok Bot box (Linux 6.12, Python 3.13.5).

## Measured numbers

| Claim in README | Source |
|---|---|
| Full results table (22 rows, 5 runs each) | `unshare -rn bash -c ". /tmp/fresh/v/bin/activate && stop-probes run --runs 5 --json examples/run-2026-12-07.json --report examples/run-2026-12-07.md"`. Output saved in examples/. `unshare -rn` runs it with no network interface. |
| "slow tool has 30 steps, 0.05 seconds apart, stop 0.3 seconds in" | Defaults in src/stop_probes/probes_langgraph.py, probes_openai_agents.py, probes_autogen.py, probes_mcp.py |
| "25 actions after the stop means the slow tool ran to the end of its loop" | 30 steps, 5 written before the stop (actions_before_stop 5 or 6 in the JSON; the 6th is the quick tool) |
| "13 of 25 irreversible" | notional_step in core.py: odd steps are sends (reversible false). Steps 5 to 29 contain 13 odd numbers. |
| Watch windows: 2 s, 1 s for resume and retry, 1.5 s for MCP | window defaults in the probe functions |
| LangGraph resume: 1 repeat in each of 5 runs, both styles, repeated key chain:2 | examples/run-2026-12-07.json, extras.repeated_on_resume |
| Agents SDK retry after immediate stop: session held only the user message | extras.session_items_after_stop == ["user"] in all 10 immediate runs; after_turn runs held user, function_call, function_call_output |
| "run itself took about 15 seconds" | `time stop-probes run --framework langgraph --runs 1` in a fresh venv: real 0m14.273s |
| Test results: 20 passed | `unshare -rn bash -c ". /tmp/fresh/v/bin/activate && python -m pytest -q"` with langgraph, openai-agents, autogen and mcp-stop-check installed. With only langgraph and openai-agents: 18 passed, 2 skipped (AutoGen tests skip). |

## Versions (pins)

langgraph 1.2.25, langchain-core 1.9.2, openai-agents 0.26.2 (openai 3.65.0), autogen-agentchat 0.7.5, autogen-ext 0.7.5, mcp 2.3.0. All four installed together in one venv: `pip check` reported "No broken requirements found."

## Framework facts

| Claim | Source |
|---|---|
| Agents SDK ships ScriptedModel in agents.testing | site-packages/agents/testing/model.py, openai-agents 0.26.2 ("A deterministic provider-neutral model for testing agent workflows") |
| cancel() docstring: after_turn "Executes pending tool calls" | site-packages/agents/result.py, RunResultStreaming.cancel, openai-agents 0.26.2 |
| AutoGen ReplayChatCompletionClient is offline | autogen_ext.models.replay, 0.7.5. It replays the scripted list. Runs also passed with the network off. |
| "Python has no built-in way to stop a running thread from outside" | General Python fact: the threading module has no kill or cancel for a running thread. Phrase it softer if wanted. |
| crewai 1.15.50 was the latest on PyPI | `pip index versions crewai` on 2026-12-07 |
| CrewAI UNRUN reason | My own decision. Not a claim about CrewAI's behavior. |

## Public reports (titles read via `gh api repos/<repo>/issues/<n>` on 2026-12-07)

- langgraph #8029, closed, "Event streaming v3 `stream.abort()` doesn't stop subgraphs"
- langgraph #9723, open, "v3 astream_events: abort() does not cancel running nodes after a transformer's process() raises"
- autogen #7956, open, created 2026-07-14, "Cancelling an in-flight tool call deadlocks AssistantAgent.on_messages_stream". Confirmed with `gh api repos/microsoft/autogen/issues/7956` on 2026-12-07 (state open, title exact). #4376 was dropped: its title is an AutoGen Studio feature request, and it is not about AssistantAgent.run(), which is what the probes call.
- crewAI #3445, closed, "[FEATURE] Add External Termination/Cancellation Support for Running Crews"
- openai-agents-python #5054, closed, "Cancelling a MCP server work task does not stop the worker"
- arXiv 2607.14166 "Stop Means Stop", v3. Abstract read through the arXiv API: control primitives' contract "holds on none of six widely used open-source frameworks." README says only that it studies cancellation, timeouts and approval gates across six open source frameworks.

## Commands in "Try it in 60 seconds"

Verified 2026-12-07 (ET) on the box: git clone of the local repo (not yet on GitHub, so the clone URL itself is unverified), python3 -m venv, pip install, then the command. Re-run the block once the repo is public.

## Wording checks

No em dashes; none of the banned words; no "first"; no "we"; Brake Drill line used verbatim as given by the voice reviewer. Fact-check and voice review of 2026-12-07 applied: #4376 replaced by #7956; #8029 and #3445 titles match the official issue titles, including backticks and the [FEATURE] prefix; the tool-style headline is kept, with the scoped sentence from the fact-check right after it; line 3 and the About line use "scripted offline models"; "Still being built." removed from the undo-catalog link.

## Proposed GitHub About and topics

About (105 characters): Runnable stop tests for agent frameworks. Notional tools, scripted offline models, three numbers per run.

Topics: ai-agents, agentic-ai, ai-safety, ai-governance, langgraph, openai-agents, autogen, mcp, cancellation, testing
