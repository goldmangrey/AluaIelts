"""Deterministic conversation controller & in-memory session store for Speaking V1."""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from app.modules.speaking.providers import (
    ProviderError,
    ReasoningResult,
    SpeakingProviders,
    STTResult,
    TTSResult,
)

TTSMode = Literal["cached_question", "reaction_plus_question"]

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[4] / "data" / "speaking_v1"

_WORK_RE = re.compile(
    r"\b(i work|working|my job|full[- ]time|part[- ]time|freelance|self[- ]employed|"
    r"software engineer|developer|designer|teacher|manager|analyst|accountant|nurse|doctor)\b",
    re.IGNORECASE,
)
_STUDY_RE = re.compile(
    r"\b(i study|studying|student|university|college|school|"
    r"majoring|degree|undergraduate|masters|phd)\b",
    re.IGNORECASE,
)
_NEITHER_RE = re.compile(
    r"\b(taking a break|gap year|between jobs|job[- ]hunting|"
    r"unemployed|retired|on leave|neither)\b",
    re.IGNORECASE,
)
_CITY_RE = re.compile(
    r"\b(?:i live in|i'm from|i am from|living in|based in|"
    r"my hometown is)\s+([A-Z][a-zA-Z\s-]{2,24})",
    re.IGNORECASE,
)
_JOB_TITLE_RE = re.compile(
    r"\b(?:i work as (?:a|an)\s+|i'm (?:a|an)\s+|i am (?:a|an)\s+|"
    r"i study\s+|majoring in\s+)([a-zA-Z\s-]{3,32})",
    re.IGNORECASE,
)
_FREE_TIME_RE = re.compile(
    r"\b(?:in my free time|spare time|weekends?|to unwind|to relax)\b"
    r".{0,40}\b(?:i\s+(?:like|love|enjoy|usually|often)\s+[a-zA-Z\s-]{3,30})",
    re.IGNORECASE,
)


class SpeakingSessionError(RuntimeError):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass(frozen=True)
class SpeakingQuestion:
    id: str
    text: str
    gentle_probe: str
    branch: str
    topic: str
    task_type: str | None = None
    cognitive_fn: str | None = None


@dataclass(frozen=True)
class SpeakingDataset:
    intro_scenario: dict[str, Any]
    free_time_ladder: dict[str, Any]
    questions_by_id: dict[str, SpeakingQuestion]
    intro_by_branch: dict[str, list[SpeakingQuestion]]
    ladder_questions: list[SpeakingQuestion]
    entry_bridge: str
    skip_slots: dict[str, list[str]]

    @property
    def total_questions(self) -> int:
        return len(self.questions_by_id)


def load_speaking_dataset(data_dir: Path = DEFAULT_DATA_DIR) -> SpeakingDataset:
    intro_path = data_dir / "00_intro_work_study_hometown.json"
    ladder_path = data_dir / "01_free_time_and_lifestyle.json"

    intro_data = json.loads(intro_path.read_text(encoding="utf-8"))
    ladder_data = json.loads(ladder_path.read_text(encoding="utf-8"))

    questions_by_id: dict[str, SpeakingQuestion] = {}
    intro_by_branch: dict[str, list[SpeakingQuestion]] = {}
    for raw in intro_data["questions"]:
        q = SpeakingQuestion(
            id=raw["id"],
            text=raw["text"],
            gentle_probe=raw.get("gentle_probe", ""),
            branch=raw["branch"],
            topic="intro",
        )
        questions_by_id[q.id] = q
        intro_by_branch.setdefault(q.branch, []).append(q)

    ladder_questions: list[SpeakingQuestion] = []
    for raw in ladder_data["questions"]:
        q = SpeakingQuestion(
            id=raw["id"],
            text=raw["text"],
            gentle_probe=raw.get("gentle_probe", ""),
            branch="topic_ladder",
            topic=ladder_data["ladder_id"],
            task_type=raw.get("task_type"),
            cognitive_fn=raw.get("cognitive_fn"),
        )
        questions_by_id[q.id] = q
        ladder_questions.append(q)

    skip_slots_raw = intro_data["routing_rules"]["skip_if_already_answered"]["slots"]
    skip_slots = {
        slot_name: list(slot_cfg["skip_question_ids"])
        for slot_name, slot_cfg in skip_slots_raw.items()
    }

    return SpeakingDataset(
        intro_scenario=intro_data,
        free_time_ladder=ladder_data,
        questions_by_id=questions_by_id,
        intro_by_branch=intro_by_branch,
        ladder_questions=ladder_questions,
        entry_bridge=ladder_data["entry_bridge"],
        skip_slots=skip_slots,
    )


