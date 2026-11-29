// Ms. Aanya's voice.
//
// 1. Natural voice (default): the backend turns text into speech with Gemini's neural TTS
//    (/api/tts), which sounds like a real person. Long answers are split into sentences;
//    the next clip is fetched while the current one plays, so she doesn't pause between them.
// 2. Browser voice: the Web Speech API voices that come with Chrome / Edge / Safari. Used
//    when the natural voice isn't set up (no GEMINI_API_KEY), is busy (free-tier quota) or
//    offline, or when the learner picks it in Settings.
//
// Either way her lips follow along (lib/lipsync); with the natural voice they also follow
// the loudness of the real audio, so they close in pauses.
import { api, ApiError, fetchSpeech } from "../api";
import { useApp, useSettings } from "../store";
import { lipSync } from "./lipsync";

const synth: SpeechSynthesis | null = typeof window !== "undefined" && "speechSynthesis" in window ? window.speechSynthesis : null;

/** Strip markdown, code blocks and emoji so the voice reads naturally. */
export function speakable(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, " (see the code on screen) ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\[(\d+)\]/g, "")
    .replace(/[*_#>]+/g, "")
    .replace(/\p{Extended_Pictographic}/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * - "voiced": she was heard
 * - "silent": no voice available or read-aloud is off (with speakWithLips, lips and captions still ran)
 * - "blocked": the browser wants a click before it plays audio (lips and captions still ran)
 * - "cancelled": stopSpeaking() or another line interrupted
 */
export type SpeakResult = "voiced" | "silent" | "blocked" | "cancelled";

let generation = 0;
let active: { stop(): void } | null = null; // whatever is playing right now
let fetches: AbortController | null = null;

const isCurrent = (gen: number) => gen === generation;
const setSpeaking = (on: boolean) => useApp.getState().setSpeaking(on);

function halt() {
  active?.stop();
  active = null;
  fetches?.abort();
  fetches = null;
  synth?.cancel();
  lipSync.stop();
}

/** Speak `text` (and show it as the caption). Any previous speech is cancelled. */
export function speak(text: string, caption = true): Promise<void> {
  if (caption) useApp.getState().setCaption(text);
  return say(text, false).then(() => undefined);
}

/** Like speak(), but her lips always move, even with no voice. Used by the welcome intro. */
export function speakWithLips(text: string): Promise<SpeakResult> {
  return say(text, true);
}

export function stopSpeaking() {
  generation++;
  halt();
  setSpeaking(false);
}

async function say(text: string, mimeWhenSilent: boolean): Promise<SpeakResult> {
  halt();
  const gen = ++generation;
  const clean = speakable(text);
  if (!clean) return "silent";
  const { tts, voiceEngine } = useSettings.getState();
  if (!tts) return mimeWhenSilent ? mime(clean, gen, "silent") : "silent";

  let rest = clean;
  if (voiceEngine === "natural" && (await naturalAvailable())) {
    if (!isCurrent(gen)) return "cancelled";
    const r = await playNatural(clean, gen);
    if (r.result !== "fallback") {
      if (isCurrent(gen)) setSpeaking(false);
      if (r.result === "blocked" && mimeWhenSilent && r.rest) return mime(r.rest, gen, "blocked");
      return r.result;
    }
    rest = r.rest; // natural voice failed part-way: the browser voice finishes the answer
    if (!isCurrent(gen)) return "cancelled";
  }
  const res = await browserSay(rest, gen, mimeWhenSilent);
  if (isCurrent(gen)) setSpeaking(false);
  return res;
}

// ---------- natural voice ----------
let status: Promise<boolean> | null = null;
let naturalOff = false; // server said it isn't configured: don't keep asking this session

export function naturalAvailable(): Promise<boolean> {
  if (naturalOff) return Promise.resolve(false);
  status ??= api
    .ttsStatus()
    .then((s) => s.available)
    .catch(() => {
      status = null; // network blip: try again next time
      return false;
    });
  return status;
}

// The first clip is short (about one phrase): the voice is generated per clip, so she starts
// talking after ~2 s instead of waiting for a whole paragraph; the rest is fetched while she speaks.
const FIRST_CLIP = 90;
const NEXT_CLIP = 220; // short enough to be generated while the previous clip plays
// Keep speakable() and chunksOf() in step with backend/app/services/speech_text.py: the server
// pre-generates lesson audio under the same clip texts (tests/test_speech_text.py checks it).

/** Split into sentence-sized clips: a short first one so she starts quickly. */
export function chunksOf(text: string): string[] {
  const out: string[] = [];
  let cur = "";
  const pieces = text.split(/(?<=[.!?।])\s+/).flatMap((s) => {
    const parts: string[] = [];
    while (s.length > 480) {
      const cut = s.lastIndexOf(" ", 480);
      parts.push(s.slice(0, cut > 200 ? cut : 480));
      s = s.slice(cut > 200 ? cut + 1 : 480);
    }
    return [...parts, s];
  });
  for (const p of pieces.map((s) => s.trim()).filter(Boolean)) {
    const limit = out.length === 0 ? FIRST_CLIP : NEXT_CLIP;
    if (cur && cur.length + 1 + p.length > limit) {
      out.push(cur);
      cur = p;
    } else cur = cur ? `${cur} ${p}` : p;
  }
  if (cur) out.push(cur);
  // A long first sentence would keep her silent while it's generated: start with its first phrase.
  if (out[0] && out[0].length > FIRST_CLIP) {
    const head = out[0];
    let cut = Math.max(head.lastIndexOf(", ", FIRST_CLIP), head.lastIndexOf("; ", FIRST_CLIP), head.lastIndexOf(": ", FIRST_CLIP));
    if (cut < 30) cut = head.lastIndexOf(" ", FIRST_CLIP);
    if (cut > 30) out.splice(0, 1, head.slice(0, cut + 1).trim(), head.slice(cut + 1).trim());
  }
  return out;
}

// recent clips, so "Repeat", the intro and re-opened lessons play instantly
const clips = new Map<string, Promise<Blob>>();
function clip(text: string, signal?: AbortSignal): Promise<Blob> {
  const voice = useSettings.getState().voiceName;
  const key = `${voice}|${text}`;
  let p = clips.get(key);
  if (!p) {
    p = fetchSpeech(text, voice, signal);
    p.catch(() => clips.delete(key));
    clips.set(key, p);
    while (clips.size > 40) clips.delete(clips.keys().next().value!);
  }
  return p;
}

/** Start fetching a line ahead of time (e.g. the greeting while the intro animates in). */
export async function prefetchSpeech(text: string) {
  const { tts, voiceEngine } = useSettings.getState();
  if (!tts || voiceEngine !== "natural" || !(await naturalAvailable())) return;
  const [first] = chunksOf(speakable(text));
  if (first) clip(first).catch(() => {});
}

const timeout = <T,>(p: Promise<T>, ms: number) =>
  Promise.race([p, new Promise<never>((_, rej) => setTimeout(() => rej(new ApiError(504, "timeout")), ms))]);

async function playNatural(clean: string, gen: number): Promise<{ result: SpeakResult | "fallback"; rest: string }> {
  const parts = chunksOf(clean);
  const ctrl = new AbortController();
  fetches = ctrl;
  for (let i = 0; i < parts.length; i++) {
    const rest = parts.slice(i).join(" ");
    let blob: Blob;
    try {
      blob = await timeout(clip(parts[i], ctrl.signal), i === 0 ? 12000 : 20000);
    } catch (e) {
      if (!isCurrent(gen)) return { result: "cancelled", rest };
      if (e instanceof ApiError && e.status === 503) naturalOff = true;
      return { result: "fallback", rest };
    }
    if (!isCurrent(gen)) return { result: "cancelled", rest };
    // fetch the next two clips while this one plays, so there's no gap between sentences
    for (const next of parts.slice(i + 1, i + 3)) clip(next, ctrl.signal).catch(() => {});
    const r = await playBlob(blob, parts[i], gen);
    if (r === "cancelled" || r === "blocked") return { result: r, rest };
    if (r === "error") return { result: "fallback", rest };
  }
  return { result: "voiced", rest: "" };
}

// Web Audio analyser for real-loudness lip sync (only once the browser lets audio run).
let ctx: AudioContext | null = null;
let analyser: AnalyserNode | null = null;
function audioGraph() {
  const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!ctx && AC) {
    ctx = new AC();
    analyser = ctx.createAnalyser();
    analyser.fftSize = 512;
    analyser.connect(ctx.destination);
  }
  return ctx && analyser && ctx.state === "running" ? { ctx, analyser } : null;
}
if (typeof window !== "undefined") {
  const unlock = () => {
    try {
      audioGraph();
      ctx?.resume();
    } catch {
      /* no Web Audio: text timing only */
    }
  };
  for (const ev of ["pointerdown", "keydown", "touchstart"]) addEventListener(ev, unlock, { capture: true, passive: true });
}

function playBlob(blob: Blob, text: string, gen: number): Promise<"ended" | "blocked" | "cancelled" | "error"> {
  const { volume, rate } = useSettings.getState();
  const url = URL.createObjectURL(blob);
  const audio = new Audio(url);
  audio.volume = volume;
  // the rate slider was tuned for browser voices (default 0.95); the natural voice's own pace is 1.0
  audio.playbackRate = Math.min(1.5, Math.max(0.6, rate / 0.95));
  audio.preservesPitch = true;

  let level: (() => number) | null = null;
  let source: MediaElementAudioSourceNode | null = null;
  const graph = audioGraph();
  if (graph) {
    try {
      source = graph.ctx.createMediaElementSource(audio);
      source.connect(graph.analyser);
      const buf = new Float32Array(graph.analyser.fftSize);
      level = () => {
        graph.analyser.getFloatTimeDomainData(buf);
        let sum = 0;
        for (const v of buf) sum += v * v;
        return Math.sqrt(sum / buf.length);
      };
    } catch {
      source = null;
    }
  }

  return new Promise((resolve) => {
    let done = false;
    let started = false;
    const finish = (r: "ended" | "blocked" | "cancelled" | "error") => {
      if (done) return;
      done = true;
      audio.onplaying = audio.onended = audio.onerror = null;
      audio.pause();
      source?.disconnect();
      URL.revokeObjectURL(url);
      if (active === handle) active = null;
      if (isCurrent(gen)) lipSync.stop();
      resolve(r);
    };
    const handle = { stop: () => finish("cancelled") };
    active = handle;
    audio.onplaying = () => {
      if (started || !isCurrent(gen)) return;
      started = true;
      setSpeaking(true);
      const secs = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : text.length * 0.065;
      lipSync.startTimed(text, (secs * 1000) / audio.playbackRate, level);
    };
    audio.onended = () => finish("ended");
    audio.onerror = () => finish("error");
    audio.play().catch((e: DOMException) => finish(e?.name === "NotAllowedError" ? "blocked" : e?.name === "AbortError" ? "cancelled" : "error"));
  });
}

// ---------- browser voice ----------
// Female Indian-English voices that ship with common browsers / OSes, best first:
// Edge "Neerja (Natural)", Windows "Heera", macOS/iOS "Veena", Android/Chrome Google en-IN.
const PREFERRED = /neerja|heera|veena|kajal|aditi|raveena|lekha|swara/i;
const FEMALE = /female|woman|samantha|zira|karen|moira|tessa|serena|susan|libby|sonia|aria|jenny|natasha|google uk english female/i;
const MALE = /\bmale\b|prabhat|ravi|rishi|hemant|madhur|david|mark|daniel|alex|fred|george|guy|ryan/i;

function pickVoice(): SpeechSynthesisVoice | undefined {
  const voices = synth?.getVoices() ?? [];
  const score = (v: SpeechSynthesisVoice) =>
    (PREFERRED.test(v.name) ? 8 : 0) +
    (v.lang === "en-IN" ? 4 : v.lang.startsWith("en") ? 1 : -20) +
    (FEMALE.test(v.name) ? 3 : 0) -
    (MALE.test(v.name) ? 6 : 0) +
    (/natural|neural|online/i.test(v.name) ? 1 : 0);
  return [...voices].sort((a, b) => score(b) - score(a))[0];
}

function browserSay(clean: string, gen: number, mimeWhenSilent: boolean): Promise<SpeakResult> {
  if (!synth) return mimeWhenSilent ? mime(clean, gen, "silent") : Promise.resolve("silent");
  const { volume, rate } = useSettings.getState();
  return new Promise((resolve) => {
    let started = false;
    let settled = false;
    const settle = (r: SpeakResult | Promise<SpeakResult>) => {
      if (settled) return;
      settled = true;
      clearTimeout(watchdog);
      if (active === handle) active = null;
      Promise.resolve(r).then(resolve);
    };
    const handle = { stop: () => settle("cancelled") };
    active = handle;

    const u = new SpeechSynthesisUtterance(clean);
    const v = pickVoice();
    if (v) u.voice = v;
    u.lang = v?.lang ?? "en-IN";
    u.volume = volume;
    u.rate = rate;
    u.pitch = 1.05;
    u.onstart = () => {
      if (!isCurrent(gen)) return;
      started = true;
      setSpeaking(true);
      lipSync.start(clean, rate);
    };
    // word boundaries keep the lips aligned with the real voice (not all voices send them)
    u.onboundary = (e) => isCurrent(gen) && lipSync.sync(e.charIndex);
    u.onend = () => {
      if (!isCurrent(gen)) return settle("cancelled");
      lipSync.stop();
      settle(started ? "voiced" : mimeWhenSilent ? mime(clean, gen, "silent") : "silent");
    };
    u.onerror = (e) => {
      if (!isCurrent(gen)) return settle("cancelled");
      lipSync.stop();
      if (started) return settle("voiced");
      const why = e.error === "not-allowed" ? "blocked" : "silent";
      settle(mimeWhenSilent ? mime(clean, gen, why) : why);
    };
    // Some browsers neither start nor error when there are no voices: give up after a moment.
    const watchdog = setTimeout(() => {
      if (started || !isCurrent(gen)) return;
      synth.cancel();
      settle(mimeWhenSilent ? mime(clean, gen, "silent") : "silent");
    }, 1600);
    synth.speak(u);
  });
}

// ---------- no voice at all: lips + captions only ----------
function mime(clean: string, gen: number, why: "silent" | "blocked"): Promise<SpeakResult> {
  return new Promise((resolve) => {
    if (!isCurrent(gen)) return resolve("cancelled");
    const { rate } = useSettings.getState();
    setSpeaking(true);
    lipSync.start(clean, rate);
    const finish = (r: SpeakResult) => {
      clearTimeout(timer);
      if (active === handle) active = null;
      if (isCurrent(gen)) {
        lipSync.stop();
        setSpeaking(false);
      }
      resolve(r);
    };
    const handle = { stop: () => finish("cancelled") };
    active = handle;
    const timer = setTimeout(() => finish(why), lipSync.durationMs(clean, rate) + 250);
  });
}

if (synth) synth.onvoiceschanged = () => synth.getVoices();
