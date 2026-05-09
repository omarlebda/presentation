import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    anthropic_api_key: str = ""

    generator_model: str = "claude-opus-4-7"
    analyzer_model: str = "claude-haiku-4-5"
    qa_model: str = "claude-haiku-4-5"

    knowledge_base_dir: Path = REPO_ROOT / "knowledge-base"
    profiles_dir: Path = REPO_ROOT / "profiles"
    outputs_dir: Path = REPO_ROOT / "outputs"
    assets_dir: Path = REPO_ROOT / "assets"

    api_host: str = "0.0.0.0"
    api_port: int = 8000


settings = Settings()

# claude-agent-sdk and the anthropic SDK both read ANTHROPIC_API_KEY from the
# environment, so push it from .env into os.environ at import time.
if settings.anthropic_api_key and not os.getenv("ANTHROPIC_API_KEY"):
    os.environ["ANTHROPIC_API_KEY"] = settings.anthropic_api_key