@dataclass
class SpeakingSession:
    session_id: str
    created_at: float
    last_activity_at: float
    voice_name: str
    tts_mode: TTSMode
    current_question_id: str
    current_branch: str = "greeting"
    turn_number: int = 0
    occupation_outcome: str | None = None
    fork_clarification_used: bool = False
    work_study_asked: int = 0
    hometown_asked: int = 0
    handoff_done: bool = False
    asked_question_ids: list[str] = field(default_factory=list)
    probed_question_ids: set[str] = field(default_factory=set)
    known_facts: dict[str, str] = field(default_factory=dict)
    recent_turns: list[dict[str, str]] = field(default_factory=list)
    total_cost_usd: float = 0.0
    in_flight: bool = False
    finished: bool = False
    last_spoken_text: str = ""


def _extract_facts_heuristic(transcript: str, current_branch: str) -> dict[str, str]:
    facts: dict[str, str] = {}
    has_neither = bool(_NEITHER_RE.search(transcript))
    has_work = bool(_WORK_RE.search(transcript))
    has_study = bool(_STUDY_RE.search(transcript))

    if has_neither:
        facts["occupation_status"] = "neither"
    elif has_work and has_study:
        facts["occupation_status"] = "both"
    elif has_work:
        facts["occupation_status"] = "work"
    elif has_study:
        facts["occupation_status"] = "study"
    elif current_branch == "fork":
        facts["occupation_status"] = "ambiguous"

    city_match = _CITY_RE.search(transcript)
    if city_match:
        facts["location_city"] = city_match.group(1).strip(" .,!?")

    job_match = _JOB_TITLE_RE.search(transcript)
    if job_match and (has_work or has_study or current_branch in {"work", "study", "fork"}):
        facts["job_or_major_title"] = job_match.group(1).strip(" .,!?")

    ft_match = _FREE_TIME_RE.search(transcript)
    if ft_match:
        facts["free_time_activity"] = ft_match.group(0).strip(" .,!?")

    return facts


