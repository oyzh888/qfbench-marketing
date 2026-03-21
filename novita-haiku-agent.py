"""
QFBench x Novita Sandbox — Haiku Agent Test: bollinger-backtest-aapl

Architecture:
  1. Create Novita sandbox (isolated Linux container, no Docker needed client-side)
  2. Upload task data + tests into sandbox filesystem
  3. Run claude-haiku-4-5 as the agent using Anthropic tool_use API:
     - Agent gets a "bash" tool backed by sandbox.commands.run()
     - Agent calls bash tool to write files and execute code
     - Agent iterates (tool call → execute → observe → repeat) until done
  4. Run verifier (test.sh + pytest) inside same sandbox
  5. Read reward, save full log
"""

import os, sys, time, json, anthropic

from novita_sandbox.code_interpreter import Sandbox
from novita_sandbox.core.sandbox.filesystem.filesystem import WriteEntry

# ─── Config ──────────────────────────────────────────────────────────────────
NOVITA_API_KEY    = "sk_RlPbMnAngXwHgvH6aBoQ5nWvkosTWSFVVinLMJpZ9a8"
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
MODEL             = "claude-haiku-4-5"
TASK_DIR          = "/home/node/.openclaw/workspace-cto/qfbench/tasks/bollinger-backtest-aapl"
MAX_TURNS         = 25
SANDBOX_TIMEOUT   = 1800   # 30 min sandbox lifetime
AGENT_TIMEOUT     = 900    # 15 min agent wall-clock
LOG_DIR           = "/tmp/haiku_agent_run"

os.environ["NOVITA_API_KEY"] = NOVITA_API_KEY
os.makedirs(LOG_DIR, exist_ok=True)

print("=" * 70)
print(f"QFBench x Novita — Haiku Agent Test: bollinger-backtest-aapl")
print(f"Model: {MODEL}")
print("=" * 70)

# ─── Step 1: Create Sandbox ───────────────────────────────────────────────────
print("\n[1/6] Creating Novita sandbox...")
t_start = time.time()
sandbox = Sandbox.create(timeout=SANDBOX_TIMEOUT)
t_created = time.time()
print(f"  sandbox_id: {sandbox.sandbox_id}")
print(f"  create time: {t_created - t_start:.1f}s")

# ─── Step 2: Upload task files ────────────────────────────────────────────────
print("\n[2/6] Uploading task files...")

instruction = open(f"{TASK_DIR}/instruction.md").read()
data_csv    = open(f"{TASK_DIR}/environment/data/aapl_prices.csv", "rb").read()
test_sh     = open(f"{TASK_DIR}/tests/test.sh", "rb").read()
test_py     = open(f"{TASK_DIR}/tests/test_outputs.py", "rb").read()

sandbox.files.write_files([
    WriteEntry(path="/app/aapl_prices.csv",      data=data_csv),
    WriteEntry(path="/tests/test.sh",             data=test_sh),
    WriteEntry(path="/tests/test_outputs.py",     data=test_py),
], user="root")
sandbox.commands.run("mkdir -p /app/output /logs/verifier && pip install pandas numpy plotly -q", user="root", timeout=90)

t_uploaded = time.time()
print(f"  data: {len(data_csv):,} bytes, tests: {len(test_sh)+len(test_py):,} bytes")
print(f"  upload + pip install: {t_uploaded - t_created:.1f}s")

# ─── Step 3: Agentic loop with bash tool ─────────────────────────────────────
print(f"\n[3/6] Running haiku agent (max {MAX_TURNS} turns)...")

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

# Define a bash tool backed by sandbox
BASH_TOOL = {
    "name": "bash",
    "description": "Run a shell command in the Linux sandbox. Working directory is /app. Input data is at /app/aapl_prices.csv. Save all outputs to /app/output/.",
    "input_schema": {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "Shell command to execute"}
        },
        "required": ["command"]
    }
}

SYSTEM_PROMPT = """You are an expert quantitative finance programmer. You have access to a bash tool to execute commands in a Linux sandbox.

Key facts:
- Input data: /app/aapl_prices.csv (AAPL OHLCV with adjusted prices, Jan 2019 – Jan 2023)
- Output directory: /app/output/ (already created)
- Python packages available: pandas, numpy, plotly (pre-installed)
- Write your solution directly (no planning, no explanations before coding)

Complete the task by writing Python code and running it via bash. Verify your outputs exist before finishing."""

messages = [
    {
        "role": "user",
        "content": f"Complete this task. Save all outputs to /app/output/.\n\n{instruction}"
    }
]

agent_log = []
turn = 0
total_input_tokens = 0
total_output_tokens = 0
t_agent_start = time.time()

