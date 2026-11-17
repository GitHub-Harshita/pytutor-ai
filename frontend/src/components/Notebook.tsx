// Theory lessons: a ruled notebook page with the teacher's handwritten title and highlighter marks.
import { Fragment } from "react";
import { speak } from "../lib/speech";
import { ask } from "../lib/tutor";
import { useApp } from "../store";
import type { Lesson } from "../types";

/** Renders the tiny board markup: ==highlight==, [[boxed code]]. No innerHTML anywhere. */
function Inline({ text }: { text: string }) {
  const parts = text.split(/(==.+?==|\[\[.+?\]\])/g).filter(Boolean);
  return (
    <>
      {parts.map((p, i) =>
        p.startsWith("==") ? (
          <mark key={i} className="hl">{p.slice(2, -2)}</mark>
        ) : p.startsWith("[[") ? (
          <code key={i} className="boxed">{p.slice(2, -2)}</code>
        ) : (
          <Fragment key={i}>{p}</Fragment>
        ),
      )}
    </>
  );
}

export function Notebook({ lesson }: { lesson: Lesson }) {
  const { completeLesson, progress, set } = useApp();
  const wb = lesson.whiteboard!;
  const done = progress?.completed_lessons.includes(lesson.id);

  return (
    <div className="notebook-wrap">
      <article className="notebook">
        <div className="chapter-name">{lesson.chapter}</div>
        <h1>{wb.title}</h1>
        <ul className="board-lines">
          {wb.lines.map((line, i) =>
            line === "" ? (
              <li key={i} className="gap" aria-hidden="true" />
            ) : (
              <li key={i}>
                {line.startsWith("→ ") ? (
                  <>
                    <span className="arrow" aria-hidden="true">→</span>
                    <Inline text={line.slice(2)} />
                  </>
                ) : (
                  <Inline text={line} />
                )}
              </li>
            ),
          )}
        </ul>
        <div className="sticky-notes">
          {wb.cards.map((c) => (
            <div className="sticky" key={c.label}>
              <div className="icon" aria-hidden="true">{c.icon}</div>
              <b>{c.label}</b>
              <span>{c.desc}</span>
            </div>
          ))}
        </div>

        <details className="explain-text">
          <summary>Read what Ms. Aanya says</summary>
          {lesson.explanation}
        </details>

        <div className="notebook-actions">
          <button className="btn btn-primary" onClick={() => speak(lesson.explanation)}>
            Listen to the lesson
          </button>
          <button className="btn btn-quiet" onClick={() => ask(`Explain "${lesson.title}" again more simply`, "explain_simple")}>
            Explain it more simply
          </button>
          <button
            className="btn btn-quiet"
            onClick={() => {
              set({ tutorOpen: true });
              window.dispatchEvent(new Event("pytutor:quiz"));
            }}
          >
            Take the quiz
          </button>
          <button className="btn btn-quiet" onClick={() => completeLesson(lesson.id)} disabled={done}>
            {done ? "Done" : "Mark as done"}
          </button>
        </div>
      </article>
    </div>
  );
}
