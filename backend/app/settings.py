"""Runtime settings loaded from backend/.env or the process environment."""

import os
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

BACKEND_ENV = Path(__file__).resolve().parents[1] / ".env"
_file_settings = dotenv_values(BACKEND_ENV)
load_dotenv(BACKEND_ENV)


def csv_setting(name: str, default: str) -> list[str]:
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


ALLOWED_ORIGINS = csv_setting(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)
API_HOST = os.getenv("API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("API_PORT", "8010"))
# A key deliberately supplied in backend/.env wins over a stale shell key;
# process environment remains the fallback when no project key is configured.
OPENROUTER_API_KEY = str(
    _file_settings.get("OPENROUTER_API_KEY") or os.getenv("OPENROUTER_API_KEY", "")
).strip()
OPENROUTER_MODEL = str(
    _file_settings.get("OPENROUTER_MODEL") or os.getenv(
        "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct"
    )
).strip()
GEMINI_API_KEY = str(_file_settings.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY", "")).strip()
GEMINI_MODEL = str(_file_settings.get("GEMINI_MODEL") or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")).strip()
GROQ_API_KEY = str(_file_settings.get("GROQ_API_KEY") or os.getenv("GROQ_API_KEY", "")).strip()
GROQ_MODEL = str(_file_settings.get("GROQ_MODEL") or os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")).strip()
LLM_ORDER = [item.strip().lower() for item in os.getenv("LLM_ORDER", "gemini,groq,openrouter").split(",") if item.strip()]
DEMO_MODE = os.getenv("DEMO_MODE", "false").strip().lower() in {"1", "true", "yes", "on"}
LLM_ENABLED = bool(GEMINI_API_KEY or GROQ_API_KEY or OPENROUTER_API_KEY) and not DEMO_MODE
def backend_path_setting(name: str) -> str:
    """Resolve relative model paths from the backend folder, independent of cwd."""
    value = os.getenv(name, "").strip()
    if not value:
        return ""
    path = Path(value).expanduser()
    return str(path if path.is_absolute() else BACKEND_ENV.parent / path)


KOKORO_MODEL_PATH = backend_path_setting("KOKORO_MODEL_PATH")
KOKORO_VOICES_PATH = backend_path_setting("KOKORO_VOICES_PATH")
KOKORO_VOICE = os.getenv("KOKORO_VOICE", "af_heart").strip()
KOKORO_PROVIDER = os.getenv("KOKORO_PROVIDER", "CUDAExecutionProvider").strip()
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "").strip()
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu").strip()
MEMORY_DB_PATH = os.getenv(
    "MEMORY_DB_PATH", str(Path(__file__).resolve().parents[1] / "data" / "steady.sqlite3")
).strip()
