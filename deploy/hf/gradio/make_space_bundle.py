"""Build the ready-to-upload Hugging Face Space folder (Gradio SDK) from this project.

    python deploy/hf/gradio/make_space_bundle.py      # -> ../pytutor-hf-space next to the project

Needs Node (it runs `npm run build` in frontend/). Then upload with:
    python ../pytutor-hf-space/push_to_space.py your-name/your-space
"""

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = (
    Path(sys.argv[1]).resolve()
    if len(sys.argv) > 1
    else ROOT.parent / "pytutor-hf-space"
)

frontend = ROOT / "frontend"
if not (frontend / "node_modules").is_dir():
    subprocess.run("npm install", cwd=frontend, shell=True, check=True)
subprocess.run("npm run build", cwd=frontend, shell=True, check=True)

if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir(parents=True)
skip = shutil.ignore_patterns("__pycache__", "*.pyc", ".env", "*.db")
shutil.copytree(ROOT / "backend" / "app", OUT / "backend" / "app", ignore=skip)
shutil.copytree(frontend / "dist", OUT / "static")
shutil.copy(ROOT / "backend" / "requirements.txt", OUT / "requirements.txt")
for name in ("space_app.py", "README.md", "push_to_space.py"):
    shutil.copy(HERE / name, OUT / name)
print(f"Space folder ready: {OUT}")
