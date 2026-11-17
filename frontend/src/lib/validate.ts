// Sign-in form checks. The server checks the same things again; these just give instant, friendly feedback.

// name@domain.tld: one @, no spaces, a dot in the domain, a 2+ letter ending (.com, .in, .ac.in, .edu ...)
const EMAIL = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$/;

/** Returns a message when the email is malformed, or null when it looks right. */
export function emailProblem(raw: string): string | null {
  const email = raw.trim();
  if (!email) return "Enter your email address.";
  if (/\s/.test(email)) return "An email address can't contain spaces.";
  const at = email.indexOf("@");
  if (at < 0) return "Add an @ and the email provider, like name@gmail.com.";
  if (at !== email.lastIndexOf("@")) return "An email address has only one @.";
  if (at === 0) return "Add your name before the @, like name@gmail.com.";
  const domain = email.slice(at + 1);
  if (!domain) return "Add the email provider after the @, like gmail.com.";
  if (!domain.includes(".")) return `"${domain}" is missing its ending, like ${domain}.com or ${domain}.in.`;
  if (email.includes("..") || !EMAIL.test(email)) return "That doesn't look like a valid email. Use the form name@gmail.com.";
  return null;
}

// common slips when typing well-known providers
const TYPOS: Record<string, string> = {
  "gmial.com": "gmail.com", "gmai.com": "gmail.com", "gamil.com": "gmail.com", "gmail.con": "gmail.com",
  "gmail.co": "gmail.com", "gmail.cm": "gmail.com", "gmal.com": "gmail.com", "gnail.com": "gmail.com",
  "gmail.om": "gmail.com", "gmaill.com": "gmail.com", "yahooo.com": "yahoo.com", "yaho.com": "yahoo.com",
  "yahoo.con": "yahoo.com", "hotmial.com": "hotmail.com", "hotmail.con": "hotmail.com",
  "outlok.com": "outlook.com", "outlook.con": "outlook.com", "rediffmial.com": "rediffmail.com",
};

/** "riya@gmial.com" -> "riya@gmail.com"; null when nothing looks mistyped. */
export function emailSuggestion(raw: string): string | null {
  const email = raw.trim();
  const at = email.lastIndexOf("@");
  if (at < 1) return null;
  const fixed = TYPOS[email.slice(at + 1).toLowerCase()];
  return fixed ? `${email.slice(0, at)}@${fixed}` : null;
}

export const PASSWORD_RULES = [
  { label: "At least 8 characters", ok: (p: string) => p.length >= 8 },
  { label: "A letter (a-z)", ok: (p: string) => /\p{L}/u.test(p) },
  { label: "A number (0-9)", ok: (p: string) => /\d/.test(p) },
];

export const passwordOk = (p: string) => PASSWORD_RULES.every((r) => r.ok(p));
