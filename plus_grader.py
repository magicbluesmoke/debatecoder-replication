"""HumanEval+ (EvalPlus) differential grading, drop-in for harness's base grader.

Why: HumanEval base tests saturate (4B model solved 79% of tasks), so the repair arms have
almost no failures to work on and the paired test has no power. HumanEval+ grades the same
generation against ~100x more inputs, differentially against the canonical solution, which
restores headroom without changing the prompt or the model.

Grading rule: for every input tuple, canonical(*args) is the expected value; candidate(*args)
must match recursively with atol. The EvalPlus contract assertions are enforced on the inputs.
"""
import json
import math
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))

TEST_BLOCK = r'''

import json as _json, math as _math, inspect as _inspect

_CANON_SRC = %(canon)s
_PLUS_INPUT = _json.loads(%(plus_json)s)
_ATOL = %(atol)r
_CONTRACT = %(contract)r
_ENTRY = %(entry)r

def _load_canon():
    ns = dict(globals())
    exec(_CANON_SRC, ns)
    return ns[_ENTRY]

def _eq(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b or a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if isinstance(a, float) or isinstance(b, float):
            try:
                if _math.isnan(a) and _math.isnan(b):
                    return True
            except TypeError:
                pass
            return abs(a - b) <= (_ATOL if _ATOL else 1e-9)
        return a == b
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_eq(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(_eq(a[k], b[k]) for k in a)
    return a == b

def _short(v, n=300):
    s = repr(v)
    return s if len(s) <= n else s[:n] + "..."

def _run():
    canon = _load_canon()
    cand = %(entry)s
    sig = None
    try:
        sig = _inspect.signature(cand)
    except Exception:
        pass
    for i, args in enumerate(_PLUS_INPUT):
        # plus_input entries are either the arg list itself, or a bare scalar for 1-arg problems
        if not isinstance(args, (tuple, list)):
            args = (args,)
        if _CONTRACT:
            try:
                loc = {}
                if sig is not None:
                    try:
                        loc = dict(sig.bind(*args).arguments)
                    except TypeError:
                        loc = {}
                exec(_CONTRACT, {}, loc)
            except AssertionError as e:
                print("FAILED contract assertion on plus input %%d: %%s -> %%s" %% (i, _short(args), e))
                raise SystemExit(1)
            except Exception:
                pass
        try:
            exp = canon(*args)
        except Exception:
            continue
        try:
            got = cand(*args)
        except Exception as e:
            print("FAILED on plus input %%d: input=%%s -> raised %%s: %%s" %% (i, _short(args), type(e).__name__, e))
            raise SystemExit(1)
        if not _eq(exp, got):
            print("FAILED on plus input %%d: input=%%s expected=%%s got=%%s" %% (i, _short(args), _short(exp), _short(got)))
            raise SystemExit(1)
    print("all plus inputs passed")

_run()
'''


def load_plus():
    path = os.path.join(BASE, "data", "HumanEvalPlus.jsonl")
    out = {}
    with open(path) as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                out[rec["task_id"]] = rec
    return out


def make_test_block(rec):
    """Return source text implementing differential plus-testing for this problem."""
    plus = rec["plus_input"]
    # cap per-problem inputs so a single run stays under the timeout; deterministic prefix
    if len(plus) > 200:
        step = max(1, len(plus) // 200)
        plus = plus[::step]
    contract = (rec.get("contract") or "").replace("# $_CONTRACT_$", "")
    entry = rec["entry_point"]
    # the prompt already defines the function; canonical source re-defines it inside a namespace
    canon = rec["canonical_solution"]
    # canonical_solution is a body fragment; wrap it into a standalone function
    canon_src = "def %s%s" % (entry, _signature_part(rec["prompt"])) + "\n" + canon
    return TEST_BLOCK % {
        "canon": json.dumps(canon_src),
        "plus_json": repr(json.dumps([list(a) if isinstance(a, list) else a for a in plus])),
        "atol": float(rec.get("atol") or 0) or 1e-9,
        "contract": contract,
        "entry": entry,
    }


def _signature_part(prompt):
    """Extract '(args) -> ret:' from the prompt's def line."""
    m = re.search(r"def\s+\w+\s*(\(.*?\)\s*(?:->.*?)?:)", prompt, re.S)
    if not m:
        raise ValueError("cannot parse signature")
    sig = m.group(1)
    # normalize multi-line signature to single line
    return " " + " ".join(sig.split())
