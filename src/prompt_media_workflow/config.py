from __future__ import annotations

import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "internal.json"
ENV_PATH = ROOT / ".env"


def load_dotenv(path: Path = ENV_PATH) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def load_internal_config() -> dict:
    load_dotenv()
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def get_openai_api_key() -> str | None:
    load_dotenv()
    return os.getenv("OPENAI_API_KEY")


def apply_render_profile(app_config: dict, profile: str | None) -> dict:
    if not profile:
        return app_config
    rendering = app_config.get("rendering")
    if not isinstance(rendering, dict):
        return app_config
    profiles = rendering.get("profiles")
    if not isinstance(profiles, dict):
        return app_config
    selected = profiles.get(profile)
    if not isinstance(selected, dict):
        return app_config
    for key, value in selected.items():
        if key == "diffusers" and isinstance(value, dict):
            rendering.setdefault("diffusers", {})
            rendering["diffusers"].update(value)
        else:
            rendering[key] = value
    return app_config
