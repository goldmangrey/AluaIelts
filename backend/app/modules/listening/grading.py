"""Conservative official-notation interpreter. Unknown syntax is ungradable, not wrong."""

import copy
import re
import unicodedata

from app.modules.listening.catalog import questions
from app.modules.listening.key_rules import apply_quality_repairs

BAND_VERSION = "listening-estimate-v1"
BANDS = [
    (39, 9),
    (37, 8.5),
    (35, 8),
    (32, 7.5),
    (30, 7),
    (26, 6.5),
    (23, 6),
    (18, 5.5),
    (16, 5),
    (13, 4.5),
    (10, 4),
    (8, 3.5),
    (6, 3),
    (4, 2.5),
]


def norm(text):
    value = unicodedata.normalize("NFKC", text).casefold()
    value = value.translate(
        str.maketrans(
            {"’": "'", "‘": "'", "ʼ": "'", "–": "-", "−": "-", "—": "-", "‐": "-", "‑": "-"}
        )
    )
    value = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", value)
    value = re.sub(r"([£$€])\s+(?=\d)", r"\1", value)
    value = " ".join(value.split())
    return value[:-1] if value.endswith(".") and not value.endswith("..") else value


# These positions have an explicit time context in the task (not currency/decimal quantities).
TIME_POSITIONS = {
    "cambridge-05-test-04-q02",
    "cambridge-06-test-01-q07",
    "cambridge-06-test-02-q15",
    "cambridge-07-test-01-q07",
    "cambridge-07-test-02-q13",
    "cambridge-07-test-03-q10",
    "cambridge-08-test-01-q11",
    "cambridge-08-test-04-q09",
    "cambridge-10-test-03-q04",
    "cambridge-11-test-02-q09",
    "cambridge-12-test-06-q01",
    "cambridge-18-test-04-q09",
    "cambridge-19-test-03-q03",
}
MONTHS = (
    "january february march april may june july august september october november december".split()
)


def comparable(value, question):
    """Typed format equivalence only. No decimal-as-time or ambiguous numeric-date guessing."""
    value = norm(value)
    if question.get("question_id") in TIME_POSITIONS:
        value = re.sub(r"(?<![\d.])((?:[01]?\d|2[0-3]))[.:]([0-5]\d)(?![\d.])", r"\1:\2", value)
        value = re.sub(r"(?<=\d)\s*([ap])\.?m\.?$", r"\1m", value)
    months = "|".join(MONTHS)
    match = re.fullmatch(rf"(?:the )?(\d{{1,2}})(st|nd|rd|th)?(?: of)? ({months})", value)
    reverse = re.fullmatch(rf"({months}) (\d{{1,2}})(st|nd|rd|th)?", value)
    if match or reverse:
        day, suffix, month = match.groups() if match else (reverse[2], reverse[3], reverse[1])
        n = int(day)
        expected = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        from calendar import monthrange

        if (not suffix or suffix == expected) and 1 <= n <= monthrange(
            2000, MONTHS.index(month) + 1
        )[1]:
            return f"{n} {month}"
    return value


def matches(value, accepted, question):
    return comparable(value, question) in {comparable(form, question) for form in accepted}


def split_forms(text):
    depth = 0
    start = 0
    parts = []
    for i, c in enumerate(text):
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth < 0:
                raise ValueError("Unbalanced official parentheses")
        elif c == "/" and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    if depth:
        raise ValueError("Unbalanced official parentheses")
    parts.append(text[start:])
    return parts


def forms(text, _nested=False):
    # A shared suffix in official notation is not a standalone article alternative.
    if re.search(r"\ba/one hundred\b", text):
        return forms(text.replace("a/one hundred", "a hundred"), _nested) | forms(
            text.replace("a/one hundred", "one hundred"), _nested
        )
    if re.fullmatch(r"[A-K]", text.strip()):
        return {text.strip().casefold()}
    if re.fullmatch(r"[£$€+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", text.strip()):
        return {norm(text)}
    text = re.split(r"\s*\(?IN (?:EITHER|ANY) ORDER", text, flags=re.I)[0].strip()
    # A comma inside an explicit thousands group is not a component separator.
    # Keep the literal spelling in accepted forms; lists such as Monday, Thursday
    # and comma-separated times remain ambiguous and require a typed rule.
    syntax = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", text)
    if not text or re.search(r"[,;+|\[\]{}]|\b(?:BOTH REQUIRED|OR)\b", syntax, re.I):
        raise ValueError("Composite official notation needs an explicit rule")
    result = set()
    for variant in split_forms(text):
        if "(" not in variant:
            result.add(norm(variant))
            continue
        start = variant.index("(")
        depth = 1
        end = start + 1
        while end < len(variant) and depth:
            if variant[end] == "(":
                depth += 1
            if variant[end] == ")":
                depth -= 1
            end += 1
        inside = variant[start + 1 : end - 1]
        prefix = variant[:start]
        suffix = variant[end:]
        options = {""} | forms(inside, True)
        for option in options:
            result.update(forms(prefix + option + suffix, True))
        if len(result) > 256:
            raise ValueError("Official notation expands beyond safe limit")
    if "" in result:
        result.remove("")
    if not _nested and any(v in ("a", "an", "the") for v in result):
        raise ValueError("Ambiguous abbreviation in official key")
    return result


def within_limit(value, q):
    c = q["constraints"]
    tokens = value.strip().split()
    numeric = [t for t in tokens if re.fullmatch(r"[£$€+-]?[\d.,:/-]+(?:st|nd|rd|th)?", t, re.I)]
    words = len(tokens) - len(numeric)
    if not c.get("allows_number") and numeric:
        return False
    if c.get("max_words") is not None and words > c["max_words"]:
        return False
    if c.get("max_numbers") is not None and len(numeric) > c["max_numbers"]:
        return False
    return True


