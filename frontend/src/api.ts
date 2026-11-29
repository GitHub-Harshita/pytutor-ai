import type { ChatMessage, CodeReview, Lesson, Problem, Progress, QuizSet, Source, TestResult, User } from "./types";

// Same-origin in dev (Vite proxy). In production the build is given the Cloud Run backend URL.
const BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");
const TOKEN_KEY = "pytutor.token";

export const tokenStore = {
  get: () => {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set: (t: string | null) => {
    try {
      if (t) localStorage.setItem(TOKEN_KEY, t);
      else localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* private mode: stay signed in for this tab only */
    }
  },
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = tokenStore.get();
  const res = await fetch(BASE + path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail))
        detail = body.detail.map((d: { msg: string }) => d.msg.replace(/^Value error, /, "")).join(" ");
    } catch {
      /* not JSON */
    }
    if (res.status === 401) window.dispatchEvent(new Event("pytutor:unauthorized"));
    throw new ApiError(res.status, detail);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

// ---------- admin page ----------
export type AdminOverview = {
  registered: number; guests: number; active_7d: number; lessons_completed: number;
  quiz_answers: number; quiz_accuracy: number | null; problems_solved: number; questions_asked: number;
  signups_14d: { day: string; count: number }[];
  top_lessons: { lesson_id: string; title: string; count: number }[];
  recent_questions: { user_id: number; name: string; question: string; at: string }[];
};
export type AdminUserRow = {
  id: number; name: string; email: string | null; joined: string; lessons_done: number; quiz_answers: number;
  quiz_correct: number; problems_solved: number; questions: number; last_active: string;
};
export type AdminUserDetail = {
  user: AdminUserRow;
  lessons: { lesson_id: string; title: string; visits: number; completed: boolean; last_visited: string | null }[];
  quizzes: { lesson: string; question: string; correct: boolean; at: string }[];
  practice: { problem: string; passed: number; total: number; solved: boolean; at: string }[];
  chats: { question: string; answer: string; rating: number | null; at: string }[];
};

/** Download the users CSV (needs the login token, so it can't be a plain link). */
export async function downloadUsersCsv() {
  const token = tokenStore.get();
  const res = await fetch(BASE + "/api/admin/users.csv", { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new ApiError(res.status, `Download failed (${res.status})`);
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: `pytutor-users-${new Date().toISOString().slice(0, 10)}.csv` });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export type TTSStatus = { available: boolean; model: string | null; default_voice: string; voices: { name: string; character: string }[] };

/** Natural-voice clip for `text` (WAV). Throws ApiError with the HTTP status on failure. */
export async function fetchSpeech(text: string, voice: string | undefined, signal?: AbortSignal): Promise<Blob> {
  const token = tokenStore.get();
  const res = await fetch(BASE + "/api/tts", {
    method: "POST",
    signal,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify({ text, voice: voice || undefined }),
  });
  if (!res.ok) throw new ApiError(res.status, `Voice request failed (${res.status})`);
  return res.blob();
}

const post = <T>(path: string, body: unknown) => request<T>(path, { method: "POST", body: JSON.stringify(body) });

type AuthResponse = { access_token: string; user: User };

export const api = {
  signup: (name: string, email: string, password: string) => post<AuthResponse>("/api/auth/signup", { name, email, password }),
  login: (email: string, password: string) => post<AuthResponse>("/api/auth/login", { email, password }),
  guest: (name: string) => post<AuthResponse>("/api/auth/guest", { name }),
  forgotPassword: (email: string) => post<{ message: string; dev_hint: string | null }>("/api/auth/forgot", { email }),
  resetPassword: (email: string, code: string, password: string) =>
    post<AuthResponse>("/api/auth/reset", { email, code, password }),
  me: () => request<User>("/api/auth/me"),
  ttsStatus: () => request<TTSStatus>("/api/tts/status"),
  adminOverview: () => request<AdminOverview>("/api/admin/overview"),
  adminUsers: (q = "") => request<AdminUserRow[]>(`/api/admin/users?q=${encodeURIComponent(q)}`),
  adminUser: (id: number) => request<AdminUserDetail>(`/api/admin/users/${id}`),

  lessons: () => request<{ lessons: Lesson[] }>("/api/lessons/all"),
  problems: () => request<{ problems: Problem[] }>("/api/practice"),

  progress: () => request<Progress>("/api/progress"),
  lessonEvent: (lessonId: string, completed = false) => post<void>(`/api/progress/lessons/${lessonId}`, { completed }),

  generateQuiz: (lessonId: string, count = 3) => post<QuizSet>("/api/quiz/generate", { lesson_id: lessonId, count }),
  recordAttempt: (body: { lesson_id: string; question: string; correct: boolean; source: string; difficulty: string }) =>
    post<{ ok: boolean }>("/api/quiz/attempts", body),

  submitPractice: (id: string, code: string, results: TestResult[]) =>
    post<{ solved: boolean; passed: number; total: number; message: string }>(`/api/practice/${id}/submit`, { code, results }),
  reviewPractice: (id: string, code: string, results: TestResult[]) => post<CodeReview>(`/api/practice/${id}/review`, { code, results }),

  rate: (messageId: number, rating: 1 | -1) => post<void>(`/api/chat/${messageId}/feedback`, { rating }),
};

export interface StreamHandlers {
  onSources: (s: Source[]) => void;
  onToken: (t: string) => void;
  onDone: (messageId: number) => void;
  onError: (message: string) => void;
}

/** POST + Server-Sent Events. (EventSource can't POST, so we parse the stream ourselves.) */
export async function streamChat(
  body: { message: string; lesson_id: string | null; mode: string; history: Pick<ChatMessage, "role" | "content">[] },
  h: StreamHandlers,
  signal?: AbortSignal,
) {
  const token = tokenStore.get();
  let res: Response;
  try {
    res = await fetch(BASE + "/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if ((e as Error).name !== "AbortError") h.onError("Can't reach the server. Check your internet connection.");
    return;
  }
  if (!res.ok || !res.body) {
    let detail = "Ms. Aanya couldn't answer right now.";
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* ignore */
    }
    if (res.status === 401) window.dispatchEvent(new Event("pytutor:unauthorized"));
    h.onError(detail);
    return;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let sep: number;
      while ((sep = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, sep);
        buffer = buffer.slice(sep + 2);
        const event = /^event: (.*)$/m.exec(block)?.[1];
        const data = /^data: (.*)$/m.exec(block)?.[1];
        if (!event || !data) continue;
        const payload = JSON.parse(data);
        if (event === "sources") h.onSources(payload.sources);
        else if (event === "token") h.onToken(payload.t);
        else if (event === "done") h.onDone(payload.message_id);
        else if (event === "error") h.onError(payload.message);
      }
    }
  } catch (e) {
    if ((e as Error).name !== "AbortError") h.onError("The connection dropped while Ms. Aanya was answering.");
  }
}
