from functools import lru_cache
from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_origins(value: Any) -> Any:
    if isinstance(value, str):
        return [origin.strip() for origin in value.split(",") if origin.strip()]
    return value


def _parse_debug(value: Any) -> Any:
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"debug", "development"}:
            return True
        if normalized in {"release", "production"}:
            return False
    return value


Origins = Annotated[list[str], BeforeValidator(_parse_origins)]
DebugFlag = Annotated[bool, BeforeValidator(_parse_debug)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = Field(default="Alua API", validation_alias="APP_NAME")
    app_version: str = Field(default="0.1.0", validation_alias="APP_VERSION")
    environment: Literal["local", "development", "staging", "production"] = Field(
        default="local", validation_alias="APP_ENV"
    )
    debug: DebugFlag = Field(default=False, validation_alias="DEBUG")
    api_prefix: str = Field(default="/api/v1", validation_alias="API_PREFIX")
    openai_api_key: str | None = Field(default=None, validation_alias="OPENAI_API_KEY")
    openai_exercise_model: str = Field(
        default="gpt-5.6-luna", validation_alias="OPENAI_EXERCISE_MODEL"
    )
    openai_exercise_generation_enabled: bool = Field(
        default=True, validation_alias="OPENAI_EXERCISE_GENERATION_ENABLED"
    )
    openai_exercise_timeout_seconds: float = Field(
        default=20, ge=1, le=120, validation_alias="OPENAI_EXERCISE_TIMEOUT_SECONDS"
    )
    openai_exercise_max_retries: int = Field(
        default=1, ge=0, le=3, validation_alias="OPENAI_EXERCISE_MAX_RETRIES"
    )
    openai_exercise_max_output_tokens: int = Field(
        default=2500, ge=256, le=10000, validation_alias="OPENAI_EXERCISE_MAX_OUTPUT_TOKENS"
    )
    openai_analysis_model: str = Field(
        default="gpt-5.6-terra", validation_alias="OPENAI_ANALYSIS_MODEL"
    )
    openai_progress_analysis_enabled: bool = Field(
        default=True, validation_alias="OPENAI_PROGRESS_ANALYSIS_ENABLED"
    )
    openai_progress_timeout_seconds: float = Field(
        default=30, ge=1, le=120, validation_alias="OPENAI_PROGRESS_TIMEOUT_SECONDS"
    )
    openai_progress_max_retries: int = Field(
        default=1, ge=0, le=3, validation_alias="OPENAI_PROGRESS_MAX_RETRIES"
    )
    openai_progress_max_output_tokens: int = Field(
        default=3000, ge=256, le=10000, validation_alias="OPENAI_PROGRESS_MAX_OUTPUT_TOKENS"
    )
    openai_progress_chat_history_limit: int = Field(
        default=8, ge=1, le=20, validation_alias="OPENAI_PROGRESS_CHAT_HISTORY_LIMIT"
    )
    database_url: str = Field(
        default="postgresql+psycopg://alua@localhost/alua",
        validation_alias="DATABASE_URL",
    )
    database_pool_size: int = Field(default=5, ge=1, le=50, validation_alias="DB_POOL_SIZE")
    database_max_overflow: int = Field(default=10, ge=0, le=100, validation_alias="DB_MAX_OVERFLOW")
    self_registration_enabled: bool = Field(
        default=True, validation_alias="SELF_REGISTRATION_ENABLED"
    )
    # Per bearer token before verification AND per verified Firebase UID afterwards.
    registration_requests_per_minute: int = Field(
        default=120, ge=1, le=10000, validation_alias="REGISTRATION_REQUESTS_PER_MINUTE"
    )
    # Global creation circuit breaker for identities without verified Google sign-in.
    registration_creations_per_hour: int = Field(
        default=20, ge=1, le=10000, validation_alias="REGISTRATION_CREATIONS_PER_HOUR"
    )
    # High site-wide emergency ceiling also stops creation floods across Google UIDs.
    registration_google_creations_per_hour: int = Field(
        default=1000,
        ge=100,
        le=100000,
        validation_alias="REGISTRATION_GOOGLE_CREATIONS_PER_HOUR",
    )
    firebase_auth_enabled: bool = Field(default=False, validation_alias="FIREBASE_AUTH_ENABLED")
    legacy_auth_enabled: bool = Field(default=True, validation_alias="LEGACY_AUTH_ENABLED")
    firebase_project_id: str = Field(default="", validation_alias="FIREBASE_PROJECT_ID")
    # Emulator trust is deliberately unsupported by the server, including local mode.
    enrollment_code_ttl_minutes: int = Field(
        default=30, ge=5, le=1440, validation_alias="ENROLLMENT_CODE_TTL_MINUTES"
    )
    ai_review_profile: Literal["LEGACY_COMPAT", "SECURE_ENFORCED", "SECURE_DEGRADED"] = Field(
        default="LEGACY_COMPAT", validation_alias="AI_REVIEW_PROFILE"
    )
    ai_review_quota_mode: Literal["off", "observe", "enforce"] = Field(
        default="off", validation_alias="AI_REVIEW_QUOTA_MODE"
    )
    ai_review_quota_window_seconds: int = Field(default=3600, ge=1, le=86400)
    ai_review_quota_learner_limit: int | None = Field(default=None, ge=1)
    ai_review_quota_global_limit: int | None = Field(default=None, ge=1)
    ai_review_quota_global_concurrency: int | None = Field(default=None, ge=1)
    ai_review_quota_learner_concurrency: int | None = Field(default=None, ge=1)

    # Secure integration is opt-in; a selected secure path never falls back to legacy.
    internal_ai_gateway_enabled: bool = Field(
        default=False, validation_alias="INTERNAL_AI_GATEWAY_ENABLED"
    )
    ai_inference_ticket_issuance_enabled: bool = Field(
        default=False, validation_alias="AI_INFERENCE_TICKET_ISSUANCE_ENABLED"
    )
    ai_gateway_environment: Literal["local", "staging", "production"] = Field(
        default="production", validation_alias="AI_GATEWAY_ENVIRONMENT"
    )
    ai_gateway_inference_keys: str = Field(
        default="", repr=False, validation_alias="AI_GATEWAY_INFERENCE_KEYS"
    )
    ai_gateway_callback_keys: str = Field(
        default="", repr=False, validation_alias="AI_GATEWAY_CALLBACK_KEYS"
    )
    ai_gateway_worker_origin: str = Field(
        default="https://alua.study", validation_alias="AI_GATEWAY_WORKER_ORIGIN"
    )
    ai_gateway_inference_kid: str = Field(default="", validation_alias="AI_GATEWAY_INFERENCE_KID")

    # Shared orchestration remains opt-in; rollout also requires the canary gate.
    shared_ai_review_enabled: bool = Field(
        default=False, validation_alias="SHARED_AI_REVIEW_ENABLED"
    )
    shared_ai_review_write_enabled: bool = Field(
        default=False, validation_alias="SHARED_AI_REVIEW_WRITE_ENABLED"
    )
    shared_ai_review_canary_percent: int = Field(
        default=0, ge=0, le=100, validation_alias="SHARED_AI_REVIEW_CANARY_PERCENT"
    )
    reading_ai_enabled: bool = Field(default=True, validation_alias="READING_AI_ENABLED")
    reading_ai_worker_url: str = Field(
        default="https://alua.study/api/reading/explain", validation_alias="READING_AI_WORKER_URL"
    )
    reading_ai_cache_root: str = Field(default="", validation_alias="READING_AI_CACHE_ROOT")
    listening_ai_worker_url: str = Field(
        default="https://alua.study/api/listening/explain",
        validation_alias="LISTENING_AI_WORKER_URL",
    )
    listening_ai_cache_root: str = Field(default="", validation_alias="LISTENING_AI_CACHE_ROOT")
    listening_audio_root: str = Field(
        default="/opt/alua/shared/listening/audio", validation_alias="LISTENING_AUDIO_ROOT"
    )

    # Speaking V1 local prototype settings (development-only).
    groq_api_key: str | None = Field(default=None, repr=False, validation_alias="GROQ_API_KEY")
    groq_stt_model: str = Field(
        default="whisper-large-v3-turbo", validation_alias="GROQ_STT_MODEL"
    )
    gemini_api_key: str | None = Field(default=None, repr=False, validation_alias="GEMINI_API_KEY")
    gemini_speaking_model: str = Field(
        default="gemini-2.5-flash-lite", validation_alias="GEMINI_SPEAKING_MODEL"
    )
    google_tts_api_key: str | None = Field(
        default=None, repr=False, validation_alias="GOOGLE_TTS_API_KEY"
    )
    google_tts_use_adc: bool = Field(default=True, validation_alias="GOOGLE_TTS_USE_ADC")
    speaking_tts_voice: str = Field(
        default="en-GB-Chirp3-HD-Aoede", validation_alias="SPEAKING_TTS_VOICE"
    )
    speaking_tts_cache_dir: str = Field(
        default="/tmp/alua-speaking-tts-cache", validation_alias="SPEAKING_TTS_CACHE_DIR"
    )
    speaking_session_ttl_seconds: int = Field(
        default=1800, ge=60, le=7200, validation_alias="SPEAKING_SESSION_TTL_SECONDS"
    )
    speaking_max_turns: int = Field(
        default=25, ge=5, le=50, validation_alias="SPEAKING_MAX_TURNS"
    )
    speaking_max_audio_bytes: int = Field(
        default=10 * 1024 * 1024,
        ge=1024,
        le=25 * 1024 * 1024,
        validation_alias="SPEAKING_MAX_AUDIO_BYTES",
    )

    @model_validator(mode="after")
    def ai_cache_defaults(self):
        base = (
            "/opt/alua/shared/ai-cache"
            if self.environment == "production"
            else "/tmp/alua-ai-cache"
        )
        self.reading_ai_cache_root = self.reading_ai_cache_root or base + "/reading"
        self.listening_ai_cache_root = self.listening_ai_cache_root or base + "/listening"
        return self

    # Product analytics foundation (default off; zero overhead when disabled).
    analytics_enabled: bool = Field(default=False, validation_alias="ANALYTICS_ENABLED")
    analytics_attribution_enabled: bool = Field(
        default=False, validation_alias="ANALYTICS_ATTRIBUTION_ENABLED"
    )
    analytics_client_events_enabled: bool = Field(
        default=False, validation_alias="ANALYTICS_CLIENT_EVENTS_ENABLED"
    )
    analytics_timezone: str = Field(
        default="Asia/Almaty", validation_alias="ANALYTICS_TIMEZONE"
    )

    # AI FinOps foundation (Stage R2; default off; zero overhead when disabled).
    ai_finops_enabled: bool = Field(default=False, validation_alias="AI_FINOPS_ENABLED")
    ai_usage_tracking_enabled: bool = Field(
        default=False, validation_alias="AI_USAGE_TRACKING_ENABLED"
    )
    ai_cost_tracking_enabled: bool = Field(
        default=False, validation_alias="AI_COST_TRACKING_ENABLED"
    )
    ai_budget_enforcement_enabled: bool = Field(
        default=False, validation_alias="AI_BUDGET_ENFORCEMENT_ENABLED"
    )
    ai_usd_to_kzt_rate: float = Field(
        default=0.0, ge=0.0, validation_alias="AI_USD_TO_KZT_RATE"
    )

    # Admin Backend Foundation (Stage R3.1; default off; empty allowlist denies all).
    admin_enabled: bool = Field(default=False, validation_alias="ADMIN_ENABLED")
    admin_firebase_uids: str = Field(
        default="", repr=False, validation_alias="ADMIN_FIREBASE_UIDS"
    )

    allowed_origins: Origins = Field(default_factory=list, validation_alias="ALLOWED_ORIGINS")


@lru_cache
def get_settings() -> Settings:
    return Settings()
