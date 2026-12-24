"""保存界面小型偏好设置；不保存密码等敏感内容。"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

_ALLOWED_KEYS = {"last_input_dir", "last_output_dir"}


def settings_path() -> Path:
    override = os.environ.get("PDF_MERGER_SETTINGS_DIR")
    if override:
        directory = Path(override).expanduser()
    else:
        base = Path(os.environ.get("APPDATA") or Path.home())
        directory = base / "PDFMerger"
    return directory / "settings.json"


def load_settings() -> dict[str, str]:
    path = settings_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return {
        key: value
        for key, value in payload.items()
        if key in _ALLOWED_KEYS and isinstance(value, str) and value.strip()
    }


def save_settings(settings: dict[str, str]) -> None:
    payload = {
        key: value
        for key, value in settings.items()
        if key in _ALLOWED_KEYS and isinstance(value, str) and value.strip()
    }
    path = settings_path()
    temporary_path: Path | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=".settings_",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as temporary_file:
            json.dump(payload, temporary_file, ensure_ascii=False, indent=2)
            temporary_path = Path(temporary_file.name)
        os.replace(temporary_path, path)
        temporary_path = None
    except OSError:
        # 偏好保存失败不应阻断主要功能。
        pass
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
