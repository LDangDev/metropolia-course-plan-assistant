"""The evaluation script: how well do a model's drafts pass the rules?

Run it from the repo root:
    python -m evaluation.evaluate gpt-5.4-nano gpt-5.4-mini --cap 1.00    # real run, needs OPENAI_API_KEY
    python -m evaluation.evaluate --mock                                   # smoke test, no key, no API call

For each model it runs `review` on every plan in evaluation/plans.py with that model's drafter and counts:
  - requests: AI answers asked for (one per draft kind, plus the vague-criteria judgement),
  - first-try pass rate: the share of requests whose first answer passed validation (no retry needed),
  - retries, and flags ("AI check failed": both tries failed),
  - false alarms: issues raised on the clean plans, where nothing is wrong,
  - missed gaps: planted gaps that weren't raised,
  - tokens, cost and time per check (one check = one `review` of one plan).

Cost safety: before any call it prints an estimate. During the run, before each plan, it stops when the money
spent so far plus that plan's worst-case estimate would go over the cap (one cap for the whole run). The
estimate assumes token counts, so a plan can cost more than estimated; the run can then end above the cap by
that difference, and stops at the next plan.
Each run's results are written to evaluation/results/<time>-<models>.json.
"""

import argparse
import json
import logging
import os
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from course_plan.drafter import PROMPTS, SYSTEM_PROMPT, MockDrafter, OpenAIDrafter
from course_plan.drafts import ATTEMPTS, FAILED
from course_plan.review import review
from evaluation.plans import PLANS

# USD per 1 million tokens: (input, output). Confirmed against https://developers.openai.com/api/docs/pricing
# on 2026-12-01. Check again before a real run, and add a row for any model you evaluate.
PRICES = {
    "gpt-5.4-nano": (0.20, 1.25),
    "gpt-5.4-mini": (0.75, 4.50),
    "mock": (0, 0),
}

# For the estimate only: about 4 characters per input token, and an assumed number of output tokens per
# answer. Reasoning models count their hidden reasoning as output, so this is set generously.
CHARS_PER_TOKEN = 4
OUTPUT_TOKENS_PER_ANSWER = 2000

DEFAULT_CAP = 1.00  # USD for the whole run
RESULTS_DIR = Path(__file__).parent / "results"


def cost(price, input_tokens, output_tokens):
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000


class Recorder:
    """Wraps a drafter and records the kind of every request, so retries can be counted."""

    def __init__(self, drafter):
        self.drafter, self.is_mock, self.kinds = drafter, drafter.is_mock, []

    def draft(self, kind, course_text, plan_text):
        self.kinds.append(kind)
        return self.drafter.draft(kind, course_text, plan_text)


