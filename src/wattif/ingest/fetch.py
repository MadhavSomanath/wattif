"""Shared download helpers: retries, and raw files stamped with the pull date."""
import datetime as dt
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

DATA = Path("data")  # run from the repo root
TODAY = dt.datetime.now(ZoneInfo("Europe/London")).date().isoformat()  # UK date: settlement days are local


def raw_dir(*parts: str) -> Path:
    p = DATA.joinpath("raw", *parts)
    p.mkdir(parents=True, exist_ok=True)
    return p


def stamped(folder: Path, name: str, ext: str) -> Path:
    return folder / f"{name}_pulled-{TODAY}.{ext}"


def latest(folder: Path, name: str) -> Path | None:
    """Most recent pull of `name` (file names sort by pull date)."""
    files = sorted(folder.glob(f"{name}_pulled-*"))
    return files[-1] if files else None


def get(url: str, params: dict | None = None, tries: int = 5) -> requests.Response:
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=120)
            if r.status_code == 200:
                return r
            if r.status_code not in (429, 500, 502, 503, 504):
                r.raise_for_status()
        except (requests.ConnectionError, requests.Timeout):
            pass
        time.sleep(2 ** i)
    raise RuntimeError(f"gave up after {tries} tries: {url} {params}")
