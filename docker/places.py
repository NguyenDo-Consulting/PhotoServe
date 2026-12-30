"""Names the place where a photo was taken, without sending its location to anyone.

places.tsv.gz lists towns and neighborhoods of 500 people or more, each with the name to show.
It was made from GeoNames (geonames.org, CC BY 4.0). Neighborhoods carry their city's name.
"""
import gzip
from functools import lru_cache
from pathlib import Path

import numpy as np

PLACES_FILE = Path(__file__).with_name("places.tsv.gz")
MAX_KM = 50  # Further than this from any town, a name would be misleading


@lru_cache(maxsize=1)
def _load() -> tuple[np.ndarray, list[str]]:
    with gzip.open(PLACES_FILE, "rt", encoding="utf-8") as f:
        rows = [line.rstrip("\n").split("\t") for line in f]
    points = np.radians(np.array([(float(lat), float(lon)) for lat, lon, _ in rows]))
    return points, [name for _, _, name in rows]


@lru_cache(maxsize=16)
def nearest(location: tuple[float, float] | None) -> str:
    """Such as "Brooklyn, New York" or "Paris, France". Empty if unknown."""
    if not location:
        return ""
    try:
        points, names = _load()
    except (OSError, ValueError) as e:
        print(f"[WARN] Could not read the list of places: {e}")
        return ""
    lat, lon = np.radians(location)
    # Haversine distance to every place
    a = (np.sin((points[:, 0] - lat) / 2) ** 2
         + np.cos(lat) * np.cos(points[:, 0]) * np.sin((points[:, 1] - lon) / 2) ** 2)
    i = int(a.argmin())
    return names[i] if 2 * 6371 * np.arcsin(np.sqrt(a[i])) <= MAX_KM else ""
