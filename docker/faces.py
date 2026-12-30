"""Finding faces, to crop photos without cutting people off and to fix washed-out faces."""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)  # It otherwise prints a harmless warning for every photo

MODEL = str(Path(__file__).with_name("face_detection_yunet_2023mar.onnx"))
MIN_SCORE = 0.7
LUMA = np.array([0.299, 0.587, 0.114], dtype=np.float32)  # How bright red, green and blue look
SCAN_SIZES = (640, 1280)  # Close-up faces are found best in the small copy, distant ones in the large
MIN_RELATIVE_SIZE = 0.3   # Faces smaller than this next to the biggest one count as background

# A face normally has some dark tones (eyes, brows, hair). When even its darkest are this
# bright, 0 to 255, it is washed out. The fix gets stronger from the first number to the second.
WASHED_OUT = (110, 125)


def find(img: Image.Image) -> list[tuple[float, float, float, float]]:
    """Boxes (left, top, right, bottom) around the main faces in an upright RGB photo."""
    boxes = []
    for size in SCAN_SIZES:
        small = img.copy()
        small.thumbnail((size, size))
        detector = cv2.FaceDetectorYN.create(MODEL, "", small.size, MIN_SCORE)
        _, rows = detector.detect(np.asarray(small)[:, :, ::-1].copy())  # OpenCV expects BGR
        scale = img.width / small.width
        for x, y, w, h in (rows[:, :4] * scale if rows is not None else ()):
            boxes.append((float(x), float(y), float(x + w), float(y + h)))
    biggest = max((bottom - top for _, top, _, bottom in boxes), default=0)
    return [b for b in boxes if b[3] - b[1] >= biggest * MIN_RELATIVE_SIZE]


def find_or_none(img: Image.Image) -> list[tuple[float, float, float, float]]:
    """Like find(), but a problem with the detector counts as no faces, so the photo is still shown."""
    try:
        return find(img)
    except Exception as e:
        print(f"[WARN] Could not look for faces: {e}")
        return []


def _darkest(pixels: np.ndarray) -> float:
    """How bright the darkest tones are, ignoring the few darkest pixels."""
    return float(np.percentile(pixels @ LUMA, 3))


def fix_washed_out(img: Image.Image, boxes: list[tuple[float, float, float, float]]) -> Image.Image:
    """Bring back contrast and color in washed-out faces. Everything else stays as it is."""
    done = []
    for left, top, right, bottom in boxes:
        x, y, w, h = (left + right) / 2, (top + bottom) / 2, right - left, bottom - top
        if any(l < x < r and t < y < b for l, t, r, b in done):
            continue  # The same face, found at both scan sizes
        done.append((left, top, right, bottom))
        inside = (max(0, int(left)), max(0, int(top)), min(img.width, int(right)), min(img.height, int(bottom)))
        if inside[0] >= inside[2] or inside[1] >= inside[3]:
            continue
        pixels = np.asarray(img.crop(inside), dtype=np.float32).reshape(-1, 3)
        start, full = WASHED_OUT
        strength = min(1.0, (_darkest(pixels) - start) / (full - start))
        if strength <= 0:
            continue

        # Haze lifts the dark tones, often more in blue. Pull each color back down, then
        # set the overall brightness so the face ends up only a little darker than it was.
        haze = np.maximum(np.percentile(pixels, 3, axis=0) - 80, 0)
        clear = lambda p: np.clip((p - haze) / (255 - haze), 0, 1)
        before, after = np.median(pixels @ LUMA) / 255, np.median(clear(pixels) @ LUMA)
        gamma = np.log(np.clip(before * 0.85, 0.01, 0.99)) / np.log(np.clip(after, 0.01, 0.99))
        gamma = np.clip(gamma, 0.5, 2)  # So a nearly white face doesn't turn harsh

        # Blend it in with a soft oval around the head
        area = (max(0, int(left - w)), max(0, int(top - h)), min(img.width, int(right + w)), min(img.height, int(bottom + h)))
        part = img.crop(area)
        mask = Image.new("L", part.size)
        ImageDraw.Draw(mask).ellipse((left - 0.1 * w - area[0], top - 0.25 * h - area[1],
                                      right + 0.1 * w - area[0], bottom + 0.1 * h - area[1]), fill=round(255 * strength))
        mask = mask.filter(ImageFilter.GaussianBlur(w * 0.12))
        fixed = clear(np.asarray(part, dtype=np.float32)) ** gamma * 255
        img = img.copy()
        img.paste(Image.fromarray(fixed.astype(np.uint8)), area[:2], mask)
        print(f"[IMG] Fixed a washed-out face (strength {strength:.0%})")
    return img


def _place(ranges: list[tuple[float, float]], margins: tuple[float, float], window: float, length: int) -> float | None:
    """Where the crop starts along one side, as near the center as the faces allow. None if they don't fit."""
    for m in (margins, (0, 0)):  # Leave some room around the faces if possible
        low = max(0, min(a - (b - a) * m[0] for a, b in ranges))
        high = min(length, max(b + (b - a) * m[1] for a, b in ranges))
        if high - low <= window:
            start = min(max((length - window) / 2, high - window), low)
            return max(min(start, length - window), 0)  # Never outside the photo, even by a rounding error
    return None


def fit(img: Image.Image, size: tuple[int, int], boxes: list[tuple[float, float, float, float]]) -> Image.Image:
    """Crop a photo to fill size, keeping faces in. If they can't all fit, show all of it with white bars."""
    if not boxes:
        return ImageOps.fit(img, size, method=Image.Resampling.LANCZOS)

    scale = min(img.width / size[0], img.height / size[1])
    width, height = size[0] * scale, size[1] * scale
    left = _place([(b[0], b[2]) for b in boxes], (0.25, 0.25), width, img.width)
    top = _place([(b[1], b[3]) for b in boxes], (0.4, 0.2), height, img.height)
    if left is None or top is None:
        print("[IMG] The faces don't all fit in the crop, showing the whole photo")
        return ImageOps.pad(img, size, method=Image.Resampling.LANCZOS, color=(255, 255, 255))
    return img.resize(size, Image.Resampling.LANCZOS, box=(
        left, top, min(left + width, img.width), min(top + height, img.height)))