def worst_case(price, plan):
    """The most one plan can cost: every request needs both tries. The mock tells which requests a plan makes."""
    recorder = Recorder(MockDrafter())
    review(plan["course"], plan["plan"], recorder)
    texts = f"Course description:\n{plan['course']}\n\nImplementation plan:\n{plan['plan']}"
    input_tokens = sum(len(SYSTEM_PROMPT + PROMPTS[kind] + texts) // CHARS_PER_TOKEN for kind in recorder.kinds)
    return cost(price, input_tokens * ATTEMPTS, OUTPUT_TOKENS_PER_ANSWER * len(recorder.kinds) * ATTEMPTS)


def evaluate(drafter, price, cap, spent=0.0, plans=PLANS):
    """One model's results. `spent` is what earlier models in this run already cost."""
    rows, stopped = [], False
    for plan in plans:
        if spent + worst_case(price, plan) > cap:
            stopped = True
            break
        recorder, usage_before = Recorder(drafter), len(getattr(drafter, "usage", []))
        start = time.perf_counter()
        issues = review(plan["course"], plan["plan"], recorder)["issues"]
        seconds = time.perf_counter() - start
        usage = getattr(drafter, "usage", [])[usage_before:]
        found = [issue["id"] for issue in issues]
        tries = Counter(recorder.kinds)
        row = {
            "name": plan["name"],
            "expected": plan["expected"],
            "found": found,
            "missed": [gap for gap in plan["expected"] if gap not in found],
            "unexpected": [gap for gap in found if gap not in plan["expected"]],
            "requests": len(tries),
            "first_try_passes": sum(1 for n in tries.values() if n == 1),
            "retries": sum(n - 1 for n in tries.values()),
            "flags": sum(1 for issue in issues if issue.get("check") == FAILED),
            "input_tokens": sum(u["input_tokens"] for u in usage),
            "output_tokens": sum(u["output_tokens"] for u in usage),
            "seconds": round(seconds, 2),
        }
        row["cost_usd"] = cost(price, row["input_tokens"], row["output_tokens"])
        spent += row["cost_usd"]
        rows.append(row)
    return summarise(rows, stopped)


def summarise(rows, stopped):
    total = {key: sum(row[key] for row in rows) for key in
             ("requests", "first_try_passes", "retries", "flags", "input_tokens", "output_tokens", "cost_usd", "seconds")}
    return {
        "plans_run": len(rows),
        "requests": total["requests"],
        "first_try_pass_rate": round(total["first_try_passes"] / total["requests"], 3) if total["requests"] else None,
        "retries": total["retries"],
        "flags": total["flags"],
        "false_alarms": sum(len(row["found"]) for row in rows if not row["expected"]),
        "missed_gaps": sum(len(row["missed"]) for row in rows),
        "input_tokens": total["input_tokens"],
        "output_tokens": total["output_tokens"],
        "cost_usd": round(total["cost_usd"], 4),
        "seconds_per_check": round(total["seconds"] / len(rows), 2) if rows else None,
        "stopped_at_cap": stopped,
        "plans": rows,
    }


def print_summary(model, result):
    rate = result["first_try_pass_rate"]
    print(
        f"{model}: {result['plans_run']}/{len(PLANS)} plans, "
        f"first-try pass rate {'-' if rate is None else f'{rate:.0%}'} of {result['requests']} requests, "
        f"{result['retries']} retries, {result['flags']} flags, {result['false_alarms']} false alarms, "
        f"{result['missed_gaps']} missed gaps, {result['input_tokens']} + {result['output_tokens']} tokens, "
        f"${result['cost_usd']:.4f}, {result['seconds_per_check']} s per check"
        + (" (STOPPED AT CAP)" if result["stopped_at_cap"] else "")
    )


def main(argv=None, results_dir=RESULTS_DIR):
    parser = argparse.ArgumentParser(description="Evaluate OpenAI models on the planted-gap plans.")
    parser.add_argument("models", nargs="*", help="model names, e.g. gpt-5.4-nano gpt-5.4-mini")
    parser.add_argument("--mock", action="store_true", help="smoke test with the mock drafter (no key, no API call)")
    parser.add_argument("--cap", type=float, default=DEFAULT_CAP, help=f"cost cap in USD for the run (default {DEFAULT_CAP})")
    args = parser.parse_args(argv)

    models = ["mock"] if args.mock else args.models
    if not models:
        parser.error("name at least one model, or use --mock")
    unpriced = [m for m in models if m not in PRICES]
    if unpriced:
        parser.error(f"no price for {', '.join(unpriced)}: add it to PRICES in evaluation/evaluate.py")
    if not args.mock and not os.environ.get("OPENAI_API_KEY"):
        parser.error("OPENAI_API_KEY is not set (use --mock for a smoke test)")

    estimate = {m: round(sum(worst_case(PRICES[m], plan) for plan in PLANS), 4) for m in models}
    print(f"Worst-case cost estimate (every answer retried, {OUTPUT_TOKENS_PER_ANSWER} output tokens each):")
    for model, usd in estimate.items():
        print(f"  {model}: ${usd:.4f}")
    print(f"Cost cap: ${args.cap:.2f} for the whole run; it stops before a plan that could go over it.")

    started = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    results, spent = {}, 0.0
    for model in models:
        drafter = MockDrafter() if model == "mock" else OpenAIDrafter(model)
        results[model] = evaluate(drafter, PRICES[model], args.cap, spent)
        spent += sum(row["cost_usd"] for row in results[model]["plans"])  # unrounded, for the cap
        print_summary(model, results[model])

    results_dir.mkdir(parents=True, exist_ok=True)
    path = results_dir / f"{started}-{'-'.join(models)}.json"
    run = {"started": started, "cap_usd": args.cap, "prices": {m: PRICES[m] for m in models},
           "estimate_usd": estimate, "total_cost_usd": round(spent, 4), "models": results}
    path.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n")
    print(f"Results: {path}")
    return path


if __name__ == "__main__":
    load_dotenv()  # read .env only when run by hand, so tests never see a real key
    logging.basicConfig(level=logging.INFO, format="%(message)s")  # each OpenAI call and draft check
    main()
