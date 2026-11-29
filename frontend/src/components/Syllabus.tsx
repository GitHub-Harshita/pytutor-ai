import { useMemo } from "react";
import { useApp } from "../store";
import { IconChart, IconCheck, IconFlask, IconLogout, IconSettings, IconShield, IconTerminal } from "./Icons";

export function Syllabus() {
  const { lessons, lessonId, progress, openLesson, openModal, logout, syllabusOpen, user } = useApp();
  const completed = new Set(progress?.completed_lessons ?? []);
  const weak = new Set(progress?.weak ?? []);

  const chapters = useMemo(() => {
    const out: { title: string; items: typeof lessons }[] = [];
    for (const l of lessons) {
      if (out.at(-1)?.title !== l.chapter) out.push({ title: l.chapter, items: [] });
      out.at(-1)!.items.push(l);
    }
    return out;
  }, [lessons]);

  const pct = lessons.length ? Math.round((100 * completed.size) / lessons.length) : 0;

  return (
    <nav className={`syllabus${syllabusOpen ? " open" : ""}`} aria-label="Course syllabus">
      <div className="syllabus-head">
        <h2>Python for beginners</h2>
        <p>
          {completed.size} of {lessons.length} lessons done
        </p>
        <div className="meter" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Course progress">
          <i style={{ width: `${pct}%` }} />
        </div>
      </div>
      <div className="syllabus-scroll">
        {chapters.map((ch) => {
          const done = ch.items.filter((l) => completed.has(l.id)).length;
          const [num, name] = ch.title.split(": ");
          return (
            <div className="chapter" key={ch.title}>
              <div className="chapter-title">
                <span>
                  {num}: {name}
                </span>
                <span>
                  {done}/{ch.items.length}
                </span>
              </div>
              {ch.items.map((l) => (
                <button key={l.id} className="lesson-link" aria-current={l.id === lessonId} onClick={() => openLesson(l.id)}>
                  <span className={`lesson-dot${completed.has(l.id) ? " done" : ""}${weak.has(l.id) ? " weak" : ""}`} title={weak.has(l.id) ? "Needs revision" : undefined}>
                    {completed.has(l.id) && <IconCheck strokeWidth={3} />}
                  </span>
                  <span>{l.title}</span>
                  <span className={`kind-tag ${l.kind}`}>{l.kind === "code" ? "</>" : "Aa"}</span>
                </button>
              ))}
            </div>
          );
        })}
      </div>
      <div className="syllabus-foot">
        <button className="foot-link" onClick={() => openModal("practice")}>
          <IconFlask /> Practice problems
        </button>
        <button className="foot-link" onClick={() => openModal("compiler")}>
          <IconTerminal /> Python playground
        </button>
        <button className="foot-link" onClick={() => openModal("dashboard")}>
          <IconChart /> My progress
        </button>
        {user?.is_admin && (
          <button className="foot-link" onClick={() => openModal("admin")}>
            <IconShield /> Admin
          </button>
        )}
        <button className="foot-link only-xs" onClick={() => openModal("settings")}>
          <IconSettings /> Settings
        </button>
        <button className="foot-link" onClick={logout}>
          <IconLogout /> Sign out
        </button>
      </div>
    </nav>
  );
}
