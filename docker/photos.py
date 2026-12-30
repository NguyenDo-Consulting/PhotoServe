"""Picking photos from the NAS and conversion between photos and the frame's .bin format."""
import io
import time

import numpy as np
from PIL import Image, ImageEnhance, ImageOps

import config
import faces
import likes
import nas

BIN_SIZE = 3840000  # 1600 x 1200 pixels, 2 bytes each
INDEX_TTL_SEC = 21600
VALID_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")

# Colours used to pick the closest ink when converting a photo.
SPECTRA6_PALETTE = [
    235, 232, 224,  # 0: Unused -> remap to 2 (White)
    25, 25, 25,     # 1: Black
    235, 232, 224,  # 2: White
    228, 195, 35,   # 3: Yellow
    185, 42, 36,    # 4: Red
    235, 232, 224,  # 5: Unused -> remap to 2 (White)
    32, 68, 145,    # 6: Blue
    34, 112, 62,    # 7: Green
] + [235, 232, 224] * 248

# Colours used to draw the dashboard preview.
PREVIEW_COLORS = np.array([
    [245, 245, 240],
    [25, 25, 25],
    [245, 245, 240],
    [235, 205, 45],
    [195, 50, 45],
    [245, 245, 240],
    [40, 80, 165],
    [45, 130, 75],
], dtype=np.uint8)

_cached_files: list[str] = []
_cached_for: nas.NasSettings | None = None  # The NAS settings that list came from
_last_index_time = 0.0


def index_photos(conn, settings: nas.NasSettings) -> list[str]:
    found = []
    skip = {name.casefold() for name in settings.skip}
    stack = list(settings.folders)
    while stack:
        current_dir = stack.pop()
        try:
            entries = conn.list(current_dir)
        except Exception as e:
            print(f"[WARN] Could not list NAS folder '{current_dir}': {e}")
            continue
        for name, is_folder in entries:
            if name.startswith(".") or name.casefold() in skip:
                continue
            full_path = f"{current_dir.rstrip('/')}/{name}"
            if is_folder:
                stack.append(full_path)
            elif name.lower().endswith(VALID_EXTS):
                found.append(full_path)
    print(f"[NAS] Indexed {len(found)} photos across {', '.join(settings.folders)}")
    return found


def read_location(img: Image.Image) -> tuple[float, float] | None:
    """Latitude and longitude from the photo's EXIF data, or None if it has none."""
    try:
        gps = img.getexif().get_ifd(0x8825)  # The GPS section: 1-2 are latitude, 3-4 longitude
        lat, lon = (float(d) + float(m) / 60 + float(s) / 3600 for d, m, s in (gps[2], gps[4]))
        lat = -lat if gps[1].upper().startswith("S") else lat
        lon = -lon if gps[3].upper().startswith("W") else lon
    except Exception:  # Missing or damaged GPS data shouldn't stop the photo from being used
        return None
    # Some cameras write 0, 0 when they have no GPS fix. The range check also rejects NaN.
    if (lat, lon) == (0, 0) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return round(lat, 6), round(lon, 6)


def _read_photo(conn, path: str) -> tuple[Image.Image, tuple[float, float] | None]:
    """The photo turned upright, and where it was taken."""
    original = Image.open(io.BytesIO(conn.read(path)))
    location = read_location(original)
    return ImageOps.exif_transpose(original).convert("RGB"), location


def convert_again(paths: list[str]) -> dict[str, tuple[str, bytes, tuple[float, float] | None]]:
    """Convert particular photos, by NAS path. Leaves out any that can't be read. Raises if the NAS can't be reached."""
    converted = {}
    conn = nas.connect()
    try:
        for path in paths:
            try:
                img, location = _read_photo(conn, path)
                converted[path] = (path, image_to_bin(img), location)
            except Exception as e:
                print(f"[WARN] Could not reload {path}: {e}")
    finally:
        conn.close()
    return converted


def pick_random_photo() -> tuple[str, bytes, tuple[float, float] | None] | None:
    """Pick a random photo and convert it. Returns (NAS path, .bin data, location), or None on failure."""
    global _cached_files, _cached_for, _last_index_time
    settings = nas.get()
    try:
        conn = nas.connect(settings)
    except Exception as e:
        print(f"[ERR] Could not connect to the NAS: {e}")
        return None

    try:
        if not _cached_files or _cached_for != settings or time.time() - _last_index_time > INDEX_TTL_SEC:
            _cached_files = index_photos(conn, settings)
            _cached_for = settings
            _last_index_time = time.time()

        if not _cached_files:
            print("[WARN] No matching images found on the NAS.")
            return None

        chosen = likes.choose(_cached_files)
        print(f"[IMG] Fetching from the NAS: {chosen}")
        img, location = _read_photo(conn, chosen)
    except Exception as e:
        print(f"[ERR] Failed fetching image from the NAS: {e}")
        return None
    finally:
        conn.close()

    return chosen, image_to_bin(img), location


def fetch_original(path: str) -> bytes:
    conn = nas.connect()
    try:
        return conn.read(path)
    finally:
        conn.close()


def image_to_bin(img: Image.Image) -> bytes:
    boxes = faces.find_or_none(img)
    img = faces.fix_washed_out(img, boxes)
    if config.PORTRAIT_MODE:
        img = faces.fit(img, (1200, 1600), boxes)
        img = img.rotate(90, expand=True)
    elif img.height > img.width:
        img = ImageOps.pad(img, (1600, 1200), method=Image.Resampling.LANCZOS, color=(255, 255, 255))
    else:
        img = faces.fit(img, (1600, 1200), boxes)

    img = ImageOps.mirror(img)

    if config.GAMMA != 1.0:
        lut = [int(((i / 255.0) ** config.GAMMA) * 255) for i in range(256)] * 3
        img = img.point(lut)
    if config.CONTRAST_BOOST != 1.0:
        img = ImageEnhance.Contrast(img).enhance(config.CONTRAST_BOOST)
    if config.COLOR_BOOST != 1.0:
        img = ImageEnhance.Color(img).enhance(config.COLOR_BOOST)

    pal_img = Image.new("P", (1, 1))
    pal_img.putpalette(SPECTRA6_PALETTE)
    quantized = img.quantize(palette=pal_img, dither=Image.Dither.FLOYDSTEINBERG)

    arr = np.asarray(quantized, dtype="<u2").copy()
    arr[(arr == 0) | (arr == 5)] = 2

    raw = arr.tobytes()
    assert len(raw) == BIN_SIZE
    return raw


def bin_to_jpeg(raw: bytes) -> bytes:
    """Render .bin data roughly as it looks on the frame."""
    arr = np.frombuffer(raw, dtype="<u2").reshape((1200, 1600))
    img = ImageOps.mirror(Image.fromarray(PREVIEW_COLORS[np.clip(arr, 0, 7)]))
    if config.PORTRAIT_MODE:
        img = img.rotate(-90, expand=True)
    img.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()
