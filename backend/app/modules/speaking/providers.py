"""External provider integrations for Speaking V1 local prototype.

Providers:
- STT: Groq Whisper Large v3 Turbo (`whisper-large-v3-turbo`)
- Reasoning: Google Gemini Flash-Lite (`gemini-2.5-flash-lite`)
- TTS: Google Cloud Text-to-Speech (Chirp 3 HD preferred, Neural2 fallback)
"""

from __future__ import annotations

import base64
import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

try:
    import google.auth
    import google.auth.transport.requests
except ImportError:  # pragma: no cover
    google = None  # type: ignore[assignment]


GROQ_TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GEMINI_GENERATE_URL_TMPL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
GOOGLE_TTS_SYNTHESIZE_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"

# Confirmed pricing constants (USD)
GROQ_WHISPER_TURBO_USD_PER_HOUR = 0.04
GROQ_WHISPER_MIN_BILLED_SECONDS = 10.0
GEMINI_FLASH_LITE_INPUT_USD_PER_M = 0.10
GEMINI_FLASH_LITE_OUTPUT_USD_PER_M = 0.40
GOOGLE_TTS_CHIRP3_HD_USD_PER_CHAR = 0.000030  # $30 / 1M chars
GOOGLE_TTS_NEURAL2_USD_PER_CHAR = 0.000016  # $16 / 1M chars


@dataclass(frozen=True)
class VoicePreset:
    name: str
    language_code: str
    label: str
    tier: str
    notes: str


LUA_VOICE_PRESETS: tuple[VoicePreset, ...] = (
    VoicePreset(
        name="en-GB-Chirp3-HD-Aoede",
        language_code="en-GB",
        label="Aoede (UK · Chirp 3 HD)",
        tier="Chirp3-HD",
        notes="Warm, clear, soft British accent (recommended default)",
    ),
    VoicePreset(
        name="en-GB-Chirp3-HD-Leda",
        language_code="en-GB",
        label="Leda (UK · Chirp 3 HD)",
        tier="Chirp3-HD",
        notes="Calm, composed, natural British female",
    ),
    VoicePreset(
        name="en-GB-Chirp3-HD-Kore",
        language_code="en-GB",
        label="Kore (UK · Chirp 3 HD)",
        tier="Chirp3-HD",
        notes="Friendly, conversational British female",
    ),
    VoicePreset(
        name="en-GB-Chirp3-HD-Zephyr",
        language_code="en-GB",
        label="Zephyr (UK · Chirp 3 HD)",
        tier="Chirp3-HD",
        notes="Light, crisp, approachable British female",
    ),
    VoicePreset(
        name="en-US-Chirp3-HD-Aoede",
        language_code="en-US",
        label="Aoede (US · Chirp 3 HD)",
        tier="Chirp3-HD",
        notes="Warm, natural neutral-American female",
    ),
    VoicePreset(
        name="en-US-Chirp3-HD-Leda",
        language_code="en-US",
        label="Leda (US · Chirp 3 HD)",
        tier="Chirp3-HD",
        notes="Calm, clear neutral-American female",
    ),
    VoicePreset(
        name="en-GB-Neural2-A",
        language_code="en-GB",
        label="Neural2-A (UK · Fallback)",
        tier="Neural2",
        notes="Standard Neural2 British female fallback",
    ),
    VoicePreset(
        name="en-GB-Neural2-C",
        language_code="en-GB",
        label="Neural2-C (UK · Fallback)",
        tier="Neural2",
        notes="Alternative Neural2 British female fallback",
    ),
)

VOICE_PRESET_MAP: dict[str, VoicePreset] = {v.name: v for v in LUA_VOICE_PRESETS}


