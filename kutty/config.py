"""Configuration management for Kutty Code."""

from dataclasses import dataclass, field
from pathlib import Path
import os
from dotenv import load_dotenv


@dataclass
class KuttyConfig:
    api_key: str = ""
    model: str = "claude-sonnet-4-20250514"
    max_tokens: int = 8192
    max_iterations: int = 50
    session_dir: Path = field(default_factory=lambda: Path("sessions"))
    working_directory: Path = field(default_factory=Path.cwd)
    temperature: float = 0.0

    @classmethod
    def load(cls) -> "KuttyConfig":
        load_dotenv()
        api_key = os.getenv("ANTHROPIC_API_KEY", "")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY not found in environment or .env file")
        return cls(
            api_key=api_key,
            model=os.getenv("KUTTY_MODEL", "claude-sonnet-4-20250514"),
        )
