// Mirrors the FastAPI schemas (backend/app/schemas.py).

export type LessonKind = "theory" | "code";

export interface Lesson {
  id: string;
  chapter: string;
  title: string;
  kind: LessonKind;
  explanation: string;
  caption: string;
  quiz: { question: string; options: string[]; answer: number };
  whiteboard?: { title: string; lines: string[]; cards: { icon: string; label: string; desc: string }[] };
  code?: {
    source: string;
    narrations: string[];
    output: string[];
    outputExplanation: string;
    summary: string;
    stdin?: string;
  };
}

export interface User {
  id: number;
  name: string;
  email: string | null;
  is_guest: boolean;
  is_admin?: boolean;
}

export interface Source {
  index: number;
  title: string;
  source: string;
  lesson_id: string | null;
  snippet: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  serverId?: number;
  rating?: 1 | -1;
  streaming?: boolean;
  error?: boolean;
}

export type Difficulty = "easy" | "medium" | "hard";

export interface QuizQuestion {
  question: string;
  code?: string | null;
  options: string[];
  answer_index: number;
  explanation: string;
  difficulty: Difficulty;
}

export interface QuizSet {
  lesson_id: string;
  source: "ai" | "static";
  difficulty: Difficulty;
  questions: QuizQuestion[];
}

export interface PracticeTest {
  name: string;
  code: string;
  expected: string;
}

export interface Problem {
  id: string;
  title: string;
  topic_id: string;
  difficulty: Difficulty;
  description: string;
  hints: string[];
  starter: string;
  tests: PracticeTest[];
  forbidden?: string[];
  required?: string[];
}

export interface TestResult {
  name: string;
  passed: boolean;
  output: string;
  expected: string;
  error: string | null;
}

export interface CodeReview {
  verdict: "correct" | "almost" | "needs_work";
  summary: string;
  strengths: string[];
  issues: { line: number | null; message: string }[];
  hint: string;
  complexity_note?: string | null;
}

export interface Progress {
  completed_lessons: string[];
  visited_lessons: string[];
  solved_problems: string[];
  quiz_attempts: number;
  quiz_accuracy: number | null;
  chapters: { title: string; done: number; total: number }[];
  mastery: { lesson_id: string; title: string; mastery: number; attempts: number }[];
  strengths: string[];
  weak: string[];
  recommendation: { lesson_id: string; title: string; reason: string; action: "start" | "revise" | "practice" } | null;
  streak_days: number;
}

export interface RunResult {
  output: string;
  error: string | null;
  timedOut?: boolean;
}
