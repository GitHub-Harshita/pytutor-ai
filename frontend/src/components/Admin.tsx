// Admin page (site owner only): who signed up, how they're learning, what they ask Ms. Aanya.
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, downloadUsersCsv, type AdminOverview, type AdminUserDetail, type AdminUserRow } from "../api";
import { useApp } from "../store";
import { Modal } from "./Modal";

const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" }) : "-";

function ago(iso: string) {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days < 30 ? `${days} d ago` : when(iso);
}

const pct = (a: number, b: number) => (b ? `${Math.round((a / b) * 100)}%` : "-");

export function AdminModal() {
  const { openModal, lessons } = useApp();
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [users, setUsers] = useState<AdminUserRow[] | null>(null);
  const [query, setQuery] = useState("");
  const [detail, setDetail] = useState<AdminUserDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.adminOverview().then(setOverview).catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    const t = setTimeout(() => {
      api.adminUsers(query).then(setUsers).catch((e) => setError(e.message));
    }, 250); // wait for typing to pause
    return () => clearTimeout(t);
  }, [query]);

  const open = useCallback((id: number) => {
    setBusy(true);
    api
      .adminUser(id)
      .then(setDetail)
      .catch((e) => setError(e.message))
      .finally(() => setBusy(false));
  }, []);

  // switching between the list and a student: start at the top, not where the list was scrolled to
  useEffect(() => {
    document.querySelector(".modal-body")?.scrollTo({ top: 0 });
  }, [detail]);

  const download = () => downloadUsersCsv().catch((e) => setError(e.message));
  const maxDay = useMemo(() => Math.max(1, ...(overview?.signups_14d.map((d) => d.count) ?? [1])), [overview]);

  return (
    <Modal
      title={detail ? detail.user.name : "Admin"}
      onClose={() => openModal(null)}
      actions={
        detail ? (
          <button className="btn btn-quiet btn-sm" onClick={() => setDetail(null)}>
            ← All users
          </button>
        ) : (
          <button className="btn btn-quiet btn-sm" onClick={download}>
            Download CSV
          </button>
        )
      }
    >
      {error && (
        <div className="form-error" role="alert">
          {error}
        </div>
      )}

      {detail ? (
        <UserDetail d={detail} totalLessons={lessons.length} />
      ) : (
        <div className="admin">
          {overview && (
            <>
              <div className="admin-stats">
                <Stat v={overview.registered} l="registered users" />
                <Stat v={overview.guests} l="guest visits" />
                <Stat v={overview.active_7d} l="active this week" />
                <Stat v={overview.lessons_completed} l="lessons completed" />
                <Stat
                  v={overview.quiz_answers}
                  l={`quiz answers${overview.quiz_accuracy === null ? "" : `, ${Math.round(overview.quiz_accuracy * 100)}% right`}`}
                />
                <Stat v={overview.questions_asked} l="questions to Ms. Aanya" />
              </div>

              <div className="admin-panels">
                <section className="panel">
                  <h3>New sign-ups, last 14 days</h3>
                  <div className="spark" role="img" aria-label={`Sign-ups per day: ${overview.signups_14d.map((d) => d.count).join(", ")}`}>
                    {overview.signups_14d.map((d) => (
                      <div key={d.day} className="spark-col" title={`${d.day}: ${d.count}`}>
                        <span className="spark-n">{d.count || ""}</span>
                        <i style={{ height: `${(d.count / maxDay) * 100}%` }} />
                        <span className="spark-d">{new Date(d.day).getDate()}</span>
                      </div>
                    ))}
                  </div>
                </section>
                <section className="panel">
                  <h3>Most completed lessons</h3>
                  {overview.top_lessons.length ? (
                    overview.top_lessons.map((t) => (
                      <div key={t.lesson_id} className="bar-row">
                        <span className="ellipsis">{t.title}</span>
                        <div className="meter">
                          <i style={{ width: `${(t.count / overview.top_lessons[0].count) * 100}%` }} />
                        </div>
                        <span className="pct">{t.count}</span>
                      </div>
                    ))
                  ) : (
                    <p className="muted">No lessons finished yet.</p>
                  )}
                </section>
                <section className="panel wide">
                  <h3>Latest questions to Ms. Aanya</h3>
                  {overview.recent_questions.length ? (
                    <ul className="admin-questions">
                      {overview.recent_questions.map((q, i) => (
                        <li key={i}>
                          <button className="link" onClick={() => open(q.user_id)}>
                            {q.name}
                          </button>
                          <span className="muted"> · {ago(q.at)}</span>
                          <p>{q.question}</p>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted">No questions yet.</p>
                  )}
                </section>
              </div>
            </>
          )}

          <section className="admin-users">
            <div className="admin-users-head">
              <h3>Registered users{users ? ` (${users.length})` : ""}</h3>
              <input
                type="search"
                placeholder="Search name or email"
                aria-label="Search users"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            {!users ? (
              <p className="muted">Loading...</p>
            ) : users.length === 0 ? (
              <p className="muted">{query ? "Nobody matches that search." : "No one has signed up yet. Guests don't appear here."}</p>
            ) : (
              <div className="table-wrap">
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Email</th>
                      <th>Joined</th>
                      <th className="num">Lessons</th>
                      <th className="num">Quiz right</th>
                      <th className="num">Solved</th>
                      <th className="num">Questions</th>
                      <th>Last active</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((u) => (
                      <tr key={u.id} onClick={() => open(u.id)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && open(u.id)} aria-busy={busy}>
                        <td className="strong">{u.name}</td>
                        <td>{u.email}</td>
                        <td>{when(u.joined)}</td>
                        <td className="num">
                          {u.lessons_done}/{lessons.length}
                        </td>
                        <td className="num">{u.quiz_answers ? `${u.quiz_correct}/${u.quiz_answers}` : "-"}</td>
                        <td className="num">{u.problems_solved}</td>
                        <td className="num">{u.questions}</td>
                        <td>{ago(u.last_active)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <p className="muted admin-note">Passwords are stored encrypted and never shown. Treat these details as private.</p>
        </div>
      )}
    </Modal>
  );
}

function Stat({ v, l }: { v: number; l: string }) {
  return (
    <div className="stat">
      <div className="v">{v}</div>
      <div className="l">{l}</div>
    </div>
  );
}

function UserDetail({ d, totalLessons }: { d: AdminUserDetail; totalLessons: number }) {
  const u = d.user;
  return (
    <div className="admin">
      <p className="admin-who">
        <a href={`mailto:${u.email}`}>{u.email}</a>
        <span className="muted"> · joined {when(u.joined)} · last active {ago(u.last_active)}</span>
      </p>
      <div className="admin-stats">
        <Stat v={u.lessons_done} l={`of ${totalLessons} lessons done`} />
        <Stat v={u.quiz_answers} l={`quiz answers, ${pct(u.quiz_correct, u.quiz_answers)} right`} />
        <Stat v={u.problems_solved} l="practice problems solved" />
        <Stat v={u.questions} l="questions to Ms. Aanya" />
      </div>

      <div className="admin-panels">
        <section className="panel">
          <h3>Lessons</h3>
          {d.lessons.length ? (
            <ul className="admin-list">
              {d.lessons.map((l) => (
                <li key={l.lesson_id}>
                  <span className={l.completed ? "done" : ""}>{l.completed ? "✓" : "○"}</span> {l.title}
                  <span className="muted">
                    {" "}
                    · opened {l.visits}× · {when(l.last_visited)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Hasn't opened a lesson yet.</p>
          )}
        </section>
        <section className="panel">
          <h3>Practice</h3>
          {d.practice.length ? (
            <ul className="admin-list">
              {d.practice.map((p, i) => (
                <li key={i}>
                  <span className={p.solved ? "done" : "miss"}>{p.solved ? "✓" : "✗"}</span> {p.problem}
                  <span className="muted">
                    {" "}
                    · {p.passed}/{p.total} tests · {when(p.at)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No practice submissions yet.</p>
          )}
        </section>
        <section className="panel wide">
          <h3>Quiz answers</h3>
          {d.quizzes.length ? (
            <ul className="admin-list">
              {d.quizzes.map((q, i) => (
                <li key={i}>
                  <span className={q.correct ? "done" : "miss"}>{q.correct ? "✓" : "✗"}</span> {q.question}
                  <span className="muted">
                    {" "}
                    · {q.lesson} · {when(q.at)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No quiz answers yet.</p>
          )}
        </section>
        <section className="panel wide">
          <h3>Conversation with Ms. Aanya</h3>
          {d.chats.length ? (
            <ul className="admin-questions">
              {d.chats.map((c, i) => (
                <li key={i}>
                  <span className="muted">
                    {when(c.at)}
                    {c.rating === 1 ? " · 👍" : c.rating === -1 ? " · 👎" : ""}
                  </span>
                  <p className="strong">{c.question}</p>
                  <p className="admin-answer">{c.answer}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Hasn't asked anything yet.</p>
          )}
        </section>
      </div>
    </div>
  );
}