def official_limit(value, question, accepted):
    # Only an exact enumerated official form can override an inconsistent printed limit.
    # Arbitrary over-limit submissions still fail; this does not invent alternatives.
    return matches(value, accepted, question) or within_limit(value, question)


def result_for(snapshot, answers):
    exam = snapshot["exam"]
    key = copy.deepcopy(snapshot["key"])
    apply_quality_repairs(exam, key)
    mode = snapshot["mode"]
    practice = snapshot.get("grading_policy") == "practice-v2"
    qmap = questions(exam)
    keys = {k["question_id"]: k for k in key["answers"]}
    rules = {r["question_id"]: r for r in key.get("within_position_rules", [])}
    scores = {}
    expected = {}
    issues = {}
    if practice or mode != "ungraded":
        for group in key["unordered_groups"]:
            ids = [f"{exam['exam_id']}-q{n:02}" for n in group["question_numbers"]]
            try:
                pool = [forms(unit) for unit in group["expected_units"]]
            except ValueError as error:
                for qid in ids:
                    issues[qid] = str(error)
                    expected[qid] = " + ".join(group["expected_units"])
                continue
            submissions = []
            seen_values = set()
            for qid in ids:
                val = answers.get(qid, "")
                scores[qid] = False
                expected[qid] = " + ".join(group["expected_units"]) + " (either order)"
                normalized = norm(val)
                if normalized and normalized not in seen_values:
                    submissions.append((qid, normalized))
                    seen_values.add(normalized)
            matched = {}

            def place(si, visited):
                for ui, unit in enumerate(pool):
                    if ui in visited or submissions[si][1] not in unit:
                        continue
                    visited.add(ui)
                    if ui not in matched or place(matched[ui], visited):
                        matched[ui] = si
                        return True
                return False

            for si in range(len(submissions)):
                place(si, set())
            for si in matched.values():
                scores[submissions[si][0]] = True
        for qid, (_, _, q) in qmap.items():
            if qid in scores or qid in issues:
                continue
            k = keys.get(qid)
            if not k:
                issues[qid] = "Official key unavailable"
                continue
            expected[qid] = k["official_answer"]
            try:
                val = answers.get(qid, "")
                if qid in rules:
                    components = [
                        set().union(*(forms(v) for v in c["explicit_slash_forms"]))
                        for c in rules[qid]["components"]
                    ]
                    # Enumerate word-boundary partitions, then consume unique required components.
                    tokens = re.sub(r"\s*(?:,|;|\band\b|&)\s*", " ", val, flags=re.I).split()
                    ok = False
                    if len(components) == 2:
                        for i in range(1, len(tokens)):
                            left, right = norm(" ".join(tokens[:i])), norm(" ".join(tokens[i:]))
                            if (
                                matches(left, components[0], q) and matches(right, components[1], q)
                            ) or (
                                matches(left, components[1], q) and matches(right, components[0], q)
                            ):
                                ok = True
                    else:
                        raise ValueError("Composite rule requires further interpretation")
                else:
                    accepted = forms(k["official_answer"])
                    ok = matches(val, accepted, q)
                scores[qid] = ok and (True if qid in rules else official_limit(val, q, accepted))
            except ValueError as error:
                issues[qid] = str(error)
    rows = []
    for qid, (part, _, q) in qmap.items():
        rows.append(
            {
                "question_id": qid,
                "question_number": q["question_number"],
                "part_number": part["part_number"],
                "user_answer": answers.get(qid, ""),
                "correct": scores.get(qid),
                "correct_answer": expected.get(qid),
                "grading_issue": issues.get(qid),
                "key_verified": keys.get(qid, {}).get("verification", {}).get("status")
                == "key_verified",
            }
        )
    scored = len(scores)
    correct = sum(scores.values())
    verified = mode == "verified" and not issues
    band_eligible = (scored == 40 and not issues) if practice else verified
    return {
        "mode": mode,
        "label": "Listening practice"
        if practice
        else "Verified practice"
        if verified
        else "Ungraded practice"
        if mode == "ungraded"
        else "Preliminary result",
        "correct_count": correct if scored else None,
        "total_questions": 40,
        "graded_count": scored,
        "answered_count": sum(bool(v.strip()) for v in answers.values()),
        "accuracy": round(correct / scored * 100, 1) if scored else None,
        "estimated_band": next((band for cutoff, band in BANDS if correct >= cutoff), None)
        if band_eligible
        else None,
        "band_table_version": BAND_VERSION if band_eligible else None,
        "band_reference": "https://ielts.org/take-a-test/your-results/ielts-scoring-in-detail"
        if band_eligible
        else None,
        "band_table": BANDS if band_eligible else None,
        "band_note": (
            "Estimated practice band"
            if practice
            else "Estimated IELTS Band; indicative practice conversion."
        )
        if band_eligible
        else None,
        "grading_issues": issues,
        "questions": rows,
        "parts": [
            {
                "part_number": p,
                "correct": sum(r["correct"] is True for r in rows if r["part_number"] == p)
                if scored
                else None,
                "answered": sum(
                    bool(r["user_answer"].strip()) for r in rows if r["part_number"] == p
                ),
                "total": 10,
                "graded": sum(r["correct"] is not None for r in rows if r["part_number"] == p),
            }
            for p in range(1, 5)
        ],
    }
