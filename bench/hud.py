"""Decode explicit runner-state panels using synthetic word shapes, no learned OCR."""

import math
from functools import cache

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .visual_rules import Uncertain


def shape(mask):
    x, y, w, h = cv.boundingRect(mask)
    if not w or not h:
        raise Uncertain("Empty text region")
    reduced = cv.resize(
        mask[y : y + h, x : x + w].astype("float32"), (64, 16), interpolation=cv.INTER_AREA
    )
    reduced -= reduced.mean()
    return w / h, reduced.ravel() / (np.linalg.norm(reduced) + 1e-9)


@cache
def dictionary(words):
    font = ImageFont.load_default(size=36)
    entries = []
    for word in words:
        for text in (word, word.upper()):
            im = Image.new("L", (490, 75))
            ImageDraw.Draw(im).text((8, 0), text, font=font, fill=255, stroke_width=1)
            ratio, vec = shape(np.array(im))
            entries.append((word, ratio, vec))
    return entries


def read_word(mask, words):
    ratio, vec = shape(mask)
    scores = {w: -1 for w in words}
    for word, r, ref in dictionary(words):
        scores[word] = max(
            scores[word], round(float(ref @ vec) - abs(math.log(ratio / r)) * 0.65, 3)
        )
    return sorted(((v, k) for k, v in scores.items()), reverse=True)


def headers(gray, labels):
    mask = (gray > 108).astype("uint8")
    group = cv.dilate(mask, np.ones((2, 9), np.uint8))
    boxes = cv.findContours(group, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0]
    for box in boxes:
        x, y, w, h = cv.boundingRect(box)
        if 30 <= w <= 205 and 9 <= h <= 23 and 2.5 < w / h < 13:
            sub = mask[y : y + h, x : x + w]
            yield (x, y, w, h), read_word(sub, labels)


def layout(a, rule):
    labels = tuple(rule["headers"])
    widths = dict(zip(labels, rule["widths"]))
    frame_w, frame_h = rule["frame_size"]
    hdr = {}
    for box, tags in headers(a, labels):
        confidence, key = tags[0]
        if confidence > 0.31:
            if key in hdr:
                raise Uncertain("Ambiguous panel headings")
            hdr[key] = box
    if set(hdr) != set(labels):
        raise Uncertain("Missing lane, surface or action panel")
    regions = {}
    for key, (x, y, w, h) in hdr.items():
        u, v = x - 3, y + 18
        width = widths[key]
        if key == labels[2] and abs(hdr[labels[1]][1] - y) < 10 and x + width > frame_w:
            u = x + w - width + 3
        regions[key] = (
            max(0, u),
            v,
            min(u + width, frame_w),
            min(y + (90 if key == labels[0] and y < 600 else 64), frame_h),
        )
    return regions


def read_panel(a, regions, rule):
    options_by_panel = (
        tuple(rule["lane_names"]),
        tuple(rule["surface_names"]),
        tuple(rule["actions"]),
    )
    for key, options in zip(rule["headers"], options_by_panel):
        x, y, u, v = regions[key]
        crop = a[y:v, x:u]
        mask = (crop > 115).astype("uint8")
        if key == rule["headers"][0]:
            boxes = cv.connectedComponentsWithStats(mask)[2][1:]
            bars = [
                (x0, y0, w, h)
                for x0, y0, w, h, n in boxes
                if w >= 65 and h >= 28 and n > 0.65 * w * h
            ]
            if len(bars) == 1:
                x0, y0, w, h = bars[0]
                mask = 1 - mask[y0 + 5 : y0 + h - 5, x0 + 6 : x0 + w - 6]
        yield key, read_word(mask, options)


def extract_run(path, rule):
    airborne = set(rule["airborne"])
    x1, y1, x2, y2 = rule["scene"]
    cap = cv.VideoCapture(str(path))
    trace = []
    try:
        fps = cap.get(cv.CAP_PROP_FPS)
        count = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        if not 5 <= fps <= 120 or not 1 <= count <= rule["max_frames"]:
            raise Uncertain("Unknown or unsupported frame rate or count")
        duration = count / fps
        if abs(duration - rule["duration"]) > rule["slack"] + 1e-8:
            return {"duration": duration, "states": []}
        if (cap.get(cv.CAP_PROP_FRAME_WIDTH), cap.get(cv.CAP_PROP_FRAME_HEIGHT)) != tuple(
            rule["frame_size"]
        ):
            raise Uncertain("Unsupported panel resolution")
        regions = None
        previous = None
        motion = []
        for n in range(count):
            ok, frame = cap.read()
            if not ok:
                raise Uncertain("Video frame missing")
            if n / fps < rule["lead_in"]:
                continue
            timestamp = cap.get(cv.CAP_PROP_POS_MSEC) / 1000
            if abs(timestamp - n / fps) > 0.51 / fps:
                raise Uncertain("Variable or inconsistent frame timing")
            a = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
            if n % max(1, round(fps)) == 0:
                scene = cv.resize(a[y1:y2, x1:x2], (64, 64), interpolation=cv.INTER_AREA)
                if previous is not None:
                    motion.append(cv.absdiff(scene, previous).mean())
                previous = scene
            if regions is None:
                regions = layout(a, rule)
            fields = []
            for key, options in read_panel(a, regions, rule):
                quality, name = options[0]
                # Only the distinction between in-flight and grounded matters
                # for the action field. Run vs roll can be hard to separate.
                other = max(
                    v
                    for v, k in options[1:]
                    if key != rule["headers"][2] or (k in airborne) != (name in airborne)
                )
                if quality < 0.22 or quality - other < 0.055:
                    raise Uncertain(f"Ambiguous {key} at {timestamp:.2f} s")
                fields.append(name)
            lane, surface, action = fields
            trace.append(
                (timestamp, rule["lane_names"][lane], rule["surface_names"][surface], action)
            )
    finally:
        cap.release()
    if not motion or np.median(motion) < 2:
        raise Uncertain("No clear moving scene behind the state panel")
    if not trace:
        raise Uncertain("No readable frames")
    states = []
    transitions = []
    open_end = []
    for second in range(rule["start_second"], rule["start_second"] + len(rule["states"])):
        i = min(range(len(trace)), key=lambda j: abs(trace[j][0] - second))
        timestamp, lane, surface, action = trace[i]
        if abs(timestamp - second) > 0.51 / fps:
            raise Uncertain("No frame near requested second")
        if action in airborne:
            start = end = i
            while start and trace[start][3] in airborne:
                start -= 1
            while end < len(trace) - 1 and trace[end][3] in airborne:
                end += 1
            if trace[start][3] in airborne:
                raise Uncertain("Incomplete take-off")
            if trace[end][3] in airborne:
                # Consecutive jumps can leave the action label on until EOF.
                # Accept only an unbroken ground indication for the configured interval.
                if trace[end][0] - timestamp < rule["stable_tail"] or any(
                    row[2] != rule["stable"] for row in trace[i:]
                ):
                    raise Uncertain("Incomplete flight")
                open_end.append(second)
            # The display can show the gap mid-flight. For elevated departures,
            # use the first grounded frame to resolve the landing.
            if trace[start][2] == rule["elevated"] and surface != trace[end][2]:
                transitions.append(
                    {
                        "second": second,
                        "below": surface,
                        "landed": trace[end][2],
                        "landing_time": round(trace[end][0], 3),
                    }
                )
                surface = trace[end][2]
        states.append(lane + surface)
    return {
        "duration": duration,
        "states": states,
        "transitions": transitions,
        "stable_ground_tail": open_end,
    }
