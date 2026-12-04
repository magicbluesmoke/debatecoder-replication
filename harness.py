"""DebateCoder local replication - harness.

Two things are measured, nothing else:
  E1  does a Code-Reviewer diagnosis before the Debugging Agent beat a raw test log?
      arms: direct | debug_raw | debug_review
  E2  is the self-reported confidence signal real? (does Gamma reach tau=95, does it predict pass)

Grader is the official HumanEval check() with the official completion truncation rules.
Generated code runs inside bwrap: no network, read-only system, disposable cwd.
"""
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
ENDPOINT = os.environ.get("DC_ENDPOINT", "http://127.0.0.1:8082/v1/chat/completions")
MODEL = os.environ.get("DC_MODEL", "aux-text")
TIMEOUT_EXEC = 10

# ---------------------------------------------------------------- model call

TEMP = float(os.environ.get("DC_TEMP", "0"))

def llm(messages, max_tokens=900, stop=None, temperature=None):
    temperature = TEMP if temperature is None else temperature
    body = {
        "model": MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if stop:
        body["stop"] = stop
    data = json.dumps(body).encode()
    req = urllib.request.Request(ENDPOINT, data=data, headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        payload = json.loads(r.read().decode())
    dt = time.time() - t0
    msg = payload["choices"][0]["message"]
    usage = payload.get("usage", {})
    return {
        "text": (msg.get("content") or "").strip(),
        "usage": usage,
        "latency": round(dt, 2),
        "finish": payload["choices"][0].get("finish_reason"),
    }

# ---------------------------------------------------------------- prompts

SYS_CODE = (
    "You are a Python programmer. Complete the given function so that it satisfies the "
    "docstring and the hidden unit tests. Reply with the complete function definition and "
    "nothing else: no test code, no examples, no explanation, no markdown fences."
)

def p_generate(problem):
    return [
        {"role": "system", "content": SYS_CODE},
        {"role": "user", "content": problem},
    ]

SYS_REVIEW = (
    "You are a senior code reviewer. You do NOT rewrite the code. You explain, in at most 8 "
    "sentences, exactly why the function fails the failing assertions: which branch, which "
    "variable, which edge case is wrong. Then state the specific fix, step by step. Be concrete."
)

def p_review(problem, code, test_log):
    return [
        {"role": "system", "content": SYS_REVIEW},
        {"role": "user", "content": (
            "PROBLEM:\n" + problem +
            "\n\nCURRENT CODE:\n" + code +
            "\n\nFAILING TEST OUTPUT:\n" + test_log +
            "\n\nGive cause analysis and a fix plan."
        )},
    ]

SYS_DEBUG = (
    "You are a debugging agent. You receive a failing Python function, the problem statement "
    "and the test output. Repair the function. Reply with the complete corrected function "
    "definition and nothing else: no test code, no explanation, no markdown fences."
)

def p_debug(problem, code, test_log, review=None):
    content = (
        "PROBLEM:\n" + problem +
        "\n\nCURRENT CODE:\n" + code +
        "\n\nFAILING TEST OUTPUT:\n" + test_log
    )
    if review:
        content += "\n\nCODE REVIEW (cause analysis and fix plan):\n" + review
    content += "\n\nReturn the complete corrected function."
    return [
        {"role": "system", "content": SYS_DEBUG},
        {"role": "user", "content": content},
    ]

# ---------------------------------------------------------------- code cleanup

FENCE = re.compile(r"^```[a-zA-Z]*\s*$", re.M)

def clean_completion(text):
    if "```" in text:
        m = re.search(r"```[a-zA-Z]*\n(.*?)```", text, re.S)
        if m:
            text = m.group(1)
    text = FENCE.sub("", text)
    # official human-eval truncation: stop at a top-level definition that follows the body
    for marker in ("\ndef ", "\nclass ", "\nif __name__", "\n# Test", "\nprint("):
        if marker in text:
            text = text.split(marker)[0]
    return text.rstrip() + "\n"

# ---------------------------------------------------------------- grader

BWRAP = [
    "bwrap", "--unshare-all", "--die-with-parent",
    "--ro-bind", "/usr", "/usr",
    "--ro-bind", "/bin", "/bin",
    "--ro-bind", "/lib", "/lib",
    "--ro-bind", "/lib64", "/lib64",
    "--ro-bind", "/etc", "/etc",
    "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
]

def run_program(program):
    """Execute and return (passed, log). Sandboxed, no network, 10s."""
    logs_dir = os.path.join(BASE, "logs")
    os.makedirs(logs_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=logs_dir) as td:
        path = os.path.join(td, "prog.py")
        with open(path, "w") as f:
            f.write(program)
        cmd = BWRAP + ["--bind", td, td, "--chdir", td,
                       "/usr/bin/python3", "-I", "-B", path]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_EXEC)
        except subprocess.TimeoutExpired:
            return False, "TIMEOUT: execution exceeded %ds (infinite loop or bad complexity)" % TIMEOUT_EXEC
        out = (p.stdout or "") + (p.stderr or "")
        return p.returncode == 0 and "Traceback" not in out, out.strip()

def build_program(prompt, completion, test, entry_point):
    return prompt + completion + "\n\n" + test + "\n\ncheck(%s)\n" % entry_point


def grade(task, code):
    """Base HumanEval grading. Overridable (see e1plus_run.py for the strict variant)."""
    return run_program(build_program(task["prompt"], code, task["test"], task["entry_point"]))

# ---------------------------------------------------------------- arms

def evaluate(task, arm, max_repair=2):
    """Run one task under one arm. Returns a result dict (JSON-serialisable)."""
    prompt, test, entry = task["prompt"], task["test"], task["entry_point"]
    calls, tokens = 0, {"prompt": 0, "completion": 0}
    lat = 0.0
    trace = []

    gen = llm(p_generate(prompt), max_tokens=900, stop=["\nif __name__", "\n```"])
    calls += 1
    lat += gen["latency"]
    tokens["prompt"] += gen["usage"].get("prompt_tokens", 0)
    tokens["completion"] += gen["usage"].get("completion_tokens", 0)
    code = clean_completion(gen["text"])
    passed, log = grade(task, code)
    trace.append({"step": "generate", "passed": passed, "finish": gen["finish"]})

    rounds = 0
    while not passed and arm != "direct" and rounds < max_repair:
        rounds += 1
        review = None
        if arm in ("debug_review", "debug_placebo"):
            rv = llm(p_review(prompt, code, log), max_tokens=400)
            calls += 1
            lat += rv["latency"]
            tokens["prompt"] += rv["usage"].get("prompt_tokens", 0)
            tokens["completion"] += rv["usage"].get("completion_tokens", 0)
            # placebo arm pays for the review call but does not hand the text to the debugger:
            # isolates "does the diagnosis content help" from "does an extra call help"
            review = rv["text"] if arm == "debug_review" else None
            trace.append({"step": "review", "chars": len(rv["text"]), "used": review is not None})

        dbg = llm(p_debug(prompt, code, log, review), max_tokens=900,
                  stop=["\nif __name__", "\n```"])
        calls += 1
        lat += dbg["latency"]
        tokens["prompt"] += dbg["usage"].get("prompt_tokens", 0)
        tokens["completion"] += dbg["usage"].get("completion_tokens", 0)
        code = clean_completion(dbg["text"])
        passed, log = grade(task, code)
        trace.append({"step": "repair_%d" % rounds, "passed": passed})

    return {
        "task_id": task["task_id"],
        "arm": arm,
        "model": MODEL,
        "passed": passed,
        "repair_rounds": rounds,
        "api_calls": calls,
        "prompt_tokens": tokens["prompt"],
        "completion_tokens": tokens["completion"],
        "latency_s": round(lat, 1),
        "final_code": code,
        "final_log": log[-1500:],
        "trace": trace,
    }
