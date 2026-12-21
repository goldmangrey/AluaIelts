"""Automated tests for Speaking V1 local voice prototype."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest

from app.modules.speaking.engine import SpeakingEngine, SpeakingSessionError, load_speaking_dataset
from app.modules.speaking.providers import (
    ProviderError,
    ReasoningResult,
    SpeakingProviders,
    STTResult,
    TTSResult,
)


class FakeProviders(SpeakingProviders):
    def __init__(self) -> None:
        super().__init__(
            groq_api_key="test-groq",
            groq_stt_model="whisper-large-v3-turbo",
            gemini_api_key="test-gemini",
            gemini_model="gemini-2.5-flash-lite",
            google_tts_api_key="test-tts",
            google_tts_use_adc=False,
            tts_cache_dir="/tmp/alua-speaking-test-cache",
        )
        self.transcripts: list[str] = []
        self.reasoning_queue: list[ReasoningResult] = []
        self.stt_error: ProviderError | None = None
        self.stt_delay: float = 0.0

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        mime_type: str | None = None,
        filename: str | None = None,
        timeout_seconds: float = 20.0,
    ) -> STTResult:
        if self.stt_delay:
            await asyncio.sleep(self.stt_delay)
        if self.stt_error:
            raise self.stt_error
        text = self.transcripts.pop(0) if self.transcripts else "I am doing well today."
        return STTResult(
            text=text,
            duration_seconds=3.5,
            latency_ms=42,
            cost_usd=0.000111,
        )

    async def reason_next_turn(
        self,
        *,
        recent_turns: list[dict[str, str]],
        known_facts: dict[str, str],
        current_branch: str,
        candidates: list[dict[str, str]],
        timeout_seconds: float = 15.0,
    ) -> ReasoningResult:
        if self.reasoning_queue:
            return self.reasoning_queue.pop(0)
        return ReasoningResult(
            next_question_id=candidates[0]["id"],
            reaction="Got it.",
            use_gentle_probe=False,
            extracted_facts={},
            latency_ms=35,
            input_tokens=120,
            output_tokens=20,
            cost_usd=0.00002,
            status="ok",
        )

    async def synthesize_speech(
        self,
        text: str,
        *,
        voice_name: str,
        allow_cache: bool,
        speaking_rate: float = 1.0,
        timeout_seconds: float = 15.0,
    ) -> TTSResult:
        return TTSResult(
            audio_bytes=b"FAKE_MP3_BYTES",
            mime_type="audio/mpeg",
            voice_name=voice_name,
            latency_ms=12,
            cache_hit=allow_cache,
            characters=len(text),
            cost_usd=0.0 if allow_cache else len(text) * 0.00003,
        )


def _make_engine(providers: FakeProviders | None = None, **kwargs: Any) -> SpeakingEngine:
    return SpeakingEngine(
        dataset=load_speaking_dataset(),
        providers=providers or FakeProviders(),
        **kwargs,
    )


def test_load_28_questions() -> None:
    ds = load_speaking_dataset()
    assert ds.total_questions == 28
    assert len(ds.intro_scenario["questions"]) == 14
    assert len(ds.free_time_ladder["questions"]) == 14
    assert "intro_greeting_01" in ds.questions_by_id
    assert "free_time_q14" in ds.questions_by_id


@pytest.mark.asyncio
async def test_intro_routing_sequence() -> None:
    providers = FakeProviders()
    engine = _make_engine(providers)

    start = await engine.start_session()
    assert start["question_id"] == "intro_greeting_01"
    sid = start["session_id"]

    # Turn 1: neutral greeting -> routes to fork
    providers.transcripts.append("Pretty good, thanks for asking!")
    t1 = await engine.process_turn(sid, audio_bytes=b"audio1", expected_turn_number=0)
    assert t1["question_id"] == "intro_fork_01"

    # Turn 2: work -> routes to work branch
    providers.transcripts.append("I work full-time as a designer.")
    t2 = await engine.process_turn(sid, audio_bytes=b"audio2", expected_turn_number=1)
    assert t2["branch"] == "work"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("utterance", "expected_branches"),
    [
        ("I work as an accountant.", {"work"}),
        ("I am studying biology at university.", {"study"}),
        ("I work part-time and I am also studying at university.", {"work", "study"}),
        ("I am taking a break right now, neither working nor studying.", {"hometown_home"}),
    ],
)
async def test_fork_work_study_both_neither(utterance: str, expected_branches: set[str]) -> None:
    providers = FakeProviders()
    engine = _make_engine(providers)
    sid = (await engine.start_session())["session_id"]

    providers.transcripts.append("My day has been fine.")
    await engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0)

    providers.transcripts.append(utterance)
    t2 = await engine.process_turn(sid, audio_bytes=b"a2", expected_turn_number=1)
    assert t2["branch"] in expected_branches


@pytest.mark.asyncio
async def test_skip_already_answered() -> None:
    providers = FakeProviders()
    engine = _make_engine(providers)
    sid = (await engine.start_session())["session_id"]

    # During greeting, learner already reveals occupation_status + job_or_major_title!
    providers.transcripts.append("Busy day! I work as a software engineer.")
    t1 = await engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0)
    # Should skip intro_fork_01 AND skip intro_work_01 -> go straight to intro_work_02
    assert t1["question_id"] != "intro_fork_01"
    assert t1["question_id"] != "intro_work_01"
    assert t1["branch"] == "work"


@pytest.mark.asyncio
async def test_no_repeated_questions() -> None:
    providers = FakeProviders()
    engine = _make_engine(providers)
    sid = (await engine.start_session())["session_id"]

    asked: list[str] = ["intro_greeting_01"]
    for i in range(12):
        providers.transcripts.append(f"Answer number {i} about my routine and city.")
        res = await engine.process_turn(sid, audio_bytes=b"audio", expected_turn_number=i)
        if res["finished"]:
            break
        if not res.get("is_gentle_probe"):
            assert res["question_id"] not in asked
            asked.append(res["question_id"])


@pytest.mark.asyncio
async def test_invalid_gemini_json_fallback() -> None:
    providers = FakeProviders()
    providers.reasoning_queue.append(
        ReasoningResult(
            next_question_id=None,
            reaction="",
            use_gentle_probe=False,
            extracted_facts={},
            latency_ms=25,
            input_tokens=100,
            output_tokens=5,
            cost_usd=0.00001,
            status="fallback_invalid_json",
        )
    )
    engine = _make_engine(providers)
    sid = (await engine.start_session())["session_id"]
    providers.transcripts.append("Good day.")
    res = await engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0)
    assert res["question_id"] == "intro_fork_01"
    assert res["metrics"]["gemini_status"] == "fallback_invalid_json"


@pytest.mark.asyncio
async def test_unknown_gemini_question_id_fallback() -> None:
    providers = FakeProviders()
    providers.reasoning_queue.append(
        ReasoningResult(
            next_question_id="nonexistent_question_999",
            reaction="Sure.",
            use_gentle_probe=False,
            extracted_facts={},
            latency_ms=25,
            input_tokens=100,
            output_tokens=10,
            cost_usd=0.00001,
            status="ok",
        )
    )
    engine = _make_engine(providers)
    sid = (await engine.start_session())["session_id"]
    providers.transcripts.append("Good day.")
    res = await engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0)
    assert res["question_id"] == "intro_fork_01"
    assert res["metrics"]["gemini_status"] == "fallback_unknown_id"


@pytest.mark.asyncio
async def test_empty_transcript_does_not_advance_question() -> None:
    providers = FakeProviders()
    engine = _make_engine(providers)
    sid = (await engine.start_session())["session_id"]
    providers.transcripts.append("   ")
    res = await engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0)
    assert res["empty_transcript"] is True
    assert res["turn_number"] == 0
    assert res["question_id"] == "intro_greeting_01"


@pytest.mark.asyncio
async def test_provider_timeout_stt_and_gemini() -> None:
    providers = FakeProviders()
    engine = _make_engine(providers)
    sid = (await engine.start_session())["session_id"]

    # STT timeout surfaces cleanly
    providers.stt_error = ProviderError("stt_timeout", "Groq STT request timed out.")
    with pytest.raises(SpeakingSessionError) as exc_info:
        await engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0)
    assert exc_info.value.code == "stt_timeout"

    # Gemini timeout falls back deterministically
    providers.stt_error = None
    providers.transcripts.append("My day is great.")
    providers.reasoning_queue.append(
        ReasoningResult(
            next_question_id=None,
            reaction="",
            use_gentle_probe=False,
            extracted_facts={},
            latency_ms=15000,
            input_tokens=None,
            output_tokens=None,
            cost_usd=None,
            status="fallback_timeout",
        )
    )
    res = await engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0)
    assert res["question_id"] == "intro_fork_01"
    assert res["metrics"]["gemini_status"] == "fallback_timeout"


@pytest.mark.asyncio
async def test_duplicate_turn_protection() -> None:
    providers = FakeProviders()
    providers.stt_delay = 0.05
    engine = _make_engine(providers)
    sid = (await engine.start_session())["session_id"]

    # Concurrent turn
    t1 = asyncio.create_task(engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0))
    await asyncio.sleep(0.01)
    with pytest.raises(SpeakingSessionError) as exc_info:
        await engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0)
    assert exc_info.value.code == "turn_in_progress"
    await t1

    # Stale turn_number
    with pytest.raises(SpeakingSessionError) as exc_info2:
        await engine.process_turn(sid, audio_bytes=b"a2", expected_turn_number=0)
    assert exc_info2.value.code == "duplicate_or_stale_turn"


@pytest.mark.asyncio
async def test_stop_during_processing_or_finish() -> None:
    providers = FakeProviders()
    engine = _make_engine(providers)
    sid = (await engine.start_session())["session_id"]

    finish_res = engine.finish_session(sid)
    assert finish_res["finished"] is True

    with pytest.raises(SpeakingSessionError) as exc_info:
        await engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0)
    assert exc_info.value.code == "session_finished"


@pytest.mark.asyncio
async def test_session_expiration() -> None:
    providers = FakeProviders()
    engine = _make_engine(providers, session_ttl_seconds=10)
    sid = (await engine.start_session())["session_id"]
    engine.sessions[sid].last_activity_at = time.time() - 20

    with pytest.raises(SpeakingSessionError) as exc_info:
        await engine.process_turn(sid, audio_bytes=b"a1", expected_turn_number=0)
    assert exc_info.value.code == "session_expired"
