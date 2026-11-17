// Text-driven lip sync for Ms. Aanya.
//
// The Web Speech API gives no audio samples, so we can't measure loudness. Instead we
// follow the TEXT being spoken: every character maps to a mouth shape (a "viseme"), and
// a clock advances through the text at the speaking rate. When the browser fires word
// `boundary` events we snap the clock to the real position, so the mouth stays in sync
// even if the voice speeds up or pauses. Some voices never fire boundaries; then the
// estimated clock alone drives it.

export interface MouthShape {
  open: number; // 0 closed … 1 wide open (jaw drop)
  wide: number; // ~0.5 narrow/pursed … 1.15 stretched
  round: number; // 0 flat … 1 rounded (o / u)
}

export interface MouthState extends MouthShape {
  active: number; // 0 = show the static smile, 1 = show the animated mouth
}

const V: Record<string, MouthShape> = {
  rest: { open: 0, wide: 1, round: 0 },
  A: { open: 1, wide: 1, round: 0 }, // a
  E: { open: 0.5, wide: 1.12, round: 0 }, // e
  I: { open: 0.32, wide: 1.15, round: 0 }, // i, y
  O: { open: 0.78, wide: 0.72, round: 1 }, // o
  U: { open: 0.38, wide: 0.55, round: 1 }, // u, w
  M: { open: 0, wide: 0.95, round: 0 }, // m b p: lips pressed
  F: { open: 0.14, wide: 1.02, round: 0 }, // f v: lip under teeth
  L: { open: 0.42, wide: 1, round: 0 }, // l t d n th
  C: { open: 0.28, wide: 1, round: 0 }, // other consonants
};

function visemeFor(ch: string | undefined): MouthShape {
  if (!ch) return V.rest;
  const c = ch.toLowerCase();
  if (c === "a") return V.A;
  if (c === "e") return V.E;
  if (c === "i" || c === "y") return V.I;
  if (c === "o") return V.O;
  if (c === "u" || c === "w") return V.U;
  if ("mbp".includes(c)) return V.M;
  if ("fv".includes(c)) return V.F;
  if ("ltdn".includes(c)) return V.L;
  if (/[a-z0-9]/.test(c)) return V.C;
  return V.rest; // spaces and punctuation: brief rest
}

// deterministic small variation so repeated letters don't look robotic
const jitter = (i: number) => 0.88 + ((i * 2654435761) % 1000) / 1000 * 0.24;

type Listener = (s: MouthState) => void;

const listeners = new Set<Listener>();
const state: MouthState = { open: 0, wide: 1, round: 0, active: 0 };

let text = "";
let msPerChar = 60;
let t0 = 0;
let speaking = false;
let raf = 0;
// Loudness of the audio actually playing (0..1), when we have it: closes the mouth in
// pauses and opens it wider on stressed syllables. Null = text timing only.
let level: (() => number) | null = null;
let lastLevel = -1; // for debugging: last loudness sample (-1 = none)

function frame(now: number) {
  let target: MouthShape = V.rest;
  if (speaking) {
    const idx = Math.floor((now - t0) / msPerChar);
    if (idx < text.length) {
      const v = visemeFor(text[idx]);
      const j = jitter(idx);
      target = { open: Math.min(1, v.open * j), wide: v.wide, round: v.round };
      if (level) {
        const l = level();
        lastLevel = l;
        // silence -> closed lips; louder -> a little more open than the viseme alone
        const gain = l < 0.02 ? 0 : Math.min(1.25, 0.35 + l * 5);
        target = { ...target, open: Math.min(1, target.open * gain) };
      }
    }
  }
  const k = 0.32; // smoothing: how quickly the mouth moves toward the target shape
  state.open += (target.open - state.open) * k;
  state.wide += (target.wide - state.wide) * k;
  state.round += (target.round - state.round) * k;
  state.active += ((speaking ? 1 : 0) - state.active) * 0.18;

  listeners.forEach((l) => l(state));

  const settled = !speaking && state.active < 0.01 && state.open < 0.01;
  if (settled) {
    state.active = 0;
    state.open = 0;
    listeners.forEach((l) => l(state));
    raf = 0;
    return;
  }
  raf = requestAnimationFrame(frame);
}

function ensureRunning() {
  if (!raf) raf = requestAnimationFrame(frame);
}

export const lipSync = {
  /** Call when the utterance actually starts playing. `rate` = SpeechSynthesisUtterance.rate */
  start(spokenText: string, rate = 1) {
    text = spokenText;
    level = null;
    msPerChar = 62 / Math.max(0.5, rate); // ~16 characters per second at rate 1
    t0 = performance.now();
    speaking = true;
    ensureRunning();
  },
  /** Lip sync for a recorded clip: spread `spokenText` evenly over `durationMs`. */
  startTimed(spokenText: string, durationMs: number, loudness: (() => number) | null = null) {
    text = spokenText;
    msPerChar = Math.max(20, durationMs / Math.max(1, spokenText.length));
    t0 = performance.now();
    level = loudness;
    speaking = true;
    ensureRunning();
  },
  /** Word boundary from the speech engine: re-align our clock to the real position. */
  sync(charIndex: number) {
    if (!speaking) return;
    t0 = performance.now() - charIndex * msPerChar;
  },
  stop() {
    speaking = false;
    level = null;
    ensureRunning();
  },
  /** Characters of the current text spoken so far (drives typed-out captions). */
  position(): number {
    if (!speaking) return text.length;
    return Math.min(text.length, Math.max(0, Math.floor((performance.now() - t0) / msPerChar)));
  },
  /** How long `spokenText` takes at `rate` when no voice is driving the clock. */
  durationMs(spokenText: string, rate = 1) {
    return spokenText.length * (62 / Math.max(0.5, rate));
  },
  /** Last audio loudness sample used for the lips (-1 when driven by text timing only). */
  loudness: () => (level ? lastLevel : -1),
  subscribe(fn: Listener) {
    listeners.add(fn);
    fn(state);
    return () => void listeners.delete(fn);
  },
};

// Dev-only handle so the animation can be tested without a speech engine:
//   __lipSync.start("Namaste, aaj hum loops seekhenge", 1)
if (import.meta.env.DEV) (window as unknown as { __lipSync: typeof lipSync }).__lipSync = lipSync;
