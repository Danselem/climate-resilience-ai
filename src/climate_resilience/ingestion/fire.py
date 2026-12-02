"""Active fire detections from NASA FIRMS.

FIRMS is an event dataset, not a grid: each row is a detection by an overpass,
with a location, a time and a confidence class. That makes it the one hazard in
this pilot that can be published per ward without inventing resolution — a point
falls inside a boundary or it does not.

History starts in 2012 for VIIRS (S-NPP, 375 m) and 2001 for MODIS (1 km). The
pilot uses VIIRS: finer, and the archive is long enough to say something about
the last decade.

A detection is not a fire, and this module does not pretend otherwise: one fire
can produce many detections across overpasses, small fires are missed, and cloud
or smoke suppresses detection. The envelope carries those caveats.
"""

from __future__ import annotations

import csv
import io
import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from ..config import Settings
from ..envelope import DatasetRef
from .http import get_text

AREA_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
SOURCE = "VIIRS_SNPP_SP"
LICENCE = "NASA FIRMS open data (NASA EOSDIS); attribution requested"
WINDOW_DAYS = 5
MAX_WORKERS = 2
# Confidence classes for VIIRS: low, nominal, high. Low-confidence detections are
# mostly false positives over hot surfaces; they are counted but flagged.
KEPT_CONFIDENCE = ("n", "h")


@dataclass(frozen=True)
class FireExtract:
    frame: pd.DataFrame
    dataset: DatasetRef
    raw_paths: list[Path]
    processed_path: Path
    dropped_low_confidence: int


def fetch_detections(
    settings: Settings,
    *,
    bbox: tuple[float, float, float, float],
    start: str,
    end: str,
    version: str,
    api_key: str,
) -> FireExtract:
    """Download 5-day windows, caching each raw response.

    The area endpoint accepts at most five days per request, so a decade is about
    a thousand requests. They are cached individually: a re-run after a failure
    resumes rather than starting over.
    """
    raw_dir = settings.raw_dir / "firms_viirs" / version
    raw_dir.mkdir(parents=True, exist_ok=True)

    frames: list[pd.DataFrame] = []
    raw_paths: list[Path] = []
    checksums: list[str] = []

    windows: list[date] = []
    window = date.fromisoformat(start)
    last = date.fromisoformat(end)
    while window <= last:
        windows.append(window)
        window += timedelta(days=WINDOW_DAYS)

    west, south, east, north = bbox

    def fetch_one(day: date) -> Path:
        raw_path = raw_dir / f"area_{day.isoformat()}.csv"
        if not raw_path.exists():
            url = (
                f"{AREA_URL}/{api_key}/{SOURCE}/"
                f"{west:.3f},{south:.3f},{east:.3f},{north:.3f}/"
                f"{WINDOW_DAYS}/{day.isoformat()}"
            )
            raw_path.write_text(get_text(url, secret=api_key), encoding="utf-8")
            time.sleep(0.2)
        return raw_path

    # A decade is ~1,000 windows. Serially that is over an hour; six at a time
    # is a few minutes and still well inside what the API tolerates.
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        raw_paths = list(pool.map(fetch_one, windows))

    # A failure above aborts before the parquet is written, so a truncated
    # window can never be published as a complete one.

    for raw_path in raw_paths:
        checksums.append(_sha(raw_path))
        frames.append(_parse(raw_path.read_text(encoding="utf-8")))

    frame = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if frame.empty:
        raise RuntimeError("FIRMS returned no detections; check the key and the window")

    frame["acq_date"] = pd.to_datetime(frame["acq_date"]).dt.date
    frame = (
        frame.sort_values(["detection_id"])
        .drop_duplicates(subset=["detection_id"])
        .reset_index(drop=True)
    )
    original = len(frame)
    frame = frame[frame["confidence_class"].isin(KEPT_CONFIDENCE)].reset_index(drop=True)
    dropped = original - len(frame)

    processed_dir = settings.processed_dir / "firms_viirs" / version
    processed_dir.mkdir(parents=True, exist_ok=True)
    processed_path = processed_dir / "detections.parquet"
    frame.to_parquet(processed_path, index=False)

    dataset = DatasetRef(
        id="firms_viirs",
        version=version,
        checksum=_combine(checksums),
        source_url="https://firms.modaps.eosdis.nasa.gov/api/",
        licence=LICENCE,
    )
    return FireExtract(
        frame=frame,
        dataset=dataset,
        raw_paths=raw_paths,
        processed_path=processed_path,
        dropped_low_confidence=dropped,
    )


def _parse(text: str) -> pd.DataFrame:
    stripped = text.strip()
    if not stripped:
        return pd.DataFrame()
    reader = csv.DictReader(io.StringIO(stripped))
    rows = []
    for row in reader:
        lat, lon = row.get("latitude"), row.get("longitude")
        if lat in (None, "") or lon in (None, ""):
            continue
        rows.append(
            {
                "detection_id": (
                    f"{row.get('acq_date')}:{row.get('acq_time')}:"
                    f"{float(lat):.4f}:{float(lon):.4f}"
                ),
                "lat": float(lat),
                "lon": float(lon),
                "acq_date": row.get("acq_date"),
                "acq_time": row.get("acq_time"),
                "confidence_class": str(row.get("confidence", "")).lower(),
                "frp": _number(row.get("frp")),
                "daynight": row.get("daynight"),
                "satellite": row.get("satellite"),
                "instrument": row.get("instrument"),
            }
        )
    return pd.DataFrame(rows)


def _number(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def _sha(path: Path) -> str:
    from ..manifest import sha256_file

    return sha256_file(path)


def _combine(checksums: list[str]) -> str:
    from ..manifest import sha256_obj

    return sha256_obj(sorted(checksums))


def write_summary(extract: FireExtract, target: Path) -> None:
    target.write_text(
        json.dumps(
            {
                "detections": len(extract.frame),
                "dropped_low_confidence": extract.dropped_low_confidence,
                "first": str(extract.frame["acq_date"].min()),
                "last": str(extract.frame["acq_date"].max()),
                "dataset": extract.dataset.id,
                "version": extract.dataset.version,
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
