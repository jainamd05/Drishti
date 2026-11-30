"""Runtime configuration, read once from environment variables.

Secrets (API keys) are only ever read here on the server; the browser never sees them.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    """Minimal .env loader (KEY=VALUE lines) so no extra dependency is needed."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


@dataclass
class Settings:
    db_path: str = field(default_factory=lambda: os.environ.get("DRISHTI_DB", str(ROOT / "data" / "drishti.db")))
    web_dir: str = field(default_factory=lambda: os.environ.get("DRISHTI_WEB_DIR", str(ROOT / "web")))
    # Auto-select a cloud provider when configured, otherwise use built-in commands.
    llm_provider: str = field(default_factory=lambda: os.environ.get("DRISHTI_LLM_PROVIDER", "").lower())
    anthropic_model: str = field(default_factory=lambda: os.environ.get("DRISHTI_ANTHROPIC_MODEL", "claude-opus-5-5"))
    # Voice needs quick answers, so the agent runs at low effort by default.
    anthropic_effort: str = field(default_factory=lambda: os.environ.get("DRISHTI_ANTHROPIC_EFFORT", "low"))
    gemini_model: str = field(default_factory=lambda: os.environ.get("DRISHTI_GEMINI_MODEL", "gemini-2.5-flash"))
    # Live (speech-to-speech) conversations over /live.
    gemini_live_model: str = field(default_factory=lambda: os.environ.get("DRISHTI_GEMINI_LIVE_MODEL", "gemini-3.1-flash-live-preview"))
    gemini_live_voice: str = field(default_factory=lambda: os.environ.get("DRISHTI_GEMINI_LIVE_VOICE", "Kore"))
    live_idle_seconds: float = field(default_factory=lambda: float(os.environ.get("DRISHTI_LIVE_IDLE_SECONDS", "45")))
    live_max_seconds: float = field(default_factory=lambda: float(os.environ.get("DRISHTI_LIVE_MAX_SECONDS", "600")))
    timezone: str = field(default_factory=lambda: os.environ.get("DRISHTI_TIMEZONE", "Asia/Kolkata"))
    scheduler_interval: float = field(default_factory=lambda: float(os.environ.get("DRISHTI_SCHEDULER_SECONDS", "15")))
    enable_scheduler: bool = field(default_factory=lambda: os.environ.get("DRISHTI_SCHEDULER", "1") != "0")
    # Optional shared secret. When set, /api and /ws require it (use this whenever the
    # server is reachable beyond your own computer, e.g. through an HTTPS tunnel).
    access_token: str = field(default_factory=lambda: os.environ.get("DRISHTI_ACCESS_TOKEN", ""))
    weather_enabled: bool = field(default_factory=lambda: os.environ.get("DRISHTI_WEATHER", "1") != "0")

    def resolved_provider(self) -> str:
        if self.llm_provider:
            return self.llm_provider
        if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
            return "anthropic"
        if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
            return "gemini"
        return "local"


settings = Settings()
