"use client";

import styles from "@/features/speaking-lab/speaking-lab.module.css";
import {
  type SpeakingState,
  type TTSMode,
  useSpeakingLab,
} from "@/features/speaking-lab/use-speaking";

function LuaHead({ state }: { state: SpeakingState }) {
  const isSpeaking = state === "Speaking";
  const isListening = state === "Listening";
  const isThinking = state === "Thinking";
  const isSleeping = state === "Sleeping";

  return (
    <svg
      width="76"
      height="76"
      viewBox="0 0 80 80"
      aria-label={`Lua avatar (${state})`}
      role="img"
    >
      <circle cx="40" cy="40" r="34" fill="#fde68a" stroke="#1e293b" strokeWidth="2.5" />
      <path
        d="M12 34 C14 14, 66 14, 68 34 C60 22, 20 22, 12 34 Z"
        fill="#334155"
      />
      {isSleeping ? (
        <>
          <path d="M24 38 Q28 41 32 38" stroke="#1e293b" strokeWidth="2.5" fill="none" strokeLinecap="round" />
          <path d="M48 38 Q52 41 56 38" stroke="#1e293b" strokeWidth="2.5" fill="none" strokeLinecap="round" />
        </>
      ) : (
        <>
          <circle cx="28" cy="37" r="3.2" fill="#1e293b" />
          <circle cx="52" cy="37" r="3.2" fill="#1e293b" />
        </>
      )}
      {isSpeaking ? (
        <ellipse cx="40" cy="53" rx="6.5" ry="4.5" fill="#dc2626" stroke="#1e293b" strokeWidth="2" />
      ) : isThinking ? (
        <circle cx="40" cy="53" r="3" fill="#1e293b" />
      ) : isListening ? (
        <path d="M32 52 Q40 57 48 52" stroke="#059669" strokeWidth="2.5" fill="none" strokeLinecap="round" />
      ) : (
        <path d="M32 51 Q40 56 48 51" stroke="#1e293b" strokeWidth="2.5" fill="none" strokeLinecap="round" />
      )}
    </svg>
  );
}

function fmtMs(v: number | null): string {
  return v === null ? "unknown" : `${v} ms`;
}

function fmtUsd(v: number | null): string {
  return v === null ? "unknown" : `$${v.toFixed(6)}`;
}

