"""Replace a Hugging Face Space with this project, in one command.

    pip install huggingface_hub
    python deploy/hf/push_to_space.py                         # Harshita-HF/AI_Python_Tutor
    python deploy/hf/push_to_space.py your-name/your-space    # any other Space

What it does:
1. uploads the project (Dockerfile, backend, frontend...) and deletes every old file in the
   Space that isn't part of it, so nothing stale is left behind;
2. optionally copies GEMINI_API_KEY from backend/.env into the Space's secrets and sets a
   JWT_SECRET, so you don't have to paste them by hand.

Your local .env, .venv, node_modules, databases and build output are never uploaded.
Needs a Hugging Face access token with *write* permission: https://huggingface.co/settings/tokens
"""

from __future__ import annotations

import getpass
import os
import secrets
import sys
from pathlib import Path

try:
    from huggingface_hub import HfApi
    from huggingface_hub.utils import HfHubHTTPError
except ImportError:
    sys.exit("First run:  pip install huggingface_hub")

ROOT = Path(__file__).resolve().parents[2]
REPO = sys.argv[1] if len(sys.argv) > 1 else "Harshita-HF/AI_Python_Tutor"

# never upload secrets, local environments, caches or build output
IGNORE = [
    ".env",
    "*/.env",
    "*node_modules*",
    "*.venv*",
    "*venv/*",
    "*__pycache__*",
    "*.pytest_cache*",
    "*.ruff_cache*",
    "*.db",
    "*.db-journal",
    "*.sqlite3",
    "frontend/dist/*",
    "frontend/public/pyodide/*",
    "*tsconfig.tsbuildinfo",
    ".git/*",
    ".github/*",
]


def read_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def ask(question: str) -> bool:
    return input(f"{question} [Y/n] ").strip().lower() not in ("n", "no")


def main() -> None:
    if not (ROOT / "Dockerfile").is_file() or not (ROOT / "backend").is_dir():
        sys.exit(
            f"Run this from the project; couldn't find Dockerfile and backend/ in {ROOT}"
        )

    token = (
        os.environ.get("HF_TOKEN")
        or getpass.getpass(
            "Paste your Hugging Face WRITE token (it stays hidden): "
        ).strip()
    )
    api = HfApi(token=token)
    try:
        who = api.whoami()["name"]
    except HfHubHTTPError:
        sys.exit(
            "That token didn't work. Make a new one with 'Write' access at https://huggingface.co/settings/tokens"
        )
    print(f"Signed in as {who}. Space: https://huggingface.co/spaces/{REPO}")

    if not ask("This REPLACES all files in that Space with this project. Continue?"):
        sys.exit("Nothing changed.")

    print("Uploading... (a minute or two)")
    try:
        api.upload_folder(
            repo_id=REPO,
            repo_type="space",
            folder_path=ROOT,
            ignore_patterns=IGNORE,
            delete_patterns=[
                "*"
            ],  # remove old files that aren't in this project (.gitattributes is kept)
            commit_message="PyTutor AI v2: new Ms. Aanya avatar, welcome intro and natural voice",
        )
    except HfHubHTTPError as e:
        sys.exit(
            f"Upload failed: {e}\nCheck that the token has Write access and that you own {REPO}."
        )
    print("Files uploaded.")

    env = read_env(ROOT / "backend" / ".env")
    key = env.get("GEMINI_API_KEY", "")
    if key and ask("Save GEMINI_API_KEY from backend/.env as a secret in the Space?"):
        api.add_space_secret(
            REPO,
            "GEMINI_API_KEY",
            key,
            description="Gemini API key (chat + natural voice)",
        )
        print("  GEMINI_API_KEY saved.")
    elif not key:
        print(
            "  No GEMINI_API_KEY in backend/.env: add it in the Space's Settings > Variables and secrets."
        )
    if ask(
        "Set a fresh JWT_SECRET secret? (say yes the first time; it signs everyone out)"
    ):
        api.add_space_secret(
            REPO,
            "JWT_SECRET",
            secrets.token_urlsafe(48),
            description="Signs login tokens",
        )
        print("  JWT_SECRET saved.")

    print(
        f"\nDone! The Space is rebuilding now (about 5-10 minutes)."
        f"\nWatch it here: https://huggingface.co/spaces/{REPO}  (click 'Logs' to see the build)"
    )


if __name__ == "__main__":
    main()
