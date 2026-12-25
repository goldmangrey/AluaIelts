"""Read existing journal JSON/Worker JSONL; print only aggregated, allowlisted metrics.

Usage: python3 scripts/ai-cache-metrics.py backend-journal.jsonl [worker-tail.jsonl]
Input must be retained logs, not live provider requests. No database access or writes.
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta


def timestamp(value):
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / (1000 if value > 1e11 else 1), UTC)
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except (ValueError, TypeError, AttributeError, OverflowError):
        return None


def objects(line):
    # Handles the existing stdlib prefix before structlog JSON as well as raw JSONL.
    for match in re.finditer(r"\{", line):
        try:
            data, _ = json.JSONDecoder().raw_decode(line[match.start() :])
            if isinstance(data, dict):
                return data
        except ValueError:
            continue
    return {}


def events(row, inherited=None):
    at = timestamp(row.get("timestamp") or row.get("eventTimestamp")) or inherited
    if row.get("__REALTIME_TIMESTAMP"):
        at = datetime.fromtimestamp(int(row["__REALTIME_TIMESTAMP"]) / 1e6, UTC)
    if isinstance(row.get("MESSAGE"), str):
        yield from events(objects(row["MESSAGE"]), at)
    elif isinstance(row.get("logs"), list):
        for log in row["logs"]:
            message = log.get("message", [])
            if isinstance(message, list):
                for item in message:
                    if isinstance(item, dict):
                        yield from events(item, at)
                    elif isinstance(item, str):
                        yield from events(objects(item), at)
    else:
        yield at, row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", help="JSONL inputs; stdin when omitted")
    args = parser.parse_args()
    now = datetime.now(UTC)
    counts = {days: defaultdict(Counter) for days in (1, 7, 30)}
    missing_time = 0
    for filename in args.files or ["-"]:
        with ExitStack() as stack:
            stream = (
                sys.stdin if filename == "-" else stack.enter_context(open(filename))
            )
            for line in stream:
                for at, row in events(objects(line)):
                    if at is None:
                        missing_time += 1
                        continue
                    details = row.get("extra", {}).get("ai_review", {})
                    module = (
                        row.get("module") or details.get("module") or row.get("task")
                    )
                    module = {
                        "reading_review": "reading",
                        "listening_review": "listening",
                        "writing_assessment": "writing",
                        "smart_translate": "translate",
                    }.get(module, module)
                    if module not in {"reading", "listening", "writing", "translate"}:
                        continue
                    name = row.get("event", "").removeprefix("ai_review.")
                    category = row.get("category")
                    for days, modules in counts.items():
                        if not now - timedelta(days=days) <= at <= now:
                            continue
                        result = modules[module]
                        if name:
                            result[name] += 1
                        if name == "request":
                            result[
                                "canary_participation"
                                if row.get("canary")
                                else "outside_canary"
                            ] += 1
                        if name == "eligibility_bypass":
                            # These reason codes are server-owned, never input text.
                            reason = row.get("reason", "unknown")
                            if re.fullmatch(r"[a-z_]{1,40}", reason):
                                result["bypass:" + reason] += 1
                        if category in {"request", "cache_hit", "personal_cache_hit", "inflight_hit"}:
                            result[category] += 1
                        if row.get("provider_called") is True:
                            result["provider_calls"] += 1
                        outcome = row.get("outcome")
                        if outcome in {"success", "failure", "skipped"}:
                            result["provider:" + outcome] += 1
                        if outcome == "success" and row.get("fallback") is True:
                            result["fallback_success"] += 1
                        if row.get("http_status") == 429:
                            result["provider_rate_limits"] += 1
                        if row.get("fallback_reason") in {
                            "invalid_output",
                            "invalid_json",
                            "invalid_model_json",
                            "invalid_translation",
                            "empty_output",
                        }:
                            result["invalid_generations"] += 1
                        for field in ("input_tokens", "output_tokens", "latency_ms"):
                            value = row.get(field)
                            if type(value) is int and value >= 0:
                                result[field + "_sum"] += value
                                result[field + "_samples"] += 1
    print(
        json.dumps(
            {
                "as_of": now.isoformat(),
                "windows": {f"{d}d": dict(c) for d, c in counts.items()},
                "records_without_timestamp": missing_time,
                "duplicate_generations": None,
                "limitations": [
                    "Absent events are unknown, not zero traffic.",
                    "Worker logs must include timestamps and cover the same period.",
                    "Duplicate successful inference cannot be proven from existing anonymous logs.",
                    "Token and latency sums include only available samples; no cost estimate.",
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
