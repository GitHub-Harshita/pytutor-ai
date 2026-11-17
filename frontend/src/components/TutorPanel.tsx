import { speak, stopSpeaking } from "../lib/speech";
import { ask } from "../lib/tutor";
import { handleVoiceText, useListening } from "../lib/useVoice";
import { voiceSupported } from "../lib/voice";
import { currentLesson, useApp } from "../store";
import { Avatar } from "./Avatar";
import { IconMic } from "./Icons";
import { QuizCard } from "./QuizCard";

export function TutorPanel() {
  const { speaking, caption, tutorOpen, progress, openLesson, openModal, lessons } = useApp();
  const lesson = useApp(currentLesson);
  const { listening, toggleOnce } = useListening();
  const rec = progress?.recommendation;

  return (
    <aside className={`tutor${tutorOpen ? " open" : ""}`} aria-label="Ms. Aanya, your AI tutor">
      <div className="tutor-card">
        <div className={`tutor-face${speaking ? " speaking" : ""}`}>
          <Avatar speaking={speaking} live crop="portrait" size={132} />
        </div>
        <div>
          <div className="tutor-name">Ms. Aanya</div>
          <div className="tutor-role">{speaking ? "Speaking…" : listening ? "Listening…" : "Your Python teacher"}</div>
        </div>
      </div>

      <section className="tutor-section">
        <h3>
          What she's saying
          {speaking && (
            <button className="btn btn-quiet btn-sm" onClick={stopSpeaking}>
              Stop
            </button>
          )}
        </h3>
        <p className={`caption${caption ? "" : " empty"}`} aria-live="polite">
          {caption || "Pick a lesson and I'll explain it out loud, with captions here."}
        </p>
      </section>

      <section className="tutor-section">
        {voiceSupported && (
          <button className={`btn btn-quiet speak-btn${listening ? " listening" : ""}`} onClick={() => toggleOnce(handleVoiceText)} style={{ marginBottom: 8 }}>
            <IconMic width={18} /> {listening ? "Listening... tap to stop" : "Ask by voice"}
          </button>
        )}
        <div className="mini-actions">
          <button className="btn btn-quiet" disabled={!lesson} onClick={() => lesson && ask(`Explain "${lesson.title}" again more simply`, "explain_simple")}>
            Explain simpler
          </button>
          <button className="btn btn-quiet" disabled={!lesson} onClick={() => lesson && ask(`Show me another example for "${lesson.title}"`, "example")}>
            New example
          </button>
          <button className="btn btn-quiet" disabled={!caption} onClick={() => speak(caption)}>
            Repeat
          </button>
          <button className="btn btn-quiet" onClick={() => openModal("practice")}>
            Practise
          </button>
        </div>
      </section>

      <section className="tutor-section">
        <h3>Quick quiz</h3>
        <QuizCard />
      </section>

      {rec && rec.lesson_id !== lesson?.id && (
        <section className="tutor-section">
          <div className="recommend">
            <b>
              {rec.action === "revise" ? "Revise: " : rec.action === "practice" ? "Practise: " : "Up next: "}
              {rec.action === "practice" ? rec.title : lessons.find((l) => l.id === rec.lesson_id)?.title}
            </b>
            <p>{rec.reason}</p>
            <button className="btn btn-primary btn-sm" onClick={() => (rec.action === "practice" ? openModal("practice") : openLesson(rec.lesson_id))}>
              {rec.action === "revise" ? "Revise it" : rec.action === "practice" ? "Open practice" : "Start lesson"}
            </button>
          </div>
        </section>
      )}
    </aside>
  );
}
