"""Upload this folder to a Hugging Face Space (free Gradio SDK), in one command.

    python -m pip install huggingface_hub
    python push_to_space.py                                  # Harshita-HF/AI_Python_Tutor_v2
    python push_to_space.py your-name/your-space             # any other Space

- creates the Space (Gradio SDK, free CPU) if it doesn't exist yet;
- uploads this folder and removes old files in the Space that aren't part of it;
- saves GEMINI_API_KEY and JWT_SECRET as Space secrets.

Needs a Hugging Face access token with *Write* permission: https://huggingface.co/settings/tokens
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
    sys.exit("First run:  python -m pip install huggingface_hub")

HERE = Path(__file__).resolve().parent
REPO = sys.argv[1] if len(sys.argv) > 1 else "Harshita-HF/AI_Python_Tutor_v2"
IGNORE = [
    ".env",
    "*/.env",
    "*__pycache__*",
    "*.pyc",
    "*.db",
    "*.db-journal",
    ".git/*",
    "push_to_space.py",
]


def ask(question: str) -> bool:
    return input(f"{question} [Y/n] ").strip().lower() not in ("n", "no")


def gemini_key_from_env_files() -> str:
    """Look for GEMINI_API_KEY in a backend/.env next to this folder (the local project)."""
    places = [
        HERE.parent,
        HERE.parent.parent,
    ]  # Downloads/ (or one level up after "Extract All")
    patterns = ("*/backend/.env", "*/*/backend/.env", "*/*/*/backend/.env")
    for env in [
        HERE / ".env",
        *(e for p in places for pat in patterns for e in sorted(p.glob(pat))),
    ]:
        if env.is_file():
            for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.strip().startswith("GEMINI_API_KEY="):
                    key = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if key:
                        return key
    return ""


def main() -> None:
    if (
        not (HERE / "space_app.py").is_file()
        or not (HERE / "static" / "index.html").is_file()
    ):
        sys.exit(
            f"This folder isn't a complete Space bundle (no space_app.py or static/index.html): {HERE}"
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
    print(f"Signed in as {who}.")
    print(f"Space: https://huggingface.co/spaces/{REPO}")
    if not ask("Upload PyTutor to THIS Space (its old files are replaced)?"):
        sys.exit("Nothing changed.")

    try:
        api.create_repo(REPO, repo_type="space", space_sdk="gradio", exist_ok=True)
    except HfHubHTTPError as e:
        sys.exit(f"Couldn't create or open the Space: {e}")

    print("Uploading... (1-3 minutes, it's about 20 MB)")
    try:
        api.upload_folder(
            repo_id=REPO,
            repo_type="space",
            folder_path=HERE,
            ignore_patterns=IGNORE,
            delete_patterns=[
                "*"
            ],  # remove old files not in this bundle (.gitattributes is kept)
            commit_message="PyTutor AI v2: new Ms. Aanya avatar, welcome intro and natural voice",
        )
    except HfHubHTTPError as e:
        sys.exit(
            f"Upload failed: {e}\nCheck the token has Write access and that the Space belongs to you."
        )
    print("Files uploaded.")

    key = gemini_key_from_env_files()
    if key:
        print(f"Found GEMINI_API_KEY in your local .env (ends with ...{key[-4:]}).")
        if not ask("Save it as a secret in the Space?"):
            key = ""
    if not key:
        key = getpass.getpass(
            "Paste your GEMINI_API_KEY (hidden; press Enter to skip): "
        ).strip()
    if key:
        api.add_space_secret(
            REPO,
            "GEMINI_API_KEY",
            key,
            description="Gemini API key (chat + natural voice)",
        )
        print("  GEMINI_API_KEY saved.")
    else:
        print(
            "  Skipped: add GEMINI_API_KEY later in the Space's Settings > Variables and secrets."
        )
    if ask("Set a JWT_SECRET secret? (say yes the first time)"):
        api.add_space_secret(
            REPO,
            "JWT_SECRET",
            secrets.token_urlsafe(48),
            description="Signs login tokens",
        )
        print("  JWT_SECRET saved.")

    host = REPO.lower().replace("/", "-").replace("_", "-").replace(".", "-")
    print(
        f"\nDone! The Space is building now (about 3-6 minutes)."
        f"\nWatch it:  https://huggingface.co/spaces/{REPO}   (click 'Logs')"
        f"\nOpen app:  https://{host}.hf.space"
    )


if __name__ == "__main__":
    main()
