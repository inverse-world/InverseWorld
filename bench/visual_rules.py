"""Extract geometric features from submitted annotations independently of target labels."""

import math
from functools import lru_cache

import cv2 as cv
import numpy as np


class Uncertain(ValueError):
    """The file or its presentation is not supported by this extractor."""


@lru_cache(maxsize=6)
def last_frame(source):
    cap = cv.VideoCapture(str(source))
    try:
        n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        if not 1 <= n <= 5000 or not cap.set(cv.CAP_PROP_POS_FRAMES, n - 1):
            raise Uncertain("Cannot seek to the last input frame")
        frame = cap.read()[1]
        if frame is None or frame.shape != (1280, 720, 3):
            raise Uncertain("Missing 720x1280 source frame")
        return frame
    finally:
        cap.release()


def strokes(image, source):
    diff = cv.absdiff(image, source).max(axis=2)
    if (diff > 40).mean() > 0.055 or diff.mean() > 18:
        raise Uncertain("Background does not match the last input frame")
    # Find the dominant chromatic ink among changed pixels. Ignore shadow and outline.
    h, s, v = cv.split(cv.cvtColor(image, cv.COLOR_BGR2HSV))
    ink = (diff > 60) & (s > 125) & (v > 145)
    if ink.sum() < 200:
        raise Uncertain("No distinct annotation colour")
    peak = np.argmax(np.bincount(h[ink], minlength=180))
    distance = np.abs(h.astype(int) - peak)
    mask = (diff > 32) & (s > 90) & (v > 115) & (np.minimum(distance, 180 - distance) < 10)
    if (ink & ~mask).sum() > max(100, ink.sum() * 0.12):
        raise Uncertain("Several annotation colours")
    return cv.morphologyEx(mask.astype("uint8"), cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))


def ring(mask):
    # Detect the inner boundary independently of the reference landing point.
    candidates = []
    contours, _ = cv.findContours(mask, cv.RETR_LIST, cv.CHAIN_APPROX_NONE)
    for contour in contours:
        area = cv.contourArea(contour, oriented=True)
        if 250 < area < 12000:
            (x, y), radius = cv.minEnclosingCircle(contour)
            # The line may cross into the circle. Allow a notch, but not a thin loop.
            if area / (math.pi * radius**2) > 0.75:
                candidates.append((x, y, radius))
    if len(candidates) != 1:
        raise Uncertain("Missing or ambiguous landing circle")
    x, y, r = candidates[0]
    yy, xx = np.nonzero(mask)
    for i in range(5):
        d = np.hypot(xx - x, yy - y)
        keep = abs(d - r) < (7 if i == 0 else 4)
        px, py = xx[keep], yy[keep]
        a = np.column_stack((2 * px, 2 * py, np.ones(len(px))))
        x, y, k = np.linalg.lstsq(a, px * px + py * py, rcond=None)[0]
        r = math.sqrt(k + x * x + y * y)
    angles = np.arctan2(yy[keep] - y, xx[keep] - x)
    if (np.histogram(angles, bins=24, range=(-math.pi, math.pi))[0] < 2).any():
        raise Uncertain("Incomplete circle")
    return x, y, r


@lru_cache(maxsize=1)
def templates():
    # Probe open and filled arrowheads.
    kernels = []
    # Probe shoulders of a V on each side, plus a central shaft. Subtract
    # surrounding ink so a wide stroke alone cannot determine the direction.
    for scale in (14, 18, 23, 28):
        rad = scale
        v, u = np.mgrid[-rad : rad + 1, -rad : rad + 1] / scale
        for angle in range(-40, 41, 10):
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            x, y = u * c - v * s, v * c + u * s
            half = (0.5 - y) * 0.5
            stem = (abs(x) <= 0.09) & (y > -0.91) & (y < 0.4)
            shoulder = (y > -0.53) & (y < -0.04) & (abs(abs(x) - half) < 0.1)
            for sign in (1, -1):
                signals = []
                outside = (
                    (abs(x) > 0.25)
                    & (abs(x) < 0.65)
                    & (y > -0.4)
                    & (y < 0.8)
                    & (abs(x) > half + 0.17)
                )
                for region in (stem, shoulder & (x > 0), shoulder & (x < 0), outside):
                    a = region.astype("float32") / region.sum()
                    if sign == -1:
                        a = np.flip(a)
                    signals.append(np.ascontiguousarray(a, dtype="float32"))
                kernels.append((sign, signals))
    return kernels


