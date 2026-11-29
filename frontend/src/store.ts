import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { api, tokenStore } from "./api";
import type { ChatMessage, Lesson, Problem, Progress, User } from "./types";

export type View = "lesson" | "chat";
export type Modal = null | "practice" | "compiler" | "dashboard" | "settings";

interface Toast {
  id: number;
  text: string;
  tone: "info" | "good" | "bad";
}

interface AppState {
  user: User | null;
  lessons: Lesson[];
  problems: Problem[];
  progress: Progress | null;
  lessonId: string | null;
  view: View;
  modal: Modal;
  compilerSeed: { code: string; stdin?: string } | null;
  messages: ChatMessage[];
  caption: string;
  speaking: boolean;
  toasts: Toast[];
  syllabusOpen: boolean; // mobile drawer
  tutorOpen: boolean; // mobile sheet
  introOpen: boolean; // welcome intro overlay

  setUser: (u: User | null, token?: string | null) => void;
  logout: () => void;
  loadContent: () => Promise<void>;
  refreshProgress: () => Promise<void>;
  openLesson: (id: string) => void;
  completeLesson: (id: string) => Promise<void>;
  setView: (v: View) => void;
  openModal: (m: Modal, seed?: { code: string; stdin?: string }) => void;
  setMessages: (fn: (m: ChatMessage[]) => ChatMessage[]) => void;
  setCaption: (c: string) => void;
  setSpeaking: (s: boolean) => void;
  toast: (text: string, tone?: Toast["tone"]) => void;
  set: (p: Partial<AppState>) => void;
}

let toastId = 0;

export const useApp = create<AppState>((set, get) => ({
  user: null,
  lessons: [],
  problems: [],
  progress: null,
  lessonId: null,
  view: "chat",
  modal: null,
  compilerSeed: null,
  messages: [],
  caption: "",
  speaking: false,
  toasts: [],
  syllabusOpen: false,
  tutorOpen: false,
  introOpen: false,

  setUser: (user, token) => {
    if (token !== undefined) tokenStore.set(token);
    set({ user });
  },
  logout: () => {
    tokenStore.set(null);
    try {
      sessionStorage.removeItem("pytutor.introSeen"); // greet again on the next sign-in
    } catch {
      /* ignore */
    }
    set({ introOpen: false, user: null, progress: null, messages: [], lessonId: null, view: "chat", modal: null });
  },
  loadContent: async () => {
    const [{ lessons }, { problems }] = await Promise.all([api.lessons(), api.problems()]);
    set({ lessons, problems });
  },
  refreshProgress: async () => {
    try {
      set({ progress: await api.progress() });
    } catch {
      /* non-critical */
    }
  },
  openLesson: (id) => {
    set({ lessonId: id, view: "lesson", syllabusOpen: false });
    api.lessonEvent(id).then(get().refreshProgress).catch(() => {});
  },
  completeLesson: async (id) => {
    const already = get().progress?.completed_lessons.includes(id);
    await api.lessonEvent(id, true).catch(() => {});
    await get().refreshProgress();
    if (!already) get().toast("Lesson marked as done", "good");
  },
  setView: (view) => set({ view }),
  openModal: (modal, seed) => set(modal ? { modal, compilerSeed: seed ?? null, syllabusOpen: false, tutorOpen: false } : { modal, compilerSeed: seed ?? null }),
  setMessages: (fn) => set({ messages: fn(get().messages) }),
  setCaption: (caption) => set({ caption }),
  setSpeaking: (speaking) => set({ speaking }),
  toast: (text, tone = "info") => {
    const id = ++toastId;
    set({ toasts: [...get().toasts, { id, text, tone }] });
    setTimeout(() => set({ toasts: get().toasts.filter((t) => t.id !== id) }), 3500);
  },
  set: (p) => set(p),
}));

// ---------- settings (persisted per browser) ----------
export type Theme = "system" | "light" | "dark";

interface SettingsState {
  theme: Theme;
  tts: boolean;
  volume: number;
  rate: number;
  fontScale: number;
  /** "natural" = AI voice from the server (falls back to the browser voice); "browser" = built-in voice only */
  voiceEngine: "natural" | "browser";
  /** natural voice name; empty = the server's default */
  voiceName: string;
  update: (p: Partial<Omit<SettingsState, "update">>) => void;
}

const safeStorage = createJSONStorage(() => {
  try {
    localStorage.setItem("__t", "1");
    localStorage.removeItem("__t");
    return localStorage;
  } catch {
    const mem = new Map<string, string>();
    return { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => void mem.set(k, v), removeItem: (k) => void mem.delete(k) };
  }
});

export const useSettings = create<SettingsState>()(
  persist(
    (set) => ({
      theme: "system",
      tts: true,
      volume: 0.9,
      rate: 0.95,
      fontScale: 1,
      voiceEngine: "natural",
      voiceName: "",
      update: (p) => set(p),
    }),
    { name: "pytutor.settings", storage: safeStorage },
  ),
);

export const currentLesson = (s: AppState) => s.lessons.find((l) => l.id === s.lessonId) ?? null;
