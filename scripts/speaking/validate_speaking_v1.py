"""CLI validator for Alua Speaking V1 pilot datasets.

Runs schema validation, structural integrity checks, duplicate and semantic
overlap detection, intro branch checks, ladder coverage checks, natural length
warnings, and TTS key checks.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import jsonschema  # type: ignore
except ImportError:  # pragma: no cover - stdlib fallback when venv is not used
    jsonschema = None


INTRO_BRANCHES = ("greeting", "fork", "work", "study", "hometown_home")
FORK_OUTCOMES = ("work", "study", "both", "neither", "ambiguous")
SKIP_SLOTS = ("occupation_status", "job_or_major_title", "location_city", "free_time_activity")
VALID_TRANSITION_TARGETS = set(INTRO_BRANCHES) | {"topic_ladder"}
ALLOWED_STATUSES = ("draft", "ai_checked", "expert_approved", "archived")

TASK_TYPES = (
    "personal_brief",
    "personal_explain",
    "extended_monologue",
    "abstract_argument",
)
COGNITIVE_FNS = ("describe", "reason", "compare", "narrate", "speculate", "evaluate")
REQUIRED_COGNITIVE_FNS = ("describe", "reason", "compare", "evaluate", "speculate")

BAND_RE = re.compile(r"(?:^|[_\s-])band(?:[_\s-]?\d|\b)", re.IGNORECASE)
DOUBLE_BARRELLED_RE = re.compile(
    r",\s+and\s+(?:what|how|why|when|where|which|who|do|does|did|are|is|would|could)\b",
    re.IGNORECASE,
)
TIMER_PHRASE_RE = re.compile(
    r"\b(?:two minutes|2 minutes|one minute|1 minute|timer|60 seconds|120 seconds)\b",
    re.IGNORECASE,
)
COMPOSITE_WS_RE = re.compile(
    r"\b(?:work or study|study or work|job or studies|course or job|work or school)\b",
    re.IGNORECASE,
)

STOPWORDS = {
    "a", "an", "the", "do", "does", "did", "you", "your", "yours", "are", "is",
    "was", "were", "be", "been", "being", "in", "on", "of", "to", "for", "with",
    "or", "and", "usually", "often", "normally", "generally", "typically",
    "tend", "about", "have", "has", "had", "would", "could", "should", "might",
    "may", "can", "will", "like", "enjoy", "prefer", "think", "feel", "believe",
    "people", "person", "someone", "anyone", "what", "how", "why", "when",
    "where", "which", "who", "it", "its", "they", "them", "their", "there",
    "this", "that", "these", "those", "more", "most", "some", "any", "many",
    "much", "very", "really", "just", "quite", "fairly", "actually", "if",
    "as", "at", "by", "from", "into", "than", "then", "now", "today",
    "currently", "moment", "present", "spend", "spending", "spent", "way",
    "ways", "kind", "kinds", "type", "types", "part", "parts", "thing",
    "things", "bit", "little", "tell", "me", "say", "make", "makes", "made",
    "get", "got", "go", "going", "look", "looks", "used", "use", "find", "seem", "consider",
}

PHRASE_REPLACEMENTS = (
    (r"\bfree\s+time\b", "free_time"),
    (r"\bspare\s+time\b", "free_time"),
    (r"\bleisure\s+time\b", "free_time"),
    (r"\bpersonal\s+time\b", "free_time"),
    (r"\bdowntime\b", "free_time"),
    (r"\bday\s+off\b", "day_off"),
    (r"\bwork\s*[- ]?life\b", "work_life"),
    (r"\bswitch\s+off\b", "relax"),
    (r"\bwind\s+down\b", "relax"),
)

SYNONYM_MAP = {
    "leisure": "free_time",
    "pastime": "free_time",
    "hobby": "hobby",
    "interest": "hobby",
    "relax": "relax",
    "unwind": "relax",
    "recharge": "relax",
    "rest": "relax",
    "restful": "relax",
    "job": "work",
    "career": "work",
    "work": "work",
    "workplace": "work",
    "study": "study",
    "studies": "study",
    "course": "study",
    "coursework": "study",
    "class": "study",
    "classes": "study",
    "subject": "study",
    "student": "study",
    "home": "home",
    "house": "home",
    "apartment": "home",
    "flat": "home",
    "accommodation": "home",
    "hometown": "hometown",
    "city": "hometown",
    "town": "hometown",
    "village": "hometown",
    "neighbourhood": "hometown",
    "neighborhood": "hometown",
    "area": "hometown",
    "difficult": "challenge",
    "hard": "challenge",
    "challenging": "challenge",
    "demanding": "challenge",
}


@dataclass
class Issue:
    level: str  # "ERROR" | "WARN"
    check: str
    file: str
    message: str


@dataclass
class QuestionRecord:
    file: str
    kind: str  # "intro" | "ladder"
    qid: str
    text: str
    raw: dict[str, Any]


@dataclass
class ValidationReport:
    issues: list[Issue] = field(default_factory=list)
    files_checked: int = 0
    questions_checked: int = 0

    def error(self, check: str, file: str, message: str) -> None:
        self.issues.append(Issue("ERROR", check, file, message))

    def warn(self, check: str, file: str, message: str) -> None:
        self.issues.append(Issue("WARN", check, file, message))

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "ERROR"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "WARN"]


def _simple_stem(word: str) -> str:
    if len(word) <= 4:
        return word
    if word.endswith("ies") and len(word) > 5:
        return word[:-3] + "y"
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def normalize_exact_text(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text.strip().casefold())
    return cleaned.rstrip("?.! ")


def semantic_tokens(text: str) -> set[str]:
    lowered = text.lower()
    for pattern, repl in PHRASE_REPLACEMENTS:
        lowered = re.sub(pattern, repl, lowered)
    raw_tokens = re.findall(r"[a-z_]+", lowered)
    tokens: set[str] = set()
    for tok in raw_tokens:
        if tok in STOPWORDS or len(tok) <= 2:
            continue
        mapped = SYNONYM_MAP.get(tok)
        if mapped is None:
            stemmed = _simple_stem(tok)
            mapped = SYNONYM_MAP.get(stemmed, stemmed)
        if mapped not in STOPWORDS:
            tokens.add(mapped)
    return tokens


def char_ngrams(text: str, n: int = 4) -> set[str]:
    norm = re.sub(r"[^a-z0-9 ]+", "", text.lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    if len(norm) < n:
        return {norm} if norm else set()
    return {norm[i : i + n] for i in range(len(norm) - n + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _fallback_validate_schema(doc: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Pure-Python Draft 2020-12 subset validator when jsonschema is absent."""
    errors: list[str] = []
    if not isinstance(schema, dict):
        return errors

    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        type_ok = False
        for t in types:
            if t == "object" and isinstance(doc, dict):
                type_ok = True
            elif t == "array" and isinstance(doc, list):
                type_ok = True
            elif t == "string" and isinstance(doc, str):
                type_ok = True
            elif t == "integer" and isinstance(doc, int) and not isinstance(doc, bool):
                type_ok = True
            elif t == "boolean" and isinstance(doc, bool):
                type_ok = True
            elif t == "null" and doc is None:
                type_ok = True
        if not type_ok:
            errors.append(f"{path}: expected type {expected_type}, got {type(doc).__name__}")
            return errors

    if "const" in schema and doc != schema["const"]:
        errors.append(f"{path}: must equal {schema['const']!r}")
    if "enum" in schema and doc not in schema["enum"]:
        errors.append(f"{path}: {doc!r} not in allowed enum {schema['enum']}")

    if isinstance(doc, str):
        if "minLength" in schema and len(doc) < schema["minLength"]:
            errors.append(f"{path}: string length {len(doc)} < minLength {schema['minLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], doc):
            errors.append(f"{path}: {doc!r} does not match pattern {schema['pattern']}")

    if isinstance(doc, int) and not isinstance(doc, bool):
        if "minimum" in schema and doc < schema["minimum"]:
            errors.append(f"{path}: {doc} < minimum {schema['minimum']}")
        if "maximum" in schema and doc > schema["maximum"]:
            errors.append(f"{path}: {doc} > maximum {schema['maximum']}")

    if isinstance(doc, dict):
        for req in schema.get("required", []):
            if req not in doc:
                errors.append(f"{path}: missing required property {req!r}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in doc:
                if key not in props:
                    errors.append(f"{path}: unexpected property {key!r}")
        for key, val in doc.items():
            if key in props:
                sub = props[key]
                errors.extend(_fallback_validate_schema(val, sub, f"{path}.{key}"))

    if isinstance(doc, list):
        if "minItems" in schema and len(doc) < schema["minItems"]:
            errors.append(f"{path}: array length {len(doc)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(doc) > schema["maxItems"]:
            errors.append(f"{path}: array length {len(doc)} > maxItems {schema['maxItems']}")
        if schema.get("uniqueItems") and len({json.dumps(x, sort_keys=True) for x in doc}) != len(doc):
            errors.append(f"{path}: array items must be unique")
        if "items" in schema:
            for idx, item in enumerate(doc):
                errors.extend(_fallback_validate_schema(item, schema["items"], f"{path}[{idx}]"))

    return errors


def _resolve_refs(node: Any, root_schema: dict[str, Any]) -> Any:
    if isinstance(node, dict):
        if "$ref" in node and isinstance(node["$ref"], str) and node["$ref"].startswith("#/$defs/"):
            def_name = node["$ref"].split("/", 2)[2]
            target = root_schema.get("$defs", {}).get(def_name, {})
            return _resolve_refs(target, root_schema)
        return {k: _resolve_refs(v, root_schema) for k, v in node.items()}
    if isinstance(node, list):
        return [_resolve_refs(item, root_schema) for item in node]
    return node


def validate_json_schema(doc: Any, schema: dict[str, Any], filename: str, report: ValidationReport) -> None:
    if jsonschema is not None:
        validator = jsonschema.Draft202012Validator(schema)
        errs = sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
        for err in errs:
            loc = ".".join(str(p) for p in err.path) or "$"
            report.error("schema", filename, f"{loc}: {err.message}")
    else:
        resolved = _resolve_refs(schema, schema)
        for msg in _fallback_validate_schema(doc, resolved):
            report.error("schema", filename, msg)


def _check_no_band_labels(obj: Any, filename: str, report: ValidationReport, path: str = "$") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if BAND_RE.search(k):
                report.error("no_ielts_band", filename, f"{path}.{k}: forbidden IELTS Band field name")
            _check_no_band_labels(v, filename, report, f"{path}.{k}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _check_no_band_labels(item, filename, report, f"{path}[{idx}]")
    elif isinstance(obj, str):
        if "elicitable_skills[" in path and BAND_RE.search(obj):
            report.error("no_ielts_band", filename, f"{path}: forbidden IELTS Band tag {obj!r}")


def _check_source_provenance(doc: dict[str, Any], filename: str, report: ValidationReport) -> None:
    source = doc.get("source")
    if not isinstance(source, dict):
        return
    if source.get("verified_official") is True and source.get("origin_type") != "official_sample_verified":
        report.error(
            "provenance",
            filename,
            "source.verified_official=true is only allowed when source.origin_type='official_sample_verified'",
        )


def _validate_intro_specific(doc: dict[str, Any], filename: str, report: ValidationReport) -> None:
    questions = doc.get("questions", [])
    if not isinstance(questions, list) or not questions:
        return

    branches_present = {q.get("branch") for q in questions if isinstance(q, dict)}
    missing_branches = [b for b in INTRO_BRANCHES if b not in branches_present]
    if missing_branches:
        report.error(
            "intro_branches",
            filename,
            f"missing intro branches: {', '.join(missing_branches)}",
        )

    first_branch = questions[0].get("branch") if isinstance(questions[0], dict) else None
    if first_branch != "greeting":
        report.error(
            "intro_branches",
            filename,
            f"first question must belong to 'greeting' branch, got {first_branch!r}",
        )

    routing = doc.get("routing_rules")
    if isinstance(routing, dict):
        budget = routing.get("target_turn_budget")
        if isinstance(budget, dict):
            min_t, max_t = budget.get("min_turns", 0), budget.get("max_turns", 0)
            if isinstance(min_t, int) and isinstance(max_t, int) and min_t > max_t:
                report.error("intro_routing", filename, f"target_turn_budget min_turns ({min_t}) > max_turns ({max_t})")

        fork_outcomes = routing.get("fork_outcomes", {})
        if isinstance(fork_outcomes, dict):
            for outcome in FORK_OUTCOMES:
                if outcome not in fork_outcomes:
                    report.error("intro_routing", filename, f"fork_outcomes missing {outcome!r}")
                else:
                    seq = fork_outcomes[outcome].get("next_sequence", [])
                    invalid = [s for s in seq if s not in VALID_TRANSITION_TARGETS]
                    if invalid:
                        report.error("intro_routing", filename, f"fork_outcomes.{outcome} has unknown targets {invalid}")

        transitions = routing.get("branch_transitions", {})
        if isinstance(transitions, dict):
            for branch in INTRO_BRANCHES:
                if branch not in transitions:
                    report.error("intro_routing", filename, f"branch_transitions missing {branch!r}")
                else:
                    invalid = [t for t in transitions[branch] if t not in VALID_TRANSITION_TARGETS]
                    if invalid:
                        report.error("intro_routing", filename, f"branch_transitions.{branch} has unknown targets {invalid}")

        intro_ids = {q.get("id") for q in questions if isinstance(q, dict) and q.get("id")}
        skip_cfg = routing.get("skip_if_already_answered")
        if not isinstance(skip_cfg, dict):
            report.error("intro_routing", filename, "routing_rules missing 'skip_if_already_answered'")
        else:
            slots = skip_cfg.get("slots")
            if not isinstance(slots, dict):
                report.error("intro_routing", filename, "skip_if_already_answered missing 'slots'")
            else:
                for slot_name in SKIP_SLOTS:
                    if slot_name not in slots or not isinstance(slots[slot_name], dict):
                        report.error("intro_routing", filename, f"skip_if_already_answered.slots missing {slot_name!r}")
                        continue
                    slot_rule = slots[slot_name]
                    skip_ids = slot_rule.get("skip_question_ids")
                    rule_text = slot_rule.get("rule")
                    if not isinstance(skip_ids, list) or not skip_ids:
                        report.error("intro_routing", filename, f"skip_if_already_answered.slots.{slot_name}.skip_question_ids must be non-empty")
                    else:
                        for sid in skip_ids:
                            if isinstance(sid, str) and sid.startswith("intro_") and sid not in intro_ids:
                                report.error(
                                    "intro_routing",
                                    filename,
                                    f"skip_if_already_answered.slots.{slot_name} references unknown intro question {sid!r}",
                                )
                    if not isinstance(rule_text, str) or not rule_text.strip():
                        report.error("intro_routing", filename, f"skip_if_already_answered.slots.{slot_name}.rule must be non-empty")

    for q in questions:
        if not isinstance(q, dict):
            continue
        branch = q.get("branch")
        text = q.get("text", "")
        if branch in ("work", "study") and isinstance(text, str) and COMPOSITE_WS_RE.search(text):
            report.warn(
                "intro_branch_wording",
                filename,
                f"{q.get('id')}: dedicated '{branch}' branch question uses composite 'work or study' phrasing",
            )


def _validate_ladder_specific(doc: dict[str, Any], filename: str, report: ValidationReport) -> None:
    ladder_id = doc.get("ladder_id")
    entry_bridge = doc.get("entry_bridge")
    if not isinstance(entry_bridge, str) or not entry_bridge.strip():
        report.error("entry_bridge", filename, "topic ladder missing non-empty 'entry_bridge'")
    elif len(entry_bridge.split()) > 22:
        report.warn(
            "entry_bridge",
            filename,
            f"entry_bridge is {len(entry_bridge.split())} words (recommended concise bridge <= 22 words)",
        )

    questions = doc.get("questions", [])
    if not isinstance(questions, list):
        return

    task_counts: dict[str, int] = {t: 0 for t in TASK_TYPES}
    fn_counts: dict[str, int] = {f: 0 for f in COGNITIVE_FNS}

    for q in questions:
        if not isinstance(q, dict):
            continue
        qid = q.get("id", "<unknown>")
        if q.get("ladder_id") != ladder_id:
            report.error(
                "ladder_consistency",
                filename,
                f"{qid}: question.ladder_id ({q.get('ladder_id')!r}) != document ladder_id ({ladder_id!r})",
            )

        if q.get("status") == "archived":
            continue

        tt = q.get("task_type")
        if tt in task_counts:
            task_counts[tt] += 1

        cf = q.get("cognitive_fn")
        if cf in fn_counts:
            fn_counts[cf] += 1

        if tt == "extended_monologue":
            text = q.get("text", "")
            if isinstance(text, str):
                if TIMER_PHRASE_RE.search(text):
                    report.warn(
                        "monologue_naturalness",
                        filename,
                        f"{qid}: extended_monologue mentions rigid timer language",
                    )
                if len(text.split()) < 18:
                    report.warn(
                        "monologue_cues",
                        filename,
                        f"{qid}: extended_monologue is very short ({len(text.split())} words); ensure 2-3 spoken cues are included",
                    )

    if task_counts["extended_monologue"] == 0:
        report.error(
            "extended_monologue",
            filename,
            "topic ladder must contain at least 1 'extended_monologue' question",
        )
    elif task_counts["extended_monologue"] < 2:
        report.warn(
            "extended_monologue",
            filename,
            f"topic ladder has only {task_counts['extended_monologue']} 'extended_monologue' option(s); 2 variants recommended",
        )

    missing_tasks = [t for t, c in task_counts.items() if c == 0]
    if missing_tasks:
        report.error(
            "task_type_coverage",
            filename,
            f"missing task_type coverage: {', '.join(missing_tasks)}",
        )

    missing_fns = [f for f in REQUIRED_COGNITIVE_FNS if fn_counts[f] == 0]
    if missing_fns:
        report.error(
            "cognitive_fn_coverage",
            filename,
            f"missing required cognitive_fn coverage: {', '.join(missing_fns)}",
        )

    if fn_counts["narrate"] == 0:
        report.warn(
            "cognitive_fn_coverage",
            filename,
            "cognitive_fn 'narrate' is not covered in this topic ladder",
        )


def _validate_question_common(rec: QuestionRecord, report: ValidationReport) -> None:
    q = rec.raw
    qid = rec.qid
    text = rec.text

    if q.get("tts_audio_key") is not None:
        report.error(
            "tts_audio_key",
            rec.file,
            f"{qid}: tts_audio_key must be null before TTS generation (got {q.get('tts_audio_key')!r})",
        )

    q_status = q.get("status")
    if q_status not in ALLOWED_STATUSES:
        report.error(
            "status_enum",
            rec.file,
            f"{qid}: invalid status {q_status!r} (allowed: {', '.join(ALLOWED_STATUSES)})",
        )
    elif q_status != "draft":
        report.warn(
            "draft_status",
            rec.file,
            f"{qid}: pilot question status is {q_status!r} (expected 'draft' before review)",
        )

    words = text.split()
    wc = len(words)
    is_monologue = q.get("task_type") == "extended_monologue"

    if is_monologue:
        if wc < 18 or wc > 65:
            report.warn(
                "length_naturalness",
                rec.file,
                f"{qid}: extended_monologue length is {wc} words (recommended 18-65 words)",
            )
    else:
        if wc < 6 or wc > 28:
            report.warn(
                "length_naturalness",
                rec.file,
                f"{qid}: question length is {wc} words (recommended 6-28 words)",
            )
        if DOUBLE_BARRELLED_RE.search(text):
            report.warn(
                "double_barrelled",
                rec.file,
                f"{qid}: potential double-barrelled question; consider moving second part to gentle_probe",
            )

    if text.count("?") > 1:
        report.warn(
            "compound_question",
            rec.file,
            f"{qid}: multiple question marks in single prompt; consider moving follow-up to gentle_probe",
        )

    probe = q.get("gentle_probe")
    if isinstance(probe, str):
        pwc = len(probe.split())
        if pwc < 4 or pwc > 26:
            report.warn(
                "length_naturalness",
                rec.file,
                f"{qid}: gentle_probe length is {pwc} words (recommended 4-26 words)",
            )


def _check_duplicates_and_semantics(records: list[QuestionRecord], report: ValidationReport) -> None:
    seen_ids: dict[str, str] = {}
    seen_texts: dict[str, tuple[str, str]] = {}

    for rec in records:
        if rec.qid in seen_ids:
            report.error(
                "unique_ids",
                rec.file,
                f"duplicate question id {rec.qid!r} (already seen in {seen_ids[rec.qid]})",
            )
        else:
            seen_ids[rec.qid] = rec.file

        norm = normalize_exact_text(rec.text)
        if norm in seen_texts:
            prev_file, prev_id = seen_texts[norm]
            report.error(
                "exact_duplicate",
                rec.file,
                f"{rec.qid} duplicates exact wording of {prev_id} ({prev_file}): {rec.text!r}",
            )
        else:
            seen_texts[norm] = (rec.file, rec.qid)

    # Lightweight local heuristic for potential semantic duplicates (warnings only).
    tok_cache = [semantic_tokens(r.text) for r in records]
    ngram_cache = [char_ngrams(r.text, 4) for r in records]

    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            ri, rj = records[i], records[j]
            if normalize_exact_text(ri.text) == normalize_exact_text(rj.text):
                continue
            ti, tj = tok_cache[i], tok_cache[j]
            inter = ti & tj
            tok_jac = jaccard(ti, tj)
            min_len = min(len(ti), len(tj))
            overlap = (len(inter) / min_len) if min_len > 0 else 0.0
            c4_jac = jaccard(ngram_cache[i], ngram_cache[j])

            is_single_core_match = len(ti) == 1 and len(tj) == 1 and ti == tj
            is_tok_dup = tok_jac >= 0.45 and (len(inter) >= 2 or is_single_core_match)
            is_overlap_dup = overlap >= 0.70 and len(inter) >= 3
            is_ngram_dup = c4_jac >= 0.50

            if is_tok_dup or is_overlap_dup or is_ngram_dup:
                report.warn(
                    "semantic_duplicate",
                    rj.file,
                    (
                        f"potential semantic overlap ({ri.file}:{ri.qid} <-> {rj.file}:{rj.qid}; "
                        f"tok_jaccard={tok_jac:.2f}, overlap={overlap:.2f}, char4={c4_jac:.2f}, "
                        f"shared={sorted(inter)}): {ri.text!r}  <-->  {rj.text!r}"
                    ),
                )


def validate_paths(
    json_files: list[Path],
    schemas_dir: Path,
) -> ValidationReport:
    report = ValidationReport()
    intro_schema = json.loads((schemas_dir / "intro_scenario.schema.json").read_text(encoding="utf-8"))
    ladder_schema = json.loads((schemas_dir / "topic_ladder.schema.json").read_text(encoding="utf-8"))

    all_records: list[QuestionRecord] = []
    cross_file_skip_refs: list[tuple[str, str, str]] = []

    for path in sorted(json_files):
        fname = path.name
        report.files_checked += 1
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            report.error("json_parse", fname, f"failed to parse JSON: {exc}")
            continue

        if not isinstance(doc, dict):
            report.error("schema", fname, "top-level JSON value must be an object")
            continue

        if "scenario_id" in doc:
            kind = "intro"
            validate_json_schema(doc, intro_schema, fname, report)
            _check_source_provenance(doc, fname, report)
            _check_no_band_labels(doc, fname, report)
            _validate_intro_specific(doc, fname, report)
            slots = doc.get("routing_rules", {}).get("skip_if_already_answered", {}).get("slots", {})
            if isinstance(slots, dict):
                for slot_name, slot_rule in slots.items():
                    if isinstance(slot_rule, dict) and isinstance(slot_rule.get("skip_question_ids"), list):
                        for sid in slot_rule["skip_question_ids"]:
                            if isinstance(sid, str) and not sid.startswith("intro_"):
                                cross_file_skip_refs.append((fname, slot_name, sid))
        elif "ladder_id" in doc:
            kind = "ladder"
            validate_json_schema(doc, ladder_schema, fname, report)
            _check_source_provenance(doc, fname, report)
            _check_no_band_labels(doc, fname, report)
            _validate_ladder_specific(doc, fname, report)
        else:
            report.error("schema", fname, "unrecognized Speaking V1 document type (missing scenario_id or ladder_id)")
            continue

        questions = doc.get("questions", [])
        if isinstance(questions, list):
            for q in questions:
                if not isinstance(q, dict):
                    continue
                qid = str(q.get("id", "<missing>"))
                text = str(q.get("text", ""))
                rec = QuestionRecord(file=fname, kind=kind, qid=qid, text=text, raw=q)
                all_records.append(rec)
                report.questions_checked += 1
                _validate_question_common(rec, report)

    if any(r.kind == "ladder" for r in all_records):
        known_ids = {r.qid for r in all_records}
        for fname, slot_name, sid in cross_file_skip_refs:
            if sid not in known_ids:
                report.error(
                    "intro_routing",
                    fname,
                    f"skip_if_already_answered.slots.{slot_name} references unknown ladder question {sid!r}",
                )

    _check_duplicates_and_semantics(all_records, report)
    return report


def format_report(report: ValidationReport) -> str:
    mode = "jsonschema (Draft 2020-12)" if jsonschema is not None else "stdlib-fallback"
    lines = [
        f"Alua Speaking V1 Validator [{mode}]",
        f"Checked {report.files_checked} file(s), {report.questions_checked} question(s).",
        "",
    ]

    if report.errors:
        lines.append(f"ERRORS ({len(report.errors)}):")
        for issue in report.errors:
            lines.append(f"  [ERROR] [{issue.check}] {issue.file}: {issue.message}")
        lines.append("")
    else:
        lines.append("ERRORS (0): none")

    if report.warnings:
        lines.append(f"WARNINGS ({len(report.warnings)}):")
        for issue in report.warnings:
            lines.append(f"  [WARN]  [{issue.check}] {issue.file}: {issue.message}")
        lines.append("")
    else:
        lines.append("WARNINGS (0): none")

    status = "PASS" if not report.errors else "FAIL"
    lines.append(f"Result: {status} ({len(report.errors)} error(s), {len(report.warnings)} warning(s))")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Validate Alua Speaking V1 dataset files.")
    parser.add_argument(
        "files",
        nargs="*",
        type=Path,
        help="Optional specific JSON dataset files to validate (defaults to data/speaking_v1/*.json).",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=repo_root / "data/speaking_v1",
        help="Directory containing Speaking V1 JSON files.",
    )
    parser.add_argument(
        "--schemas-dir",
        type=Path,
        default=repo_root / "data/speaking_v1/schemas",
        help="Directory containing intro_scenario.schema.json and topic_ladder.schema.json.",
    )
    args = parser.parse_args(argv)

    json_files = list(args.files) if args.files else sorted(args.data_dir.glob("*.json"))
    if not json_files:
        print(f"No JSON dataset files found in {args.data_dir}", file=sys.stderr)
        return 1

    report = validate_paths(json_files, args.schemas_dir)
    print(format_report(report))
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
