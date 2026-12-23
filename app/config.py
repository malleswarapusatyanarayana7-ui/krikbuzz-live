from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]
# Minimal dependency-free .env reader; process environment wins.
if (ROOT / ".env").exists():
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

def env(key, default=""):
    return os.environ.get(key, default)

DATABASE_URL = env("DATABASE_URL","postgresql://krikbuzz:localdemo@localhost:5432/krikbuzz")
REDIS_URL = env("REDIS_URL","redis://localhost:6379/0")
LLM_BASE_URL = env("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
LLM_MODEL = env("LLM_MODEL", "llama-3.3-70b-versatile")
LLM_API_KEY = env("LLM_API_KEY")
BALL_INTERVAL = max(0.1, float(env("BALL_INTERVAL", "2.5")))
