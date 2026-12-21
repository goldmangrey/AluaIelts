"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export type SpeakingState = "Sleeping" | "Speaking" | "Listening" | "Thinking" | "Finished";
export type TTSMode = "cached_question" | "reaction_plus_question";

export interface VoicePreset {
  name: string;
  language_code: string;
  label: string;
  tier: string;
  notes: string;
}

export interface CredentialsStatus {
  groq_stt: boolean;
  gemini_reasoning: boolean;
  google_tts_api_key: boolean;
  google_tts_adc_enabled: boolean;
}

export interface DebugMetrics {
  questionId: string;
  topic: string;
  branch: string;
  turnNumber: number;
  transcript: string | null;
  userSpeechDurationMs: number | null;
  sentAudioDurationMs: number | null;
  vadWaitMs: number | null;
  sttLatencyMs: number | null;
  geminiLatencyMs: number | null;
  geminiStatus: string | null;
  ttsLatencyMs: number | null;
  ttsCacheHit: boolean | null;
  totalProcessingMs: number | null;
  endOfSpeechToAudioMs: number | null;
  sttAudioSeconds: number | null;
  geminiInputTokens: number | null;
  geminiOutputTokens: number | null;
  ttsCharacters: number | null;
  turnCostUsd: number | null;
  sessionTotalCostUsd: number | null;
  mimeType: string | null;
}

const NORMAL_SILENCE_TIMEOUT_MS = 2500;
const LONG_ANSWER_SILENCE_TIMEOUT_MS = 5000;
const LONG_ANSWER_PREP_ALLOWANCE_MS = 20000;
const MAX_RECORDING_MS = 150000;
const SPEECH_RMS_THRESHOLD = 0.018;
const LONG_SPEECH_THRESHOLD_MS = 12000;
const MONOLOGUE_QUESTION_IDS = new Set(["free_time_q09", "free_time_q10"]);

function pickSupportedAudioMimeType(): string {
  if (typeof MediaRecorder === "undefined") return "";
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/mp4;codecs=mp4a.40.2",
    "audio/mp4",
    "audio/aac",
    "audio/ogg;codecs=opus",
  ];
  for (const mime of candidates) {
    if (MediaRecorder.isTypeSupported(mime)) return mime;
  }
  return "";
}

function base64ToBlobUrl(b64: string, mimeType: string): string {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  const blob = new Blob([bytes], { type: mimeType });
  return URL.createObjectURL(blob);
}