class SpeakingEngine:
    """Manages in-memory Speaking V1 sessions and turn orchestration."""

    def __init__(
        self,
        *,
        dataset: SpeakingDataset | None = None,
        providers: SpeakingProviders,
        session_ttl_seconds: int = 1800,
        max_turns: int = 25,
        max_audio_bytes: int = 10 * 1024 * 1024,
        default_voice: str = "en-GB-Chirp3-HD-Aoede",
    ) -> None:
        self.dataset = dataset or load_speaking_dataset()
        self.providers = providers
        self.session_ttl_seconds = session_ttl_seconds
        self.max_turns = max_turns
        self.max_audio_bytes = max_audio_bytes
        self.default_voice = default_voice
        self.sessions: dict[str, SpeakingSession] = {}

    def _purge_expired(self, now: float) -> None:
        expired = [
            sid
            for sid, sess in self.sessions.items()
            if (now - sess.last_activity_at) > self.session_ttl_seconds
        ]
        for sid in expired:
            del self.sessions[sid]

    def _get_active_session(self, session_id: str, now: float | None = None) -> SpeakingSession:
        ts = now if now is not None else time.time()
        session = self.sessions.get(session_id)
        if session is None:
            raise SpeakingSessionError(404, "session_not_found", "Speaking session not found.")
        if (ts - session.last_activity_at) > self.session_ttl_seconds:
            del self.sessions[session_id]
            raise SpeakingSessionError(410, "session_expired", "Speaking session has expired.")
        if session.finished:
            raise SpeakingSessionError(
                409, "session_finished", "Speaking session is already finished."
            )
        return session

    def _skip_ids(self, session: SpeakingSession) -> set[str]:
        skipped: set[str] = set()
        for slot_name, q_ids in self.dataset.skip_slots.items():
            if slot_name == "occupation_status":
                status = session.known_facts.get("occupation_status")
                if status and status != "ambiguous":
                    skipped.update(q_ids)
            elif session.known_facts.get(slot_name):
                skipped.update(q_ids)
        return skipped

    def _unasked_in_branch(self, session: SpeakingSession, branch: str) -> list[SpeakingQuestion]:
        asked = set(session.asked_question_ids)
        skipped = self._skip_ids(session)
        if branch == "topic_ladder":
            pool = self.dataset.ladder_questions
        else:
            pool = self.dataset.intro_by_branch.get(branch, [])
        return [q for q in pool if q.id not in asked and q.id not in skipped]

    def _select_candidates(
        self, session: SpeakingSession
    ) -> tuple[str, list[SpeakingQuestion], bool]:
        """Return (target_branch, 2-4 candidate questions, is_handoff)."""
        # 1. Greeting -> Fork (unless occupation_status already known)
        if session.current_branch == "greeting":
            occ = session.known_facts.get("occupation_status")
            if occ and occ != "ambiguous":
                session.occupation_outcome = occ
            else:
                fork_qs = self._unasked_in_branch(session, "fork")
                if fork_qs:
                    return "fork", fork_qs[:4], False

        # 2. Fork -> determine occupation_outcome
        if session.current_branch == "fork" and not session.occupation_outcome:
            occ = session.known_facts.get("occupation_status")
            if occ in {"work", "study", "both", "neither"}:
                session.occupation_outcome = occ
            elif not session.fork_clarification_used:
                session.occupation_outcome = "ambiguous"
            else:
                session.occupation_outcome = "neither"

        outcome = session.occupation_outcome

        # 3. Work / Study / Both branches (capped at max_branch_questions = 3)
        if outcome in {"work", "study", "both"} and session.work_study_asked < 3:
            if outcome == "work":
                qs = self._unasked_in_branch(session, "work")
                if qs:
                    return "work", qs[:4], False
            elif outcome == "study":
                qs = self._unasked_in_branch(session, "study")
                if qs:
                    return "study", qs[:4], False
            elif outcome == "both":
                work_qs = self._unasked_in_branch(session, "work")
                study_qs = self._unasked_in_branch(session, "study")
                # Primary first (work up to 2, then study complementary), or mix
                if session.current_branch != "study" and work_qs and session.work_study_asked < 2:
                    return "work", work_qs[:4], False
                if study_qs:
                    return "study", study_qs[:4], False
                if work_qs:
                    return "work", work_qs[:4], False

        # 4. Hometown / Home branch (2-3 questions)
        if session.hometown_asked < 2:
            home_qs = self._unasked_in_branch(session, "hometown_home")
            if home_qs:
                return "hometown_home", home_qs[:4], False

        # 5. Topic Ladder (01_free_time_and_lifestyle)
        ladder_qs = self._unasked_in_branch(session, "topic_ladder")
        if ladder_qs:
            is_handoff = not session.handoff_done
            return "topic_ladder", ladder_qs[:4], is_handoff

        return "finished", [], False

    async def start_session(
        self,
        *,
        voice_name: str | None = None,
        tts_mode: TTSMode = "cached_question",
    ) -> dict[str, Any]:
        now = time.time()
        self._purge_expired(now)

        selected_voice = voice_name or self.default_voice
        greeting = self.dataset.questions_by_id["intro_greeting_01"]

        tts_error: str | None = None
        audio_b64: str | None = None
        audio_mime: str | None = None
        tts_res: TTSResult | None = None
        try:
            tts_res = await self.providers.synthesize_speech(
                greeting.text,
                voice_name=selected_voice,
                allow_cache=(tts_mode == "cached_question"),
            )
            audio_b64 = __import__("base64").b64encode(tts_res.audio_bytes).decode("ascii")
            audio_mime = tts_res.mime_type
        except ProviderError as exc:
            tts_error = exc.code

        session_id = str(uuid.uuid4())
        session = SpeakingSession(
            session_id=session_id,
            created_at=now,
            last_activity_at=now,
            voice_name=selected_voice,
            tts_mode=tts_mode,
            current_question_id=greeting.id,
            current_branch=greeting.branch,
            turn_number=0,
            asked_question_ids=[greeting.id],
            last_spoken_text=greeting.text,
        )
        if tts_res and tts_res.cost_usd is not None:
            session.total_cost_usd += tts_res.cost_usd

        self.sessions[session_id] = session
        return {
            "session_id": session_id,
            "turn_number": 0,
            "question_id": greeting.id,
            "topic": greeting.topic,
            "branch": greeting.branch,
            "lua_text": greeting.text,
            "audio_base64": audio_b64,
            "audio_mime_type": audio_mime,
            "voice_name": selected_voice,
            "tts_mode": tts_mode,
            "tts_latency_ms": tts_res.latency_ms if tts_res else None,
            "tts_cache_hit": tts_res.cache_hit if tts_res else None,
            "tts_error": tts_error,
            "estimated_cost_usd": tts_res.cost_usd if tts_res else None,
            "session_total_cost_usd": session.total_cost_usd,
        }

    async def process_turn(
        self,
        session_id: str,
        *,
        audio_bytes: bytes,
        mime_type: str | None = None,
        filename: str | None = None,
        expected_turn_number: int | None = None,
        tts_mode: TTSMode | None = None,
        voice_name: str | None = None,
    ) -> dict[str, Any]:
        total_started = time.perf_counter()
        now = time.time()
        session = self._get_active_session(session_id, now=now)

        if session.in_flight:
            raise SpeakingSessionError(
                409, "turn_in_progress", "Another turn is already being processed for this session."
            )
        if expected_turn_number is not None and expected_turn_number != session.turn_number:
            raise SpeakingSessionError(
                409,
                "duplicate_or_stale_turn",
                f"Expected turn {session.turn_number}, got {expected_turn_number}.",
            )
        if not audio_bytes:
            raise SpeakingSessionError(400, "empty_audio", "Audio payload is empty.")
        if len(audio_bytes) > self.max_audio_bytes:
            raise SpeakingSessionError(
                413,
                "audio_too_large",
                f"Audio exceeds maximum allowed size of {self.max_audio_bytes} bytes.",
            )

        session.in_flight = True
        try:
            active_tts_mode = tts_mode or session.tts_mode
            active_voice = voice_name or session.voice_name
            session.tts_mode = active_tts_mode
            session.voice_name = active_voice

            # 1. STT
            try:
                stt_res: STTResult = await self.providers.transcribe(
                    audio_bytes, mime_type=mime_type, filename=filename
                )
            except ProviderError as exc:
                raise SpeakingSessionError(502, exc.code, exc.message) from exc

            transcript = stt_res.text.strip()
            if stt_res.cost_usd is not None:
                session.total_cost_usd += stt_res.cost_usd

            current_q = self.dataset.questions_by_id[session.current_question_id]

            # 2. Empty transcript guard: gently ask learner to repeat without advancing question
            if not transcript:
                repeat_text = (
                    current_q.gentle_probe
                    if current_q.gentle_probe
                    else "Sorry, I didn't quite catch that — could you say that again?"
                )
                tts_res = await self._safe_tts(
                    repeat_text,
                    voice_name=active_voice,
                    allow_cache=(active_tts_mode == "cached_question"),
                )
                if tts_res and tts_res.cost_usd is not None:
                    session.total_cost_usd += tts_res.cost_usd
                session.last_activity_at = time.time()
                total_ms = round((time.perf_counter() - total_started) * 1000)
                return self._build_turn_response(
                    session=session,
                    question=current_q,
                    transcript="",
                    reaction="",
                    lua_text=repeat_text,
                    stt_res=stt_res,
                    reasoning_res=None,
                    tts_res=tts_res,
                    total_ms=total_ms,
                    finished=False,
                    empty_transcript=True,
                )

            # 3. Update context & facts heuristically first
            session.turn_number += 1
            session.recent_turns.append(
                {"question_id": current_q.id, "lua": current_q.text, "learner": transcript}
            )
            heuristic_facts = _extract_facts_heuristic(transcript, session.current_branch)
            for k, v in heuristic_facts.items():
                if k == "occupation_status":
                    if v != "ambiguous" or "occupation_status" not in session.known_facts:
                        session.known_facts[k] = v
                elif k not in session.known_facts:
                    session.known_facts[k] = v

            # Check if we hit max_turns
            if session.turn_number >= self.max_turns:
                closing = (
                    "Thank you so much for chatting with me today! "
                    "We've covered a lot of ground, and that wraps up our practice session."
                )
                session.finished = True
                tts_res = await self._safe_tts(
                    closing,
                    voice_name=active_voice,
                    allow_cache=True,
                )
                if tts_res and tts_res.cost_usd is not None:
                    session.total_cost_usd += tts_res.cost_usd
                session.last_activity_at = time.time()
                total_ms = round((time.perf_counter() - total_started) * 1000)
                return self._build_turn_response(
                    session=session,
                    question=current_q,
                    transcript=transcript,
                    reaction="",
                    lua_text=closing,
                    stt_res=stt_res,
                    reasoning_res=None,
                    tts_res=tts_res,
                    total_ms=total_ms,
                    finished=True,
                )

            # 4. Handle ambiguous fork clarification (max 1 gentle_probe retry)
            if (
                current_q.id == "intro_fork_01"
                and session.known_facts.get("occupation_status") == "ambiguous"
                and not session.fork_clarification_used
            ):
                session.fork_clarification_used = True
                probe_text = current_q.gentle_probe
                tts_res = await self._safe_tts(
                    probe_text,
                    voice_name=active_voice,
                    allow_cache=(active_tts_mode == "cached_question"),
                )
                if tts_res and tts_res.cost_usd is not None:
                    session.total_cost_usd += tts_res.cost_usd
                session.last_spoken_text = probe_text
                session.last_activity_at = time.time()
                total_ms = round((time.perf_counter() - total_started) * 1000)
                return self._build_turn_response(
                    session=session,
                    question=current_q,
                    transcript=transcript,
                    reaction="",
                    lua_text=probe_text,
                    stt_res=stt_res,
                    reasoning_res=None,
                    tts_res=tts_res,
                    total_ms=total_ms,
                    finished=False,
                    is_gentle_probe=True,
                )

            # 5. Select 2-4 valid candidates
            target_branch, candidates, is_handoff = self._select_candidates(session)
            if target_branch == "finished" or not candidates:
                closing = (
                    "Thank you for sharing all of that with me! "
                    "We've completed all the questions in this prototype session."
                )
                session.finished = True
                tts_res = await self._safe_tts(closing, voice_name=active_voice, allow_cache=True)
                if tts_res and tts_res.cost_usd is not None:
                    session.total_cost_usd += tts_res.cost_usd
                session.last_activity_at = time.time()
                total_ms = round((time.perf_counter() - total_started) * 1000)
                return self._build_turn_response(
                    session=session,
                    question=current_q,
                    transcript=transcript,
                    reaction="",
                    lua_text=closing,
                    stt_res=stt_res,
                    reasoning_res=None,
                    tts_res=tts_res,
                    total_ms=total_ms,
                    finished=True,
                )

            # 6. Call Gemini Flash-Lite to pick among candidates
            candidate_payload = [
                {
                    "id": q.id,
                    "text": q.text,
                    "branch": q.branch,
                    "task_type": q.task_type or "intro",
                }
                for q in candidates
            ]
            reasoning_res: ReasoningResult = await self.providers.reason_next_turn(
                recent_turns=session.recent_turns,
                known_facts=session.known_facts,
                current_branch=target_branch,
                candidates=candidate_payload,
            )
            if reasoning_res.cost_usd is not None:
                session.total_cost_usd += reasoning_res.cost_usd

            # Merge any Gemini-extracted facts
            for k, v in reasoning_res.extracted_facts.items():
                if k in {
                    "occupation_status",
                    "job_or_major_title",
                    "location_city",
                    "free_time_activity",
                }:
                    if k == "occupation_status" and v in {
                        "work",
                        "study",
                        "both",
                        "neither",
                        "ambiguous",
                    }:
                        if v != "ambiguous" or "occupation_status" not in session.known_facts:
                            session.known_facts[k] = v
                    elif k != "occupation_status" and k not in session.known_facts:
                        session.known_facts[k] = v

            # 7. Validate Gemini choice; deterministic fallback if invalid/unknown
            candidate_map = {q.id: q for q in candidates}
            asked_set = set(session.asked_question_ids)
            chosen_q: SpeakingQuestion | None = None
            if (
                reasoning_res.next_question_id
                and reasoning_res.next_question_id in candidate_map
                and reasoning_res.next_question_id not in asked_set
            ):
                chosen_q = candidate_map[reasoning_res.next_question_id]
            else:
                if reasoning_res.status == "ok" and reasoning_res.next_question_id:
                    reasoning_res.status = "fallback_unknown_id"
                chosen_q = candidates[0]

            # Update session branch & counters
            session.current_question_id = chosen_q.id
            session.current_branch = chosen_q.branch
            session.asked_question_ids.append(chosen_q.id)
            if chosen_q.branch in {"work", "study"}:
                session.work_study_asked += 1
            elif chosen_q.branch == "hometown_home":
                session.hometown_asked += 1
            elif chosen_q.branch == "topic_ladder":
                session.handoff_done = True

            # 8. Compose Lua text & synthesize TTS (Mode A vs Mode B)
            reaction = reasoning_res.reaction if active_tts_mode == "reaction_plus_question" else ""
            parts: list[str] = []
            if reaction:
                parts.append(reaction)
            if is_handoff:
                parts.append(self.dataset.entry_bridge)
            parts.append(chosen_q.text)
            lua_text = " ".join(p.strip() for p in parts if p.strip())

            allow_cache = active_tts_mode == "cached_question" and not reaction
            tts_res = await self._safe_tts(
                lua_text, voice_name=active_voice, allow_cache=allow_cache
            )
            if tts_res and tts_res.cost_usd is not None:
                session.total_cost_usd += tts_res.cost_usd

            session.last_spoken_text = lua_text
            session.last_activity_at = time.time()
            total_ms = round((time.perf_counter() - total_started) * 1000)
            return self._build_turn_response(
                session=session,
                question=chosen_q,
                transcript=transcript,
                reaction=reaction,
                lua_text=lua_text,
                stt_res=stt_res,
                reasoning_res=reasoning_res,
                tts_res=tts_res,
                total_ms=total_ms,
                finished=False,
            )
        finally:
            session.in_flight = False

    async def _safe_tts(self, text: str, *, voice_name: str, allow_cache: bool) -> TTSResult | None:
        try:
            return await self.providers.synthesize_speech(
                text, voice_name=voice_name, allow_cache=allow_cache
            )
        except ProviderError:
            return None

    def _build_turn_response(
        self,
        *,
        session: SpeakingSession,
        question: SpeakingQuestion,
        transcript: str,
        reaction: str,
        lua_text: str,
        stt_res: STTResult,
        reasoning_res: ReasoningResult | None,
        tts_res: TTSResult | None,
        total_ms: int,
        finished: bool,
        empty_transcript: bool = False,
        is_gentle_probe: bool = False,
    ) -> dict[str, Any]:
        import base64

        turn_cost_parts = [
            c
            for c in (
                stt_res.cost_usd,
                reasoning_res.cost_usd if reasoning_res else None,
                tts_res.cost_usd if tts_res else None,
            )
            if c is not None
        ]
        turn_cost_usd = sum(turn_cost_parts) if turn_cost_parts else None

        return {
            "session_id": session.session_id,
            "turn_number": session.turn_number,
            "question_id": question.id,
            "topic": question.topic,
            "branch": question.branch,
            "transcript": transcript,
            "empty_transcript": empty_transcript,
            "is_gentle_probe": is_gentle_probe,
            "reaction": reaction,
            "lua_text": lua_text,
            "audio_base64": (
                base64.b64encode(tts_res.audio_bytes).decode("ascii") if tts_res else None
            ),
            "audio_mime_type": tts_res.mime_type if tts_res else None,
            "voice_name": session.voice_name,
            "tts_mode": session.tts_mode,
            "finished": finished,
            "known_facts": dict(session.known_facts),
            "metrics": {
                "stt_latency_ms": stt_res.latency_ms,
                "stt_audio_seconds": stt_res.duration_seconds,
                "gemini_latency_ms": reasoning_res.latency_ms if reasoning_res else None,
                "gemini_status": reasoning_res.status if reasoning_res else "skipped",
                "gemini_input_tokens": reasoning_res.input_tokens if reasoning_res else None,
                "gemini_output_tokens": reasoning_res.output_tokens if reasoning_res else None,
                "tts_latency_ms": tts_res.latency_ms if tts_res else None,
                "tts_cache_hit": tts_res.cache_hit if tts_res else None,
                "tts_characters": tts_res.characters if tts_res else None,
                "total_processing_ms": total_ms,
                "turn_cost_usd": turn_cost_usd,
                "session_total_cost_usd": session.total_cost_usd,
            },
        }

    def finish_session(self, session_id: str) -> dict[str, Any]:
        session = self.sessions.get(session_id)
        if session is None:
            raise SpeakingSessionError(404, "session_not_found", "Speaking session not found.")
        session.finished = True
        return {
            "session_id": session.session_id,
            "turn_number": session.turn_number,
            "asked_question_ids": list(session.asked_question_ids),
            "session_total_cost_usd": session.total_cost_usd,
            "finished": True,
        }
