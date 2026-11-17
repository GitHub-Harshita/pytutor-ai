import { useEffect } from "react";
import { useApp } from "../store";
import { Modal } from "./Modal";

const pct = (x: number) => `${Math.round(x * 100)}%`;

export function DashboardModal() {
  const { progress, lessons, problems, openModal, openLesson, refreshProgress, user } = useApp();
  useEffect(() => {
    refreshProgress();
  }, [refreshProgress]);
  const title = (id: string) => lessons.find((l) => l.id === id)?.title ?? id;

  if (!progress) return null;
  const rec = progress.recommendation;
  const goTo = (id: string) => {
    openModal(null);
    openLesson(id);
  };

  return (
    <Modal title={`${user?.name ?? "Your"}'s progress`} onClose={() => openModal(null)}>
      <div className="dash">
        <div className="stat">
          <div className="v">
            {progress.completed_lessons.length}/{lessons.length}
          </div>
          <div className="l">lessons done</div>
        </div>
        <div className="stat">
          <div className="v">
            {progress.solved_problems.length}/{problems.length}
          </div>
          <div className="l">problems solved</div>
        </div>
        <div className="stat">
          <div className="v">{progress.quiz_accuracy === null ? "-" : pct(progress.quiz_accuracy)}</div>
          <div className="l">quiz accuracy ({progress.quiz_attempts} answers)</div>
        </div>
        <div className="stat">
          <div className="v">{progress.streak_days}</div>
          <div className="l">day streak</div>
        </div>

        {rec && (
          <div className="panel wide recommend">
            <b>
              Recommended next: {rec.action === "practice" ? rec.title : title(rec.lesson_id)}
            </b>
            <p>{rec.reason}</p>
            <button
              className="btn btn-primary btn-sm"
              onClick={() => (rec.action === "practice" ? openModal("practice") : goTo(rec.lesson_id))}
            >
              {rec.action === "revise" ? "Revise it" : rec.action === "practice" ? "Open practice" : "Start lesson"}
            </button>
          </div>
        )}

        <div className="panel">
          <h3>Chapters</h3>
          {progress.chapters.map((c) => (
            <div className="bar-row" key={c.title}>
              <span>{c.title.split(": ")[1] ?? c.title}</span>
              <div className="meter">
                <i style={{ width: `${(100 * c.done) / c.total}%` }} />
              </div>
              <span className="pct">
                {c.done}/{c.total}
              </span>
            </div>
          ))}
        </div>

        <div className="panel">
          <h3>Topic mastery (from quizzes)</h3>
          {progress.mastery.length === 0 ? (
            <p className="muted">Take a quiz on any lesson and your mastery for that topic shows up here.</p>
          ) : (
            progress.mastery.map((m) => (
              <div className="bar-row" key={m.lesson_id}>
                <button className="link" style={{ textAlign: "left", fontWeight: 500 }} onClick={() => goTo(m.lesson_id)}>
                  {m.title}
                </button>
                <div className={`meter ${m.mastery < 0.5 ? "mastery-low" : m.mastery < 0.75 ? "mastery-mid" : ""}`}>
                  <i style={{ width: pct(Math.max(m.mastery, 0.03)) }} />
                </div>
                <span className="pct">{pct(m.mastery)}</span>
              </div>
            ))
          )}
        </div>

        <div className="panel">
          <h3>Strong topics</h3>
          <div className="tags">
            {progress.strengths.length ? (
              progress.strengths.map((id) => (
                <span className="tag good" key={id}>
                  {title(id)}
                </span>
              ))
            ) : (
              <p className="muted">Score 75% or more on a topic (2+ answers) to see it here.</p>
            )}
          </div>
        </div>
        <div className="panel">
          <h3>Needs revision</h3>
          <div className="tags">
            {progress.weak.length ? (
              progress.weak.map((id) => (
                <button className="tag bad" key={id} onClick={() => goTo(id)}>
                  {title(id)}
                </button>
              ))
            ) : (
              <p className="muted">Nothing flagged. Topics under 50% will appear here.</p>
            )}
          </div>
        </div>
      </div>
    </Modal>
  );
}
