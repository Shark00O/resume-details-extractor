"""Fixed facts about the app: folders, model, limits."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP = "Resume Details Extractor"
VERSION = "1.1.0"
MODEL_FILE = "Qwen3.5-4B-Q4_K_M.gguf"
MODEL_SHA256 = "217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14"
MODEL_LICENCE = "Apache 2.0"


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def program_folder() -> Path:
    return Path(sys.executable).parent if frozen() else Path(__file__).resolve().parents[2]


def data_folder() -> Path:
    """Private to the signed-in Windows user. The override exists for tests only and is ignored by the installed app."""
    if not frozen() and os.environ.get("RDE_DATA"):
        return Path(os.environ["RDE_DATA"])
    return Path(os.environ["LOCALAPPDATA"]) / "ResumeDetailsExtractor"


def model_path() -> Path:
    return program_folder() / "models" / MODEL_FILE


def chat_template() -> list[str] | None:
    from .engine.prompt import CHAT
    return list(CHAT) if CHAT else None
