"""Best-effort, disk-backed OpenAlex diagnostics shared by Streamlit processes.

Diagnostics must never interrupt corpus retrieval or DAS assessment.
"""
from __future__ import annotations

import json
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("cache_v5") / "diagnostics"
ROOT.mkdir(parents=True, exist_ok=True)

VALID_CHANNELS = {"corpus", "assessment"}


def _path(channel: str) -> Path:
    if channel not in VALID_CHANNELS:
        raise ValueError(f"Unknown diagnostics channel: {channel}")
    return ROOT / f"openalex_{channel}.json"


def get_diagnostics(channel: str) -> dict:
    """Read the latest diagnostics for one channel.

    A concurrent writer may briefly make the file unavailable; diagnostics
    are non-critical, so return an empty dict rather than affecting the run.
    """
    path = _path(channel)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, PermissionError, json.JSONDecodeError, OSError):
        return {}


def update_diagnostics(channel: str, **values) -> dict:
    """Best-effort atomic update for one diagnostics channel.

    Multiple Streamlit processes can touch the diagnostics directory on
    Windows. os.replace() can transiently raise WinError 5 when another
    process, antivirus scanner, or indexer has a file handle open. Retry the
    replace briefly, then abandon only the diagnostic update. Never allow
    monitoring to stop the actual corpus/assessment job.
    """
    path = _path(channel)
    current = get_diagnostics(channel)
    current.update(values)
    current["channel"] = channel
    current["updated_at"] = datetime.now(timezone.utc).isoformat()

    payload = json.dumps(current, ensure_ascii=False, indent=2)
    tmp = path.with_name(
        f"{path.name}.{os.getpid()}.{time.time_ns()}.{random.randrange(1_000_000)}.tmp"
    )

    try:
        tmp.write_text(payload, encoding="utf-8")

        for attempt in range(8):
            try:
                os.replace(tmp, path)
                return current
            except PermissionError:
                if attempt == 7:
                    break
                time.sleep(0.05 * (2 ** attempt))
            except OSError:
                if attempt == 7:
                    break
                time.sleep(0.05 * (2 ** attempt))

        # Monitoring is best-effort. If Windows still refuses the replace,
        # leave the previous diagnostics intact and let the real job continue.
        return current
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def get_all_diagnostics() -> dict:
    return {
        "corpus": get_diagnostics("corpus"),
        "assessment": get_diagnostics("assessment"),
    }