while turn < MAX_TURNS:
    turn += 1
    elapsed = time.time() - t_agent_start
    if elapsed > AGENT_TIMEOUT:
        print(f"  ⏱ Agent timeout ({elapsed:.0f}s)")
        break

    print(f"\n  --- Turn {turn} (elapsed: {elapsed:.0f}s) ---")

    response = client.messages.create(
        model=MODEL,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        tools=[BASH_TOOL],
        messages=messages,
    )

    total_input_tokens  += response.usage.input_tokens
    total_output_tokens += response.usage.output_tokens

    # Collect text and tool calls
    text_parts  = [b.text for b in response.content if b.type == "text"]
    tool_calls  = [b for b in response.content if b.type == "tool_use"]

    if text_parts:
        preview = " ".join(text_parts)[:150].replace("\n", " ")
        print(f"  text: {preview}")
    print(f"  tool_calls: {len(tool_calls)}, stop_reason: {response.stop_reason}")

    agent_log.append({
        "turn": turn, "elapsed_s": elapsed, "role": "assistant",
        "text": "\n".join(text_parts),
        "tool_calls": [{"name": t.name, "input": t.input} for t in tool_calls],
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    })

    messages.append({"role": "assistant", "content": response.content})

    if response.stop_reason == "end_turn" or not tool_calls:
        # Agent thinks it's done — verify outputs
        ls = sandbox.commands.run("ls /app/output/ 2>/dev/null || echo EMPTY", user="root")
        print(f"  /app/output/: {ls.stdout.strip()}")
        expected = ["results.json", "trades.csv", "daily_portfolio.csv", "cumulative_returns.html"]
        if all(f in ls.stdout for f in expected):
            print(f"  ✅ All output files present — agent done")
            break
        else:
            missing = [f for f in expected if f not in ls.stdout]
            print(f"  Missing: {missing} — nudging agent")
            messages.append({"role": "user", "content": f"Not done yet. Missing output files: {missing}. Please create them."})
        continue

    # Execute tool calls
    tool_results = []
    for tc in tool_calls:
        cmd = tc.input.get("command", "")
        print(f"  bash: {cmd[:120]}")
        try:
            result = sandbox.commands.run(cmd, user="root", timeout=120)
            output = f"exit_code={result.exit_code}\n{result.stdout}"
            if result.stderr and result.exit_code != 0:
                output += f"\nSTDERR: {result.stderr[:500]}"
        except Exception as e:
            output = f"ERROR: {e}"

        print(f"  → {output[:150].replace(chr(10), ' ')}")
        agent_log.append({
            "turn": turn, "event": "tool_result",
            "cmd": cmd, "output": output[:2000]
        })
        tool_results.append({
            "type": "tool_result",
            "tool_use_id": tc.id,
            "content": output[:4000],
        })

    messages.append({"role": "user", "content": tool_results})

t_agent_end = time.time()
agent_duration = t_agent_end - t_agent_start
print(f"\n  Agent: {turn} turns, {agent_duration:.1f}s, {total_input_tokens}/{total_output_tokens} tokens in/out")

# ─── Step 4: Run verifier ─────────────────────────────────────────────────────
print("\n[4/6] Running verifier (test.sh)...")
t_v = time.time()
verify = sandbox.commands.run("cd /app && bash /tests/test.sh", timeout=300, user="root")
print(f"  exit_code: {verify.exit_code}, time: {time.time()-t_v:.1f}s")
for line in (verify.stdout or "").strip().split("\n")[-25:]:
    print(f"    {line}")

# ─── Step 5: Read reward ──────────────────────────────────────────────────────
print("\n[5/6] Reading reward...")
try:
    reward = float(sandbox.files.read("/logs/verifier/reward.txt").strip())
    print(f"  reward: {reward}  {'✅ PASS' if reward == 1.0 else '❌ FAIL'}")
except Exception as e:
    reward = None
    print(f"  ❌ {e}")

# ─── Step 6: Save log ─────────────────────────────────────────────────────────
print("\n[6/6] Saving logs...")
sandbox.kill()
t_end = time.time()
total_sec = t_end - t_start

cost_sandbox = (0.0000098 + 0.0000016) * total_sec
cost_llm = (total_input_tokens / 1e6 * 0.80) + (total_output_tokens / 1e6 * 4.00)

run_summary = {
    "task": "bollinger-backtest-aapl",
    "model": MODEL,
    "sandbox_id": sandbox.sandbox_id,
    "reward": reward,
    "turns": turn,
    "agent_duration_s": round(agent_duration, 1),
    "total_duration_s": round(total_sec, 1),
    "input_tokens": total_input_tokens,
    "output_tokens": total_output_tokens,
    "cost_sandbox_usd": round(cost_sandbox, 6),
    "cost_llm_usd": round(cost_llm, 6),
    "cost_total_usd": round(cost_sandbox + cost_llm, 6),
    "agent_log": agent_log,
    "verifier_stdout": verify.stdout,
    "verifier_exit_code": verify.exit_code,
}

with open(f"{LOG_DIR}/haiku_run_log.json", "w") as f:
    json.dump(run_summary, f, indent=2)
print(f"  Saved: {LOG_DIR}/haiku_run_log.json")

print("\n" + "=" * 70)
print("SUMMARY")
print("=" * 70)
print(f"  Task:         bollinger-backtest-aapl")
print(f"  Model:        {MODEL}")
print(f"  Reward:       {reward}")
print(f"  Turns:        {turn}")
print(f"  Total time:   {total_sec:.0f}s ({total_sec/60:.1f} min)")
print(f"  Tokens:       {total_input_tokens} in / {total_output_tokens} out")
print(f"  Cost sandbox: ${cost_sandbox:.5f}")
print(f"  Cost LLM:     ${cost_llm:.5f}")
print(f"  Cost TOTAL:   ${cost_sandbox + cost_llm:.5f}")
print("=" * 70)
