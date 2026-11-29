import { lazy, Suspense, useEffect, useState } from "react";
import { api, tokenStore } from "./api";
import { AuthScreen } from "./components/AuthScreen";
import { Chalkboard } from "./components/Chalkboard";
import { Chat } from "./components/Chat";
import { Intro, introSeen } from "./components/Intro";
import { IconChart, IconMenu, IconMic, IconSettings, IconUser } from "./components/Icons";
import { Notebook } from "./components/Notebook";
import { SettingsModal } from "./components/Settings";
import { Syllabus } from "./components/Syllabus";
import { TutorPanel } from "./components/TutorPanel";
import { speak, stopSpeaking } from "./lib/speech";
import { useListening } from "./lib/useVoice";
import { voiceSupported } from "./lib/voice";
import { currentLesson, useApp, useSettings } from "./store";

// Modals load on demand to keep the first page light.
const PracticeModal = lazy(() => import("./components/Practice").then((m) => ({ default: m.PracticeModal })));
const CompilerModal = lazy(() => import("./components/Compiler").then((m) => ({ default: m.CompilerModal })));
const DashboardModal = lazy(() => import("./components/Dashboard").then((m) => ({ default: m.DashboardModal })));
const AdminModal = lazy(() => import("./components/Admin").then((m) => ({ default: m.AdminModal })));

function useThemeAndScale() {
  const { theme, fontScale } = useSettings();
  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const dark = theme === "dark" || (theme === "system" && mq.matches);
      document.documentElement.dataset.theme = dark ? "dark" : "light";
    };
    apply();
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, [theme]);
  useEffect(() => {
    document.documentElement.style.setProperty("--scale", String(fontScale)); // rem-based, so it really scales
  }, [fontScale]);
}

function Topbar() {
  const { user, progress, openModal, set, syllabusOpen, tutorOpen } = useApp();
  const { always, toggleAlways } = useListening();
  return (
    <header className="topbar">
      <button className="icon-btn only-narrow" aria-label="Open syllabus" aria-expanded={syllabusOpen} onClick={() => set({ syllabusOpen: !syllabusOpen, tutorOpen: false })}>
        <IconMenu />
      </button>
      <div className="brand">
        <svg className="brand-mark" viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="14" fill="#1b2550" /><path d="M20 46V18h13a9 9 0 0 1 0 18H26" fill="none" stroke="#f2a91f" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" /><circle cx="44" cy="46" r="4" fill="#f6f7fb" /></svg>
        PyTutor AI <small>with Ms. Aanya</small>
      </div>
      <div className="topbar-spacer" />
      {!!progress?.streak_days && (
        <span className="streak" title="Days in a row you've practised">
          <b>{progress.streak_days}</b>
          <span>day streak</span>
        </span>
      )}
      <div className="topbar-actions">
        {voiceSupported && (
          <button className="icon-btn" aria-pressed={always} aria-label={always ? "Turn off hands-free voice" : "Hands-free voice: always listening"} title="Hands-free voice" onClick={toggleAlways}>
            <IconMic />
          </button>
        )}
        <button className="icon-btn hide-xs" aria-label="My progress" onClick={() => openModal("dashboard")}>
          <IconChart />
        </button>
        <button className="icon-btn hide-xs" aria-label="Settings" onClick={() => openModal("settings")}>
          <IconSettings />
        </button>
        <button className="icon-btn only-narrow" aria-label="Open Ms. Aanya panel" aria-expanded={tutorOpen} onClick={() => set({ tutorOpen: !tutorOpen, syllabusOpen: false })}>
          <IconUser />
        </button>
        <button className="user-chip" onClick={() => openModal("dashboard")}>
          <span className="avatar-initial">{user?.name?.[0]?.toUpperCase() ?? "?"}</span>
          <span className="name">{user?.name}</span>
        </button>
      </div>
    </header>
  );
}

function Stage() {
  const { view, setView, messages } = useApp();
  const lesson = useApp(currentLesson);
  const showLesson = view === "lesson" && lesson;
  return (
    <main className="stage">
      <div className="stage-tabs" role="tablist">
        <button role="tab" className="stage-tab" aria-selected={!!showLesson} disabled={!lesson} onClick={() => setView("lesson")}>
          {lesson ? lesson.title : "Lesson"}
        </button>
        <button role="tab" className="stage-tab" aria-selected={!showLesson} onClick={() => setView("chat")}>
          Ask Ms. Aanya{messages.length ? ` (${messages.filter((m) => m.role === "user").length})` : ""}
        </button>
      </div>
      <div className="stage-body">
        {showLesson ? lesson.code ? <Chalkboard key={lesson.id} lesson={lesson} /> : <Notebook key={lesson.id} lesson={lesson} /> : <Chat />}
      </div>
    </main>
  );
}

function Workspace() {
  const { modal, toasts, loadContent, refreshProgress, syllabusOpen, tutorOpen, introOpen, set, user } = useApp();
  const lesson = useApp(currentLesson);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([loadContent(), refreshProgress()])
      .then(() => {
        setReady(true);
        if (!introSeen()) set({ introOpen: true });
      })
      .catch((e) => setError((e as Error).message));
  }, [loadContent, refreshProgress, set]);

  // Greet once; narrate each lesson's intro when it opens.
  useEffect(() => {
    if (!ready) return;
    if (!lesson) {
      const first = user?.name && user.name !== "Guest" ? `, ${user.name}` : "";
      useApp.getState().setCaption(`Namaste${first}! I'm Ms. Aanya. Pick a lesson on the left, or ask me anything about Python.`);
      return;
    }
    if (lesson.whiteboard) speak(lesson.explanation);
    else useApp.getState().setCaption(lesson.code?.summary ?? lesson.caption);
    return () => stopSpeaking();
  }, [ready, lesson, user]);

  if (error) return <div className="loading-screen">Couldn't reach the server: {error}</div>;
  if (!ready) return <div className="loading-screen">Opening your notebook…</div>;

  return (
    <div className="shell">
      <Topbar />
      <div className="body">
        <Syllabus />
        <Stage />
        <TutorPanel />
      </div>
      <div className={`scrim${syllabusOpen || tutorOpen ? " show" : ""}`} onClick={() => set({ syllabusOpen: false, tutorOpen: false })} />
      <Suspense fallback={null}>
        {modal === "practice" && <PracticeModal />}
        {modal === "compiler" && <CompilerModal />}
        {modal === "dashboard" && <DashboardModal />}
        {modal === "admin" && <AdminModal />}
      </Suspense>
      {modal === "settings" && <SettingsModal />}
      {introOpen && <Intro onDone={() => set({ introOpen: false })} />}
      <div className="toasts" role="status">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.tone}`}>
            {t.text}
          </div>
        ))}
      </div>
    </div>
  );
}

export default function App() {
  useThemeAndScale();
  const { user, setUser, logout } = useApp();
  const [checking, setChecking] = useState(!!tokenStore.get());

  useEffect(() => {
    if (!tokenStore.get()) return;
    api
      .me()
      .then((u) => setUser(u))
      .catch(() => tokenStore.set(null))
      .finally(() => setChecking(false));
  }, [setUser]);

  useEffect(() => {
    const h = () => logout();
    window.addEventListener("pytutor:unauthorized", h);
    return () => window.removeEventListener("pytutor:unauthorized", h);
  }, [logout]);

  if (checking) return <div className="loading-screen">Opening your notebook…</div>;
  return user ? <Workspace /> : <AuthScreen />;
}
