# Experiment: bollinger-backtest-aapl × claude-haiku-4-5

**Date:** 2026-03-21  
**Platform:** Novita Agent Sandbox  
**Task:** bollinger-backtest-aapl (medium difficulty, backtesting category)  
**Model:** claude-haiku-4-5  

---

## Results

| Metric | Value |
|--------|-------|
| **Reward** | **0.0 ❌ FAIL** |
| Turns | 25 (max reached) |
| Total time | 231s (3.9 min) |
| Tests passed | 21/35 |
| Tests failed | 14/35 |
| LLM tokens | 411,207 in / 23,606 out |
| Cost (sandbox) | $0.00264 |
| Cost (LLM) | $0.42339 |
| **Cost (total)** | **$0.426** |

---

## Failure Analysis

Haiku produced the wrong trade counts and wrong final portfolio values.

| Metric | Haiku output | Oracle (correct) | Diff |
|--------|-------------|-----------------|------|
| num_trades | 8 | 6 | +2 extra trades |
| total_return | -67.9% | -13.9% | very wrong |
| final_capital | $32,049 | $86,055 | way off |
| win_rate | 25% | 16.7% | wrong |
| max_drawdown | 70% | 20% | 3.5× too large |

**Root cause:** Haiku implemented different entry/exit logic than what the oracle uses. The task instruction has multiple interpretable parameters (e.g., trailing stop logic, position sizing approach, exact Bollinger entry/exit conditions), and haiku made different choices that result in different trade counts and drastically different PnL.

This is a good example of a **well-calibrated benchmark task** — the same instruction yields different (wrong) results from haiku vs the reference oracle. The task discriminates.

---

## Agent Behavior Observations

- Haiku correctly used the `bash` tool (Anthropic tool_use API) from Turn 1
- Wrote a complete backtest script on Turn 3, executed it, got results
- Spent turns 4–25 doing extensive self-verification (reading output files, checking HTML, creating summary docs)
- Used 411K input tokens due to long conversation context accumulation
- **Never realized its trade count was wrong** — haiku got 8 trades, didn't know oracle expects 6

---

## Architecture Notes

See `run_agent.py` for the complete implementation. Key points:

### How it works (no Docker required on client side)

```
[This machine]                    [Novita Cloud]
     │                                 │
     ├─ Sandbox.create() ─────────────▶│  Isolated Linux container spins up
     │                                 │  (Python 3.12, pip available)
     │                                 │
     ├─ files.write_files() ──────────▶│  Upload: data CSV + test files
     │                                 │
     ├─ Anthropic API (claude-haiku) ──┤
     │   ↕ tool_use "bash" loop        │
     │   LLM says: run this command    │
     ├─ commands.run(cmd) ────────────▶│  Execute in sandbox
     │◀────────── stdout/stderr ───────┤
     │   feed back to LLM, repeat      │
     │                                 │
     ├─ commands.run(test.sh) ────────▶│  Run pytest verifier
     ├─ files.read(reward.txt) ───────▶│  Read 0 or 1
     └─ sandbox.kill() ───────────────▶│  Cleanup
```

**The key insight:** Novita sandbox IS the Docker container. We don't need to build/push Docker images. We just create a sandbox and upload files directly. The sandbox has its own isolated filesystem, Python, and can install packages via pip.

### API pattern for tool_use agent

```python
# Define bash tool
BASH_TOOL = {"name": "bash", "input_schema": {"properties": {"command": {"type": "string"}}}}

# Agentic loop
while turns < MAX_TURNS:
    response = client.messages.create(model=MODEL, tools=[BASH_TOOL], messages=messages)
    
    for tool_call in [b for b in response.content if b.type == "tool_use"]:
        result = sandbox.commands.run(tool_call.input["command"], user="root")
        # Feed stdout back to LLM as tool_result
    
    if response.stop_reason == "end_turn":
        break
```

---

## Files

- `run_agent.py` — complete agent runner script
- `run_log.json` — full conversation log with all tool calls and outputs