async function blobToBase64(blob: Blob): Promise<string> {
  const buffer = await blob.arrayBuffer();
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

const INITIAL_DEBUG: DebugMetrics = {
  questionId: "unknown",
  topic: "unknown",
  branch: "unknown",
  turnNumber: 0,
  transcript: null,
  userSpeechDurationMs: null,
  sentAudioDurationMs: null,
  vadWaitMs: null,
  sttLatencyMs: null,
  geminiLatencyMs: null,
  geminiStatus: null,
  ttsLatencyMs: null,
  ttsCacheHit: null,
  totalProcessingMs: null,
  endOfSpeechToAudioMs: null,
  sttAudioSeconds: null,
  geminiInputTokens: null,
  geminiOutputTokens: null,
  ttsCharacters: null,
  turnCostUsd: null,
  sessionTotalCostUsd: null,
  mimeType: null,
};

export function useSpeakingLab() {
  const [state, setState] = useState<SpeakingState>("Sleeping");
  const [luaText, setLuaText] = useState<string>(
    "Press Play when you are ready to start speaking with Lua.",
  );
  const [reactionText, setReactionText] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [micLevel, setMicLevel] = useState<number>(0);
  const [voices, setVoices] = useState<VoicePreset[]>([]);
  const [selectedVoice, setSelectedVoice] = useState<string>("en-GB-Chirp3-HD-Aoede");
  const [ttsMode, setTtsMode] = useState<TTSMode>("cached_question");
  const [credentials, setCredentials] = useState<CredentialsStatus | null>(null);
  const [debug, setDebug] = useState<DebugMetrics>(INITIAL_DEBUG);

  const sessionIdRef = useRef<string | null>(null);
  const turnNumberRef = useRef<number>(0);
  const currentQuestionIdRef = useRef<string>("intro_greeting_01");
  const runGenRef = useRef<number>(0);
  const abortRef = useRef<AbortController | null>(null);

  const audioElRef = useRef<HTMLAudioElement | null>(null);
  const lastAudioRef = useRef<{ b64: string; mime: string } | null>(null);
  const activeAudioUrlRef = useRef<string | null>(null);

  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const rafRef = useRef<number | null>(null);
  const discardRecordingRef = useRef<boolean>(false);
  const endOfSpeechAtRef = useRef<number | null>(null);
  const playLuaAudioRef = useRef<
    (
      audioBase64: string | null,
      audioMimeType: string,
      isFinished: boolean,
      gen: number,
    ) => Promise<void>
  >(async () => {});

  const cleanupAudioPlayback = useCallback(() => {
    if (audioElRef.current) {
      audioElRef.current.onended = null;
      audioElRef.current.onerror = null;
      audioElRef.current.pause();
      audioElRef.current.src = "";
      audioElRef.current = null;
    }
    if (activeAudioUrlRef.current) {
      URL.revokeObjectURL(activeAudioUrlRef.current);
      activeAudioUrlRef.current = null;
    }
  }, []);

  const cleanupRecording = useCallback((discard: boolean) => {
    discardRecordingRef.current = discard;
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    setMicLevel(0);
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      try {
        recorderRef.current.stop();
      } catch {
        // ignore
      }
    }
    recorderRef.current = null;
  }, []);

  const releaseMicStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetch("/api/speaking-lab/voices")
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!active || !data) return;
        if (Array.isArray(data.voices)) setVoices(data.voices);
        if (typeof data.default_voice === "string") setSelectedVoice(data.default_voice);
        if (data.credentials_configured) setCredentials(data.credentials_configured);
      })
      .catch(() => {});
    return () => {
      active = false;
      runGenRef.current += 1;
      abortRef.current?.abort();
      cleanupAudioPlayback();
      cleanupRecording(true);
      releaseMicStream();
    };
  }, [cleanupAudioPlayback, cleanupRecording, releaseMicStream]);

  const submitAudioBlob = useCallback(
    async (
      blob: Blob,
      mimeType: string,
      userSpeechDurationMs: number,
      sentAudioDurationMs: number,
      vadWaitMs: number,
      gen: number,
    ) => {
      const sid = sessionIdRef.current;
      if (!sid || runGenRef.current !== gen) return;

      setState("Thinking");
      setError(null);
      endOfSpeechAtRef.current = performance.now();

      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      const ext = mimeType.includes("mp4") || mimeType.includes("m4a")
        ? "m4a"
        : mimeType.includes("ogg")
          ? "ogg"
          : mimeType.includes("wav")
            ? "wav"
            : "webm";

      try {
        const audioBase64 = await blobToBase64(blob);
        if (runGenRef.current !== gen) return;

        const resp = await fetch(`/api/speaking-lab/sessions/${sid}/turn`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            audio_base64: audioBase64,
            audio_mime_type: mimeType,
            filename: `utterance.${ext}`,
            turn_number: turnNumberRef.current,
            tts_mode: ttsMode,
            voice_name: selectedVoice,
          }),
          signal: controller.signal,
        });
        if (runGenRef.current !== gen) return;

        const data = await resp.json();
        if (!resp.ok) {
          const msg =
            data?.detail?.message || data?.detail || `Backend returned ${resp.status}`;
          setError(String(msg));
          setState("Sleeping");
          return;
        }

        turnNumberRef.current = data.turn_number;
        currentQuestionIdRef.current = data.question_id;
        setLuaText(data.lua_text);
        setReactionText(data.reaction || "");

        const m = data.metrics || {};
        setDebug((prev) => ({
          ...prev,
          questionId: data.question_id ?? "unknown",
          topic: data.topic ?? "unknown",
          branch: data.branch ?? "unknown",
          turnNumber: data.turn_number ?? prev.turnNumber,
          transcript: data.transcript ?? "",
          userSpeechDurationMs,
          sentAudioDurationMs,
          vadWaitMs,
          sttLatencyMs: m.stt_latency_ms ?? null,
          geminiLatencyMs: m.gemini_latency_ms ?? null,
          geminiStatus: m.gemini_status ?? null,
          ttsLatencyMs: m.tts_latency_ms ?? null,
          ttsCacheHit: m.tts_cache_hit ?? null,
          totalProcessingMs: m.total_processing_ms ?? null,
          endOfSpeechToAudioMs: prev.endOfSpeechToAudioMs,
          sttAudioSeconds: m.stt_audio_seconds ?? null,
          geminiInputTokens: m.gemini_input_tokens ?? null,
          geminiOutputTokens: m.gemini_output_tokens ?? null,
          ttsCharacters: m.tts_characters ?? null,
          turnCostUsd: m.turn_cost_usd ?? null,
          sessionTotalCostUsd: m.session_total_cost_usd ?? null,
          mimeType,
        }));

        await playLuaAudioRef.current(
          data.audio_base64,
          data.audio_mime_type || "audio/mpeg",
          Boolean(data.finished),
          gen,
        );
      } catch (err) {
        if (runGenRef.current !== gen) return;
        if (err instanceof Error && err.name === "AbortError") return;
        setError(err instanceof Error ? err.message : "Network error during turn");
        setState("Sleeping");
      }
    },
    [selectedVoice, ttsMode],
  );

  const startListening = useCallback(
    async (gen: number) => {
      if (runGenRef.current !== gen) return;
      if (!navigator.mediaDevices?.getUserMedia) {
        setError("Microphone API (getUserMedia) is unavailable in this browser context.");
        setState("Sleeping");
        return;
      }

      try {
        if (!streamRef.current || streamRef.current.getTracks().every((t) => t.readyState === "ended")) {
          streamRef.current = await navigator.mediaDevices.getUserMedia({
            audio: {
              echoCancellation: true,
              noiseSuppression: true,
              autoGainControl: true,
            },
          });
        }
        if (runGenRef.current !== gen) return;

        const AudioCtx =
          window.AudioContext ||
          (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        if (!audioCtxRef.current || audioCtxRef.current.state === "closed") {
          audioCtxRef.current = new AudioCtx();
        }
        if (audioCtxRef.current.state === "suspended") {
          await audioCtxRef.current.resume();
        }

        const stream = streamRef.current;
        const mimeType = pickSupportedAudioMimeType();
        const recorder = mimeType
          ? new MediaRecorder(stream, { mimeType })
          : new MediaRecorder(stream);
        const actualMime = recorder.mimeType || mimeType || "audio/webm";
        recorderRef.current = recorder;
        discardRecordingRef.current = false;

        const chunks: BlobPart[] = [];
        const recordStartAt = performance.now();
        let speechStartedAt: number | null = null;
        let lastSpeechAt: number | null = null;
        let stopReasonVadWaitMs = 0;
        let stopped = false;

        recorder.ondataavailable = (ev) => {
          if (ev.data && ev.data.size > 0) chunks.push(ev.data);
        };

        recorder.onstop = () => {
          if (rafRef.current !== null) {
            cancelAnimationFrame(rafRef.current);
            rafRef.current = null;
          }
          setMicLevel(0);
          if (discardRecordingRef.current || runGenRef.current !== gen) return;
          const now = performance.now();
          const sentDurationMs = Math.round(now - recordStartAt);
          const speechDurationMs = speechStartedAt
            ? Math.round((lastSpeechAt ?? now) - speechStartedAt)
            : 0;
          const blob = new Blob(chunks, { type: actualMime });
          void submitAudioBlob(
            blob,
            actualMime,
            speechDurationMs,
            sentDurationMs,
            stopReasonVadWaitMs,
            gen,
          );
        };

        const source = audioCtxRef.current.createMediaStreamSource(stream);
        const analyser = audioCtxRef.current.createAnalyser();
        analyser.fftSize = 1024;
        source.connect(analyser);
        const timeDomain = new Float32Array(analyser.fftSize);

        const triggerStop = (vadWait: number) => {
          if (stopped) return;
          stopped = true;
          stopReasonVadWaitMs = vadWait;
          if (recorder.state !== "inactive") recorder.stop();
        };

        const monitorVad = () => {
          if (stopped || runGenRef.current !== gen) return;
          analyser.getFloatTimeDomainData(timeDomain);
          let sumSq = 0;
          for (let i = 0; i < timeDomain.length; i += 1) {
            const v = timeDomain[i]!;
            sumSq += v * v;
          }
          const rms = Math.sqrt(sumSq / timeDomain.length);
          setMicLevel(Math.min(1, rms * 8));

          const now = performance.now();
          const elapsed = now - recordStartAt;

          if (rms >= SPEECH_RMS_THRESHOLD) {
            if (speechStartedAt === null) speechStartedAt = now;
            lastSpeechAt = now;
          }

          if (elapsed >= MAX_RECORDING_MS) {
            triggerStop(0);
            return;
          }

          if (speechStartedAt !== null && lastSpeechAt !== null) {
            const speechSoFar = lastSpeechAt - speechStartedAt;
            const silenceMs = now - lastSpeechAt;
            const isLongMode =
              MONOLOGUE_QUESTION_IDS.has(currentQuestionIdRef.current) ||
              speechSoFar >= LONG_SPEECH_THRESHOLD_MS;
            const silenceLimit = isLongMode
              ? LONG_ANSWER_SILENCE_TIMEOUT_MS
              : NORMAL_SILENCE_TIMEOUT_MS;
            if (silenceMs >= silenceLimit) {
              triggerStop(Math.round(silenceMs));
              return;
            }
          } else {
            // Preparation silence before user starts speaking: do NOT treat as finished answer
            // within LONG_ANSWER_PREP_ALLOWANCE_MS. Only after prep allowance + normal timeout
            // if they never spoke, or wait for manual Done.
            if (elapsed >= LONG_ANSWER_PREP_ALLOWANCE_MS + NORMAL_SILENCE_TIMEOUT_MS) {
              // Keep waiting quietly until they speak or click Done/Stop, unless max recording hits.
            }
          }

          rafRef.current = requestAnimationFrame(monitorVad);
        };

        recorder.start(250);
        setState("Listening");
        rafRef.current = requestAnimationFrame(monitorVad);
      } catch (err) {
        if (runGenRef.current !== gen) return;
        setError(
          err instanceof Error
            ? `Microphone access failed: ${err.message}`
            : "Microphone access failed.",
        );
        setState("Sleeping");
      }
    },
    [submitAudioBlob],
  );

  const playLuaAudioAndContinue = useCallback(
    async (
      audioBase64: string | null,
      audioMimeType: string,
      isFinished: boolean,
      gen: number,
    ) => {
      if (runGenRef.current !== gen) return;
      cleanupAudioPlayback();

      if (!audioBase64) {
        if (endOfSpeechAtRef.current !== null) {
          endOfSpeechAtRef.current = null;
        }
        if (isFinished) {
          setState("Finished");
          releaseMicStream();
          return;
        }
        await startListening(gen);
        return;
      }

      lastAudioRef.current = { b64: audioBase64, mime: audioMimeType };
      const url = base64ToBlobUrl(audioBase64, audioMimeType);
      activeAudioUrlRef.current = url;
      const audio = new Audio(url);
      audioElRef.current = audio;

      setState("Speaking");
      audio.onplaying = () => {
        if (endOfSpeechAtRef.current !== null) {
          const ms = Math.round(performance.now() - endOfSpeechAtRef.current);
          endOfSpeechAtRef.current = null;
          setDebug((prev) => ({ ...prev, endOfSpeechToAudioMs: ms }));
        }
      };
      audio.onended = () => {
        if (runGenRef.current !== gen) return;
        if (isFinished) {
          setState("Finished");
          releaseMicStream();
        } else {
          void startListening(gen);
        }
      };
      audio.onerror = () => {
        if (runGenRef.current !== gen) return;
        if (isFinished) {
          setState("Finished");
        } else {
          void startListening(gen);
        }
      };

      try {
        await audio.play();
      } catch {
        // Autoplay blocked fallback: proceed to listening or finished
        if (runGenRef.current !== gen) return;
        if (isFinished) {
          setState("Finished");
        } else {
          await startListening(gen);
        }
      }
    },
    [cleanupAudioPlayback, releaseMicStream, startListening],
  );

  useEffect(() => {
    playLuaAudioRef.current = playLuaAudioAndContinue;
  }, [playLuaAudioAndContinue]);

  const play = useCallback(async () => {
    const gen = ++runGenRef.current;
    setError(null);
    setReactionText("");
    setDebug(INITIAL_DEBUG);
    endOfSpeechAtRef.current = null;
    cleanupAudioPlayback();
    cleanupRecording(true);

    // Request mic permission immediately on user gesture (required by iOS Safari)
    try {
      if (navigator.mediaDevices?.getUserMedia) {
        streamRef.current = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? `Microphone permission denied: ${err.message}`
          : "Microphone permission denied.",
      );
      setState("Sleeping");
      return;
    }

    setState("Thinking");
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const resp = await fetch("/api/speaking-lab/sessions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voice_name: selectedVoice, tts_mode: ttsMode }),
        signal: controller.signal,
      });
      if (runGenRef.current !== gen) return;

      const data = await resp.json();
      if (!resp.ok) {
        setError(String(data?.detail || `Failed to start session (${resp.status})`));
        setState("Sleeping");
        return;
      }

      sessionIdRef.current = data.session_id;
      turnNumberRef.current = data.turn_number ?? 0;
      currentQuestionIdRef.current = data.question_id ?? "intro_greeting_01";
      setLuaText(data.lua_text);
      if (data.tts_error) {
        setError(`TTS notice: ${data.tts_error} (showing text only)`);
      }

      setDebug((prev) => ({
        ...prev,
        questionId: data.question_id ?? "unknown",
        topic: data.topic ?? "unknown",
        branch: data.branch ?? "unknown",
        turnNumber: data.turn_number ?? 0,
        ttsLatencyMs: data.tts_latency_ms ?? null,
        ttsCacheHit: data.tts_cache_hit ?? null,
        turnCostUsd: data.estimated_cost_usd ?? null,
        sessionTotalCostUsd: data.session_total_cost_usd ?? null,
      }));

      await playLuaAudioAndContinue(
        data.audio_base64,
        data.audio_mime_type || "audio/mpeg",
        false,
        gen,
      );
    } catch (err) {
      if (runGenRef.current !== gen) return;
      if (err instanceof Error && err.name === "AbortError") return;
      setError(err instanceof Error ? err.message : "Failed to start speaking session");
      setState("Sleeping");
    }
  }, [cleanupAudioPlayback, cleanupRecording, playLuaAudioAndContinue, selectedVoice, ttsMode]);

  const done = useCallback(() => {
    if (state !== "Listening" || !recorderRef.current) return;
    if (recorderRef.current.state !== "inactive") {
      discardRecordingRef.current = false;
      recorderRef.current.stop();
    }
  }, [state]);

  const repeat = useCallback(async () => {
    if (!lastAudioRef.current || state === "Thinking" || state === "Sleeping") return;
    const gen = ++runGenRef.current;
    cleanupRecording(true);
    await playLuaAudioAndContinue(
      lastAudioRef.current.b64,
      lastAudioRef.current.mime,
      state === "Finished",
      gen,
    );
  }, [cleanupRecording, playLuaAudioAndContinue, state]);

  const stop = useCallback(() => {
    runGenRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    cleanupAudioPlayback();
    cleanupRecording(true);
    releaseMicStream();

    const sid = sessionIdRef.current;
    sessionIdRef.current = null;
    if (sid) {
      void fetch(`/api/speaking-lab/sessions/${sid}/finish`, { method: "POST" }).catch(
        () => {},
      );
    }
    setState("Sleeping");
  }, [cleanupAudioPlayback, cleanupRecording, releaseMicStream]);

  const previewVoice = useCallback(async (voiceName: string) => {
    setError(null);
    cleanupAudioPlayback();
    try {
      const resp = await fetch("/api/speaking-lab/voices/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voice_name: voiceName }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        setError(String(data?.detail || `Preview failed (${resp.status})`));
        return;
      }
      if (data.audio_base64) {
        const url = base64ToBlobUrl(data.audio_base64, data.audio_mime_type || "audio/mpeg");
        activeAudioUrlRef.current = url;
        const audio = new Audio(url);
        audioElRef.current = audio;
        await audio.play();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Voice preview failed");
    }
  }, [cleanupAudioPlayback]);

  return {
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
  };
}
