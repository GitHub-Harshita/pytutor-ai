import { useState } from "react";
import { api } from "../api";
import { emailProblem, emailSuggestion, PASSWORD_RULES, passwordOk } from "../lib/validate";
import { useApp } from "../store";

type Mode = "login" | "signup" | "forgot" | "reset";

const TITLES: Record<Mode, [string, string]> = {
  login: ["Welcome back", "Sign in to pick up where you left off."],
  signup: ["Create your account", "Your progress, quiz scores and solved problems are saved to it."],
  forgot: ["Forgot your password?", "Enter your email and we'll send you a 6-digit code to reset it."],
  reset: ["Check your email", "Enter the 6-digit code and choose a new password."],
};

export function AuthScreen() {
  const setUser = useApp((s) => s.setUser);
  const [mode, setMode] = useState<Mode>("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [emailTouched, setEmailTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const emailError = emailProblem(email);
  const suggestion = emailSuggestion(email);
  const choosingPassword = mode === "signup" || mode === "reset";

  function go(next: Mode) {
    setMode(next);
    setError(null);
    setNotice(null);
    setPassword("");
    setCode("");
    setShowPassword(false);
  }

  async function run<T>(fn: () => Promise<T>, then: (r: T) => void) {
    setError(null);
    setBusy(true);
    try {
      then(await fn());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  type Auth = Awaited<ReturnType<typeof api.login>>;
  const signIn = (r: Auth) => setUser(r.user, r.access_token);

  const sendCode = () =>
    run(
      () => api.forgotPassword(email.trim()),
      (r) => {
        setMode("reset");
        setPassword("");
        setCode("");
        setNotice([r.message, r.dev_hint].filter(Boolean).join(" "));
      },
    );

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setEmailTouched(true);
    if (emailError) return setError(emailError);
    if (choosingPassword && !passwordOk(password)) return setError("Choose a password that meets all three rules below.");
    if (mode === "reset" && !/^\d{6}$/.test(code)) return setError("Enter the 6-digit code from the email.");
    const mail = email.trim();
    if (mode === "login") run(() => api.login(mail, password), signIn);
    else if (mode === "signup") run(() => api.signup(name.trim(), mail, password), signIn);
    else if (mode === "forgot") sendCode();
    else run(() => api.resetPassword(mail, code, password), signIn);
  };

  const [title, subtitle] = TITLES[mode];

  return (
    <main className="auth">
      <section className="auth-art" aria-hidden="true">
        <div className="brand">
          <svg className="brand-mark" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#f6f7fb" /><path d="M20 46V18h13a9 9 0 0 1 0 18H26" fill="none" stroke="#f2a91f" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" /><circle cx="44" cy="46" r="4" fill="#1b2550" /></svg>
          PyTutor AI
        </div>
        <div>
          <p className="chalk-title">Python seekho, apni speed se.</p>
          <pre className="chalk-code">
            <span className="c"># your first lesson</span>{"\n"}
            name = <span className="s">"Arjun"</span>{"\n"}
            <span className="k">for</span> day <span className="k">in</span> range(<span className="s">30</span>):{"\n"}
            {"    "}practice(name, day){"\n"}
            print(<span className="s">"Coder ban gaye!"</span>)
          </pre>
        </div>
        <footer>Ms. Aanya explains every lesson out loud, writes on the board, quizzes you at the right level and reviews your code.</footer>
      </section>

      <section className="auth-form">
        <div className="auth-card">
          <h1>{title}</h1>
          <p>{subtitle}</p>
          {notice && <div className="form-notice" role="status">{notice}</div>}
          {error && <div className="form-error" role="alert">{error}</div>}
          <form onSubmit={submit} noValidate>
            {mode === "signup" && (
              <div className="field">
                <label htmlFor="name">Your name</label>
                <input id="name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Priya" required autoComplete="name" maxLength={60} />
              </div>
            )}
            <div className="field">
              <label htmlFor="email">Email</label>
              <input
                id="email" type="email" inputMode="email" value={email} placeholder="name@gmail.com" autoComplete="email"
                readOnly={mode === "reset"}
                aria-invalid={emailTouched && !!emailError} aria-describedby="email-help"
                onChange={(e) => setEmail(e.target.value)} onBlur={() => setEmailTouched(true)}
              />
              <div id="email-help" className="field-help">
                {emailTouched && email && emailError && <span className="field-bad">{emailError}</span>}
                {suggestion && !emailError && (
                  <span>
                    Did you mean{" "}
                    <button type="button" className="link" onClick={() => setEmail(suggestion)}>{suggestion}</button>?
                  </span>
                )}
              </div>
            </div>
            {mode === "reset" && (
              <div className="field">
                <label htmlFor="code">6-digit code</label>
                <input
                  id="code" className="code-input" value={code} inputMode="numeric" autoComplete="one-time-code" maxLength={6} placeholder="123456"
                  onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                />
              </div>
            )}
            {mode !== "forgot" && (
              <div className="field">
                <div className="field-row">
                  <label htmlFor="password">{mode === "reset" ? "New password" : "Password"}</label>
                  {mode === "login" && (
                    <button type="button" className="link link-sm" onClick={() => go("forgot")}>Forgot password?</button>
                  )}
                </div>
                <div className="password-wrap">
                  <input
                    id="password" type={showPassword ? "text" : "password"} value={password} maxLength={128}
                    onChange={(e) => setPassword(e.target.value)} aria-describedby={choosingPassword ? "password-rules" : undefined}
                    autoComplete={mode === "login" ? "current-password" : "new-password"}
                  />
                  <button type="button" className="password-toggle" aria-pressed={showPassword} onClick={() => setShowPassword(!showPassword)}>
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
                {choosingPassword && (
                  <ul id="password-rules" className="password-rules">
                    {PASSWORD_RULES.map((r) => (
                      <li key={r.label} className={r.ok(password) ? "ok" : ""}>
                        <span aria-hidden="true">{r.ok(password) ? "✓" : "○"}</span> {r.label}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            <button className="btn btn-primary" style={{ width: "100%", height: 46 }} disabled={busy}>
              {busy ? <span className="spinner" /> : { login: "Sign in", signup: "Create account", forgot: "Send code", reset: "Reset password and sign in" }[mode]}
            </button>
          </form>

          {mode === "reset" && (
            <p className="auth-switch">
              Didn't get it? Check spam, or{" "}
              <button className="link" disabled={busy} onClick={sendCode}>send a new code</button>.
            </p>
          )}
          {(mode === "login" || mode === "signup") && (
            <>
              <div className="or">or</div>
              <button className="btn btn-quiet" style={{ width: "100%", height: 46 }} disabled={busy} onClick={() => run(() => api.guest(name.trim() || "Guest"), signIn)}>
                Try it as a guest
              </button>
            </>
          )}
          <p className="auth-switch">
            {mode === "login" ? "New here? " : mode === "signup" ? "Already have an account? " : ""}
            <button className="link" onClick={() => go(mode === "login" ? "signup" : "login")}>
              {mode === "login" ? "Create an account" : mode === "signup" ? "Sign in" : "Back to sign in"}
            </button>
          </p>
        </div>
      </section>
    </main>
  );
}