class ProviderError(RuntimeError):
    """Raised when an external provider fails or is unconfigured."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class STTResult:
    text: str
    duration_seconds: float | None
    latency_ms: int
    cost_usd: float | None
    usage: dict[str, Any] = field(default_factory=dict)


@dataclass
class ReasoningResult:
    next_question_id: str | None
    reaction: str
    use_gentle_probe: bool
    extracted_facts: dict[str, str]
    latency_ms: int
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    status: str  # "ok" | "fallback_*"
    raw_text: str | None = None


@dataclass
class TTSResult:
    audio_bytes: bytes
    mime_type: str
    voice_name: str
    latency_ms: int
    cache_hit: bool
    characters: int
    cost_usd: float | None


def _audio_extension_for_mime(mime_type: str | None, filename: str | None) -> str:
    if filename and "." in filename:
        ext = filename.rsplit(".", 1)[-1].lower()
        if ext in {"webm", "mp4", "m4a", "ogg", "wav", "mp3", "mpeg", "flac"}:
            return ext
    mime = (mime_type or "").lower()
    if "mp4" in mime or "m4a" in mime or "aac" in mime:
        return "m4a"
    if "ogg" in mime:
        return "ogg"
    if "wav" in mime:
        return "wav"
    if "mpeg" in mime or "mp3" in mime:
        return "mp3"
    return "webm"


def _voice_language_code(voice_name: str) -> str:
    preset = VOICE_PRESET_MAP.get(voice_name)
    if preset:
        return preset.language_code
    parts = voice_name.split("-")
    if len(parts) >= 2:
        return f"{parts[0]}-{parts[1]}"
    return "en-GB"


def _tts_char_rate(voice_name: str) -> float:
    if "Chirp3-HD" in voice_name or "Chirp-HD" in voice_name:
        return GOOGLE_TTS_CHIRP3_HD_USD_PER_CHAR
    return GOOGLE_TTS_NEURAL2_USD_PER_CHAR


def _get_adc_access_token() -> tuple[str | None, str | None]:
    if google is None:
        return None, None
    try:
        creds, proj = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        if not creds.valid:
            creds.refresh(google.auth.transport.requests.Request())
        quota_proj = getattr(creds, "quota_project_id", None) or proj
        return creds.token, quota_proj
    except Exception:
        return None, None


class SpeakingProviders:
    """Thin async wrapper around Groq STT, Gemini Flash-Lite, and Google Cloud TTS."""

    def __init__(
        self,
        *,
        groq_api_key: str | None,
        groq_stt_model: str,
        gemini_api_key: str | None,
        gemini_model: str,
        google_tts_api_key: str | None,
        google_tts_use_adc: bool,
        tts_cache_dir: str,
    ) -> None:
        self.groq_api_key = (groq_api_key or "").strip() or None
        self.groq_stt_model = groq_stt_model
        self.gemini_api_key = (gemini_api_key or "").strip() or None
        self.gemini_model = gemini_model
        self.google_tts_api_key = (google_tts_api_key or "").strip() or None
        self.google_tts_use_adc = google_tts_use_adc
        self.tts_cache_dir = Path(tts_cache_dir)

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        mime_type: str | None = None,
        filename: str | None = None,
        timeout_seconds: float = 20.0,
    ) -> STTResult:
        if not self.groq_api_key:
            raise ProviderError("missing_groq_api_key", "GROQ_API_KEY is not configured.")
        ext = _audio_extension_for_mime(mime_type, filename)
        upload_name = f"utterance.{ext}"
        content_type = mime_type or f"audio/{ext}"

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.post(
                    GROQ_TRANSCRIPTION_URL,
                    headers={"Authorization": f"Bearer {self.groq_api_key}"},
                    data={
                        "model": self.groq_stt_model,
                        "language": "en",
                        "response_format": "verbose_json",
                        "temperature": "0",
                    },
                    files={"file": (upload_name, audio_bytes, content_type)},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("stt_timeout", "Groq STT request timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "stt_network_error", f"Groq STT HTTP error: {type(exc).__name__}"
            ) from exc

        latency_ms = round((time.perf_counter() - started) * 1000)
        if resp.status_code >= 400:
            raise ProviderError("stt_api_error", f"Groq STT returned HTTP {resp.status_code}.")

        payload = resp.json()
        text = str(payload.get("text") or "").strip()
        raw_duration = payload.get("duration")
        duration_sec = float(raw_duration) if isinstance(raw_duration, (int, float)) else None
        cost_usd: float | None = None
        if duration_sec is not None:
            billed_sec = max(duration_sec, GROQ_WHISPER_MIN_BILLED_SECONDS)
            cost_usd = (billed_sec / 3600.0) * GROQ_WHISPER_TURBO_USD_PER_HOUR

        return STTResult(
            text=text,
            duration_seconds=duration_sec,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            usage={"audio_seconds": duration_sec, "model": self.groq_stt_model},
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
        if not self.gemini_api_key:
            return ReasoningResult(
                next_question_id=None,
                reaction="",
                use_gentle_probe=False,
                extracted_facts={},
                latency_ms=0,
                input_tokens=None,
                output_tokens=None,
                cost_usd=None,
                status="fallback_missing_key",
            )

        system_prompt = (
            "You are Lua, a warm, calm, friendly English speaking partner for IELTS-style "
            "practice. Your job is ONLY to select the best next question from the provided "
            "candidates, optionally provide a brief natural 1-sentence acknowledgement "
            "('reaction') of what the learner just said, and extract newly stated facts.\n"
            "Rules:\n"
            "- NEVER give band scores or ratings.\n"
            "- NEVER correct grammar or vocabulary.\n"
            "- NEVER use exaggerated praise like 'Amazing!' or 'Perfect English!'.\n"
            "- Choose 'next_question_id' STRICTLY from the provided candidate IDs.\n"
            "- Keep 'reaction' concise (max 15 words), warm, and natural, or empty string.\n"
            "- Set 'use_gentle_probe' to true ONLY if the learner's last answer was very "
            "brief/unclear and needs the current question's gentle_probe.\n"
            "- Return valid JSON with keys: next_question_id (string), reaction (string), "
            "use_gentle_probe (boolean), extracted_facts (object with optional keys: "
            "occupation_status in ['work','study','both','neither','ambiguous'], "
            "job_or_major_title, location_city, free_time_activity)."
        )
        user_payload = {
            "current_branch": current_branch,
            "known_facts": known_facts,
            "last_3_turns": recent_turns[-3:],
            "candidates": candidates,
        }
        url = GEMINI_GENERATE_URL_TMPL.format(model=self.gemini_model)

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.post(
                    url,
                    headers={
                        "x-goog-api-key": self.gemini_api_key,
                        "Content-Type": "application/json",
                    },
                    json={
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"parts": [{"text": json.dumps(user_payload)}]}],
                        "generationConfig": {
                            "responseMimeType": "application/json",
                            "temperature": 0.3,
                            "maxOutputTokens": 256,
                        },
                    },
                )
        except httpx.TimeoutException:
            return ReasoningResult(
                next_question_id=None,
                reaction="",
                use_gentle_probe=False,
                extracted_facts={},
                latency_ms=round((time.perf_counter() - started) * 1000),
                input_tokens=None,
                output_tokens=None,
                cost_usd=None,
                status="fallback_timeout",
            )
        except httpx.HTTPError:
            return ReasoningResult(
                next_question_id=None,
                reaction="",
                use_gentle_probe=False,
                extracted_facts={},
                latency_ms=round((time.perf_counter() - started) * 1000),
                input_tokens=None,
                output_tokens=None,
                cost_usd=None,
                status="fallback_network_error",
            )

        latency_ms = round((time.perf_counter() - started) * 1000)
        if resp.status_code >= 400:
            return ReasoningResult(
                next_question_id=None,
                reaction="",
                use_gentle_probe=False,
                extracted_facts={},
                latency_ms=latency_ms,
                input_tokens=None,
                output_tokens=None,
                cost_usd=None,
                status=f"fallback_http_{resp.status_code}",
            )

        data = resp.json()
        usage_meta = data.get("usageMetadata") or {}
        in_tok = usage_meta.get("promptTokenCount")
        out_tok = usage_meta.get("candidatesTokenCount")
        cost_usd: float | None = None
        if isinstance(in_tok, int) and isinstance(out_tok, int):
            cost_usd = (in_tok / 1_000_000.0) * GEMINI_FLASH_LITE_INPUT_USD_PER_M + (
                out_tok / 1_000_000.0
            ) * GEMINI_FLASH_LITE_OUTPUT_USD_PER_M

        try:
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError("Expected JSON object")
        except (KeyError, IndexError, TypeError, ValueError):
            return ReasoningResult(
                next_question_id=None,
                reaction="",
                use_gentle_probe=False,
                extracted_facts={},
                latency_ms=latency_ms,
                input_tokens=in_tok if isinstance(in_tok, int) else None,
                output_tokens=out_tok if isinstance(out_tok, int) else None,
                cost_usd=cost_usd,
                status="fallback_invalid_json",
            )

        raw_facts = parsed.get("extracted_facts")
        facts: dict[str, str] = {}
        if isinstance(raw_facts, dict):
            for k, v in raw_facts.items():
                if isinstance(k, str) and isinstance(v, str) and v.strip():
                    facts[k] = v.strip()

        return ReasoningResult(
            next_question_id=(
                str(parsed["next_question_id"]).strip() if parsed.get("next_question_id") else None
            ),
            reaction=str(parsed.get("reaction") or "").strip(),
            use_gentle_probe=bool(parsed.get("use_gentle_probe", False)),
            extracted_facts=facts,
            latency_ms=latency_ms,
            input_tokens=in_tok if isinstance(in_tok, int) else None,
            output_tokens=out_tok if isinstance(out_tok, int) else None,
            cost_usd=cost_usd,
            status="ok",
            raw_text=raw_text,
        )

    def _cache_path(
        self, text: str, voice_name: str, audio_encoding: str, speaking_rate: float
    ) -> Path:
        key_raw = f"{text}|{voice_name}|{audio_encoding}|{speaking_rate:.2f}"
        digest = hashlib.sha256(key_raw.encode("utf-8")).hexdigest()
        return self.tts_cache_dir / f"{digest}.mp3"

    async def synthesize_speech(
        self,
        text: str,
        *,
        voice_name: str,
        allow_cache: bool,
        speaking_rate: float = 1.0,
        timeout_seconds: float = 15.0,
    ) -> TTSResult:
        audio_encoding = "MP3"
        cache_path = self._cache_path(text, voice_name, audio_encoding, speaking_rate)
        if allow_cache and cache_path.exists():
            started = time.perf_counter()
            audio_bytes = cache_path.read_bytes()
            return TTSResult(
                audio_bytes=audio_bytes,
                mime_type="audio/mpeg",
                voice_name=voice_name,
                latency_ms=round((time.perf_counter() - started) * 1000),
                cache_hit=True,
                characters=0,
                cost_usd=0.0,
            )

        headers: dict[str, str] = {"Content-Type": "application/json; charset=utf-8"}
        if self.google_tts_api_key:
            headers["X-Goog-Api-Key"] = self.google_tts_api_key
        elif self.google_tts_use_adc:
            token, quota_proj = _get_adc_access_token()
            if token:
                headers["Authorization"] = f"Bearer {token}"
                if quota_proj:
                    headers["x-goog-user-project"] = quota_proj
            else:
                raise ProviderError(
                    "missing_google_tts_credentials",
                    "Neither GOOGLE_TTS_API_KEY nor Google ADC is available.",
                )
        else:
            raise ProviderError(
                "missing_google_tts_credentials",
                "GOOGLE_TTS_API_KEY is not configured.",
            )

        body = {
            "input": {"text": text},
            "voice": {
                "languageCode": _voice_language_code(voice_name),
                "name": voice_name,
            },
            "audioConfig": {
                "audioEncoding": audio_encoding,
                "speakingRate": speaking_rate,
            },
        }

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.post(
                    GOOGLE_TTS_SYNTHESIZE_URL,
                    headers=headers,
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("tts_timeout", "Google Cloud TTS request timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "tts_network_error", f"Google Cloud TTS HTTP error: {type(exc).__name__}"
            ) from exc

        latency_ms = round((time.perf_counter() - started) * 1000)
        if resp.status_code >= 400:
            reason = ""
            try:
                err_obj = resp.json().get("error", {})
                status_str = err_obj.get("status", "")
                msg_str = str(err_obj.get("message", ""))[:200]
                reason = f" ({status_str}: {msg_str})" if status_str or msg_str else ""
            except Exception:
                pass
            raise ProviderError(
                "tts_api_error",
                f"Google Cloud TTS returned HTTP {resp.status_code}{reason}.",
            )

        data = resp.json()
        audio_b64 = data.get("audioContent")
        if not isinstance(audio_b64, str) or not audio_b64:
            raise ProviderError(
                "tts_invalid_response", "Google Cloud TTS returned empty audioContent."
            )

        audio_bytes = base64.b64decode(audio_b64)
        if allow_cache:
            self.tts_cache_dir.mkdir(parents=True, exist_ok=True)
            cache_path.write_bytes(audio_bytes)

        char_count = len(text)
        cost_usd = char_count * _tts_char_rate(voice_name)
        return TTSResult(
            audio_bytes=audio_bytes,
            mime_type="audio/mpeg",
            voice_name=voice_name,
            latency_ms=latency_ms,
            cache_hit=False,
            characters=char_count,
            cost_usd=cost_usd,
        )
