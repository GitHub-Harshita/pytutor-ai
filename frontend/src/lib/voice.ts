// Speech recognition + voice-command parsing.
import { useApp } from "../store";
import type { Lesson } from "../types";

type Recognition = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  start: () => void;
  abort: () => void;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onend: (() => void) | null;
  onerror: ((e: { error: string }) => void) | null;
};

const SR: (new () => Recognition) | undefined =
  typeof window !== "undefined"
    ? ((window as unknown as Record<string, unknown>).SpeechRecognition ??
        (window as unknown as Record<string, unknown>).webkitSpeechRecognition) as (new () => Recognition) | undefined
    : undefined;

export const voiceSupported = !!SR;

export type VoiceCommand =
  | { kind: "open"; lessonId: string }
  | { kind: "quiz" }
  | { kind: "next" }
  | { kind: "repeat" }
  | { kind: "ask"; text: string };

// Extra spoken aliases per lesson. Matching uses whole words, so "settings" no longer opens Sets.
const ALIASES: Record<string, string[]> = {
  intro: ["introduction", "python basics"],
  install: ["installation", "setup", "install python"],
  helloworld: ["hello world", "first program"],
  datatypes: ["data types", "types"],
  input: ["user input", "input"],
  ifelse: ["if else", "conditions", "if statement"],
  loops: ["loops", "for loop", "while loop"],
  break: ["break", "continue"],
  functions: ["functions", "function", "def"],
  params: ["parameters", "return"],
  dicts: ["dictionary", "dictionaries", "dict"],
  fileio: ["files", "file handling"],
  errors: ["errors", "exceptions", "try except"],
  modules: ["modules", "imports", "import"],
};

const words = (s: string) => s.toLowerCase().replace(/[^a-z0-9 ]+/g, " ").split(/\s+/).filter(Boolean);
const containsPhrase = (hay: string[], phrase: string) => {
  const p = words(phrase);
  return hay.some((_, i) => p.every((w, j) => hay[i + j] === w));
};

export function parseCommand(text: string, lessons: Lesson[]): VoiceCommand {
  const t = text.trim().toLowerCase();
  if (/^(quiz me|take a quiz|test me)\b/.test(t)) return { kind: "quiz" };
  if (/^(next|next lesson|aage)\b/.test(t)) return { kind: "next" };
  if (/^(repeat|say again|phir se|explain again)\b/.test(t)) return { kind: "repeat" };

  // Navigation only on an explicit verb: "open loops", "teach me dictionaries", "go to lesson functions".
  const nav = /^(?:open|go to|start|teach me|show me|lesson on|lesson)\s+(?:the\s+)?(?:lesson\s+(?:on\s+)?)?(.+)$/.exec(t);
  if (nav) {
    const target = words(nav[1]);
    let best: { id: string; len: number } | null = null;
    for (const l of lessons) {
      for (const phrase of [l.title, l.id, ...(ALIASES[l.id] ?? [])]) {
        if (containsPhrase(target, phrase) && (!best || words(phrase).length > best.len)) best = { id: l.id, len: words(phrase).length };
      }
    }
    if (best) return { kind: "open", lessonId: best.id };
  }
  return { kind: "ask", text: text.trim() };
}

// ---------- recognition singleton ----------
let rec: Recognition | null = null;
let wanted: "off" | "once" | "always" = "off";
let handler: (text: string) => void = () => {};
let listeners: ((on: boolean) => void)[] = [];

const notify = (on: boolean) => listeners.forEach((l) => l(on));

export function onListeningChange(fn: (on: boolean) => void) {
  listeners.push(fn);
  return () => void (listeners = listeners.filter((l) => l !== fn));
}

function startInternal() {
  if (!SR || rec) return;
  rec = new SR();
  rec.continuous = wanted === "always";
  rec.interimResults = false;
  rec.lang = "en-IN";
  rec.onresult = (e) => {
    const last = e.results[e.results.length - 1];
    if (!last.isFinal) return;
    const text = last[0].transcript.trim();
    if (text) handler(text);
    if (wanted === "once") stopListening();
  };
  rec.onend = () => {
    rec = null;
    // keep the always-on mic alive, except while Ms. Aanya is talking (she'd hear herself)
    if (wanted === "always" && !useApp.getState().speaking) setTimeout(startInternal, 250);
    else if (wanted !== "always") {
      wanted = "off";
      notify(false);
    }
  };
  rec.onerror = (e) => {
    if (e.error === "not-allowed" || e.error === "service-not-allowed") {
      wanted = "off";
      useApp.getState().toast("Microphone access was blocked. Allow it in your browser's site settings.", "bad");
    }
  };
  try {
    rec.start();
    notify(true);
  } catch {
    rec = null;
  }
}

export function startListening(mode: "once" | "always", onText: (text: string) => void) {
  if (!SR) {
    useApp.getState().toast("Voice input needs Chrome or Edge.", "bad");
    return;
  }
  handler = onText;
  wanted = mode;
  rec?.abort();
  rec = null;
  startInternal();
}

export function stopListening() {
  wanted = "off";
  rec?.abort();
  rec = null;
  notify(false);
}

export const listeningMode = () => wanted;

// Pause the mic while the tutor speaks; resume afterwards (fixes the self-hearing feedback loop).
useApp.subscribe((s, prev) => {
  if (s.speaking === prev.speaking || wanted !== "always") return;
  if (s.speaking) {
    rec?.abort();
    rec = null;
  } else setTimeout(startInternal, 300);
});