def arrow(path):
    x, y, w, h = cv.boundingRect(path)
    roi = np.pad(path[y : y + h, x : x + w], 32).astype("float32")
    maxima = {1: np.zeros(roi.shape, np.float32), -1: np.zeros(roi.shape, np.float32)}
    for sign, signals in templates():
        stem, left, right, outside = [cv.matchTemplate(roi, k, cv.TM_CCORR) for k in signals]
        rad = len(signals[0]) // 2
        sim = 0.7 * np.minimum(left, right) + 0.3 * stem - 1.6 * outside
        view = maxima[sign][rad:-rad, rad:-rad]
        np.maximum(view, sim, out=view)
    ranked = sorted(
        [(cv.minMaxLoc(m)[1], sign, cv.minMaxLoc(m)[3]) for sign, m in maxima.items()], reverse=True
    )
    best, sign, (u, v) = ranked[0]
    if best < 0.84 or best - ranked[1][0] < 0.05:
        raise Uncertain("Cannot distinguish a single arrow direction")
    for m in maxima.values():
        cv.circle(m, (u, v), 32, 0, -1)
        if m.max() > 0.84:
            raise Uncertain("Possible extra arrow")
    return sign, (x + u - 32, y + v - 32), round(best, 3)


def extract_ball(path, source, origin):
    with path.open("rb") as f:
        header = f.read(24)
    if (
        not header.startswith(b"\x89PNG\r\n\x1a\n")
        or int.from_bytes(header[16:20], "big") != 720
        or int.from_bytes(header[20:24], "big") != 1280
    ):
        raise Uncertain("Expected a 720x1280 annotated PNG")
    image = cv.imread(str(path))
    if image is None or image.shape != (1280, 720, 3):
        raise Uncertain("Undecodable annotation")
    mask = strokes(image, last_frame(source))
    x, y, r = ring(mask)
    cv.circle(mask, (round(x), round(y)), int(r + 4), 0, -1)
    # Bridge the small gap sometimes left between an arrowhead and its shaft.
    thick = cv.dilate(mask, np.ones((8, 8), np.uint8))
    n, cc, stats, _ = cv.connectedComponentsWithStats(thick)
    if n < 2 or np.sum(stats[1:, 4] > 250) != 1:
        raise Uncertain("No single continuous trajectory")
    path = mask * (cc == 1 + np.argmax(stats[1:, 4]))
    yy, xx = np.nonzero(path)
    ox, oy = origin
    start = float(np.min(np.hypot(xx - ox, yy - oy)))
    if start > 16 or np.min(np.hypot(xx - x, yy - y)) > r + 22:
        raise Uncertain("Trajectory endpoints unclear")
    # Shape is determined from the turning point and displacement in the
    # image plane, independently of the distance to the target.
    top = int(yy.min())
    apex = float(np.median(xx[yy <= top + 3]))
    rise = oy - top
    features = {
        "apex_dx": apex - ox,
        "min_dx": float(xx.min()) - ox,
        "end_from_min": x - float(xx.min()),
        "dy": y - oy,
        "rise": rise,
        "end_from_top": y - top,
        "dx": x - ox,
    }
    direction, position, quality = arrow(path)
    return {
        "center": [float(x), float(y)],
        "radius": round(r, 2),
        "origin_error": round(start, 1),
        "apex": [apex, top],
        "features": features,
        "arrow_sign": direction,
        "arrow_xy": position,
        "arrow_confidence": quality,
    }