export default function SpeakingLabPage() {
  const {
    state,
    luaText,
    reactionText,
    error,
    micLevel,
    voices,
    selectedVoice,
    setSelectedVoice,
    ttsMode,
    setTtsMode,
    credentials,
    debug,
    play,
    done,
    repeat,
    stop,
    previewVoice,
  } = useSpeakingLab();

  const avatarClass = [
    styles.avatarWrap,
    state === "Speaking" ? styles.avatarSpeaking : "",
    state === "Listening" ? styles.avatarListening : "",
    state === "Thinking" ? styles.avatarThinking : "",
  ]
    .filter(Boolean)
    .join(" ");

  const canPlay = state === "Sleeping" || state === "Finished";
  const canDone = state === "Listening";
  const canRepeat = state === "Listening" || state === "Speaking" || state === "Finished";
  const canStop = state !== "Sleeping";

  return (
    <main id="main" className={styles.page}>
      <div className={styles.container}>
        <header className={styles.header}>
          <h1 className={styles.title}>Alua Speaking Lab (Stage 1 Prototype)</h1>
          <span className={styles.badge}>Dev-Only · State: {state}</span>
        </header>

        {error && <div className={styles.error}>{error}</div>}

        <section className={`${styles.card} ${styles.stage}`}>
          <div className={avatarClass}>
            <LuaHead state={state} />
          </div>
          <div className={styles.stateLabel}>{state}</div>

          <div className={styles.bubble}>
            {reactionText && <div className={styles.reaction}>{reactionText}</div>}
            <div>{luaText}</div>
          </div>

          <div className={styles.micBarWrap} aria-label="Microphone activity level">
            <div
              className={styles.micBarFill}
              style={{ width: `${Math.round(micLevel * 100)}%` }}
            />
          </div>

          <div className={styles.controls}>
            <button
              type="button"
              className={`${styles.btn} ${styles.btnPrimary}`}
              onClick={() => void play()}
              disabled={!canPlay}
            >
              Play
            </button>
            <button
              type="button"
              className={`${styles.btn} ${styles.btnSuccess}`}
              onClick={done}
              disabled={!canDone}
            >
              Done
            </button>
            <button
              type="button"
              className={styles.btn}
              onClick={() => void repeat()}
              disabled={!canRepeat}
            >
              Repeat
            </button>
            <button
              type="button"
              className={`${styles.btn} ${styles.btnDanger}`}
              onClick={stop}
              disabled={!canStop}
            >
              Stop
            </button>
          </div>
        </section>

        <section className={styles.card}>
          <div className={styles.settingsRow}>
            <label className={styles.field}>
              <span>Lua Voice (Google TTS)</span>
              <select
                className={styles.select}
                value={selectedVoice}
                onChange={(e) => setSelectedVoice(e.target.value)}
              >
                {voices.length ? (
                  voices.map((v) => (
                    <option key={v.name} value={v.name}>
                      {v.label}
                    </option>
                  ))
                ) : (
                  <option value={selectedVoice}>{selectedVoice}</option>
                )}
              </select>
            </label>

            <div>
              <button
                type="button"
                className={styles.btn}
                onClick={() => void previewVoice(selectedVoice)}
              >
                Preview Selected Voice
              </button>
            </div>

            <label className={styles.field}>
              <span>TTS Mode (Latency / Cost Comparison)</span>
              <select
                className={styles.select}
                value={ttsMode}
                onChange={(e) => setTtsMode(e.target.value as TTSMode)}
              >
                <option value="cached_question">A. Cached Question (static)</option>
                <option value="reaction_plus_question">B. Reaction + Question (dynamic)</option>
              </select>
            </label>
          </div>
        </section>

        <section className={styles.card}>
          <h2 className={styles.debugTitle}>Local Debug Panel</h2>
          <div className={styles.debugGrid}>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>Current Question ID</div>
              <div className={styles.debugVal}>{debug.questionId}</div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>Topic / Branch</div>
              <div className={styles.debugVal}>
                {debug.topic} / {debug.branch}
              </div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>Turn Number</div>
              <div className={styles.debugVal}>{debug.turnNumber}</div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>User Speech Duration</div>
              <div className={styles.debugVal}>{fmtMs(debug.userSpeechDurationMs)}</div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>Sent Audio Duration</div>
              <div className={styles.debugVal}>{fmtMs(debug.sentAudioDurationMs)}</div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>VAD Waiting Time</div>
              <div className={styles.debugVal}>{fmtMs(debug.vadWaitMs)}</div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>STT Latency (Groq)</div>
              <div className={styles.debugVal}>{fmtMs(debug.sttLatencyMs)}</div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>Gemini Latency / Status</div>
              <div className={styles.debugVal}>
                {fmtMs(debug.geminiLatencyMs)} ({debug.geminiStatus ?? "unknown"})
              </div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>TTS Latency</div>
              <div className={styles.debugVal}>{fmtMs(debug.ttsLatencyMs)}</div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>TTS Cache Hit/Miss</div>
              <div className={styles.debugVal}>
                {debug.ttsCacheHit === null ? "unknown" : debug.ttsCacheHit ? "HIT" : "MISS"}
              </div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>Total Processing Time</div>
              <div className={styles.debugVal}>{fmtMs(debug.totalProcessingMs)}</div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>End-of-Speech → Lua Audio</div>
              <div className={styles.debugVal}>{fmtMs(debug.endOfSpeechToAudioMs)}</div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>Provider Usage</div>
              <div className={styles.debugVal}>
                STT: {debug.sttAudioSeconds !== null ? `${debug.sttAudioSeconds.toFixed(1)}s` : "unknown"} ·{" "}
                LLM: {debug.geminiInputTokens ?? "?"}/{debug.geminiOutputTokens ?? "?"} tok ·{" "}
                TTS: {debug.ttsCharacters ?? "unknown"} ch
              </div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>Estimated Session Cost</div>
              <div className={styles.debugVal}>
                {fmtUsd(debug.sessionTotalCostUsd)} (turn: {fmtUsd(debug.turnCostUsd)})
              </div>
            </div>
            <div className={styles.debugItem}>
              <div className={styles.debugKey}>Audio MIME / Creds</div>
              <div className={styles.debugVal}>
                {debug.mimeType ?? "unknown"} ·{" "}
                {credentials
                  ? `Groq:${credentials.groq_stt ? "Y" : "N"} Gem:${credentials.gemini_reasoning ? "Y" : "N"} TTS:${credentials.google_tts_api_key || credentials.google_tts_adc_enabled ? "Y" : "N"}`
                  : "unknown"}
              </div>
            </div>
          </div>

          <div className={styles.transcriptBox}>
            <strong>Last Transcript:</strong>{" "}
            {debug.transcript === null ? "unknown" : debug.transcript || "(empty)"}
          </div>
        </section>
      </div>
    </main>
  );
}
