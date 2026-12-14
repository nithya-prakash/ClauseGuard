from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Any OpenAI-compatible chat API. The default is a local Ollama server;
    # for Groq use https://api.groq.com/openai/v1 and a Groq key.
    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str = "ollama"
    llm_model: str = "qwen2.5:7b"
    llm_timeout_seconds: float = 600

    # The TF-IDF baseline beat the LoRA classifier on the 63-clause benchmark, so it is the default.
    classifier: Literal["tfidf", "lora"] = "tfidf"

    database_path: Path = ROOT / "clauseguard.db"
    upload_dir: Path = ROOT / "uploads"
    max_upload_mb: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()
