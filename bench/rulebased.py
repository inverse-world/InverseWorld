"""Offline rules-3 algorithms. Reference values and grading policy are loaded separately."""

from __future__ import annotations

import json
import math
import re
import unicodedata as ud
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from itertools import product
from statistics import mean
from typing import NamedTuple

from .score import unique_fields


class Result(NamedTuple):
    score: float | None
    detail: str
    review: str = ""


def obj(text):
    fence = re.fullmatch(r"`{3}(?:json)?\s*(.*?)\s*`{3}", text.strip(), re.DOTALL | re.IGNORECASE)

    def invalid(_):
        raise ValueError()

    try:
        data = json.loads(
            fence[1] if fence else text, object_pairs_hook=unique_fields, parse_constant=invalid
        )
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def distance(a, b):
    if a == b:
        return 0
    try:
        from rapidfuzz.distance import Levenshtein

        return Levenshtein.distance(a, b)
    except ImportError:
        pass
    while a and b and a[-1] == b[-1]:
        a, b = a[:-1], b[:-1]
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row = row, [i]
        for j, y in enumerate(b, 1):
            row.append(min(row[-1] + 1, prev[j] + 1, prev[j - 1] + (x != y)))
    return row[-1]


def punct(c):
    return ud.category(c).startswith("P")


def edits(ref, last, rule):
    mode = rule["mode"]
    if re.search(r"\s+\|\s+|\s+OR\s+|(?:alternative|option)\s*2\s*[:.]", last):
        return Result(None, "需确认是否并列提交多个版本。", "检查多候选，确认多答给零分。")
    if mode == "handwriting":
        words = "".join(c for c in last if not punct(c)).split()
        d = distance(ref.split(), [rule["equivalents"].get(x, x) for x in words])
        p = sum(map(punct, last))
        cw, cp = rule["costs"]
        scale = rule["scale"]
        return Result(max(0, scale - cw * d - cp * p) / scale, f"词编辑距离 {d}，标点 {p} 个。")

    def clean(s):
        if mode == "document":
            return " ".join(s.lower().split())
        if mode == "compact":
            return "".join(c for c in s if not c.isspace() and not punct(c))
        if mode == "words":
            s = " ".join("".join(c for c in s.lower() if not punct(c)).split())
            for pattern, replacement in rule["replacements"]:
                s = re.sub(pattern, replacement, s)
            return s.split()
        return s

    a, b = clean(ref), clean(last)
    n = max(len(a), len(b)) if mode == "document" else len(a)
    d = distance(a, b)
    if (
        mode == "document"
        and d
        and len(a.split()) > 1
        and not set(a.split()).intersection(b.split())
    ):
        return Result(0, "与原文无共同词，检查是否无关。", "检查无关内容或题面复述。")
    return Result(max(0, n - d) / n, f"编辑距离 {d}，分母 {n}，按未舍入值计分。")


def match_weights(cost):
    """Rectangular Hungarian assignment. Each row has one column, columns >= rows."""
    n, m = len(cost), len(cost[0])
    u, v = [0] * (n + 1), [0] * (m + 1)
    p, way = [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0], j = i, 0
        best, used = [math.inf] * (m + 1), set()
        while p[j]:
            used.add(j)
            row = p[j]
            delta = math.inf
            for k in range(1, m + 1):
                if k in used:
                    continue
                gap = cost[row - 1][k - 1] - u[row] - v[k]
                if gap < best[k]:
                    best[k], way[k] = gap, j
                if best[k] < delta:
                    delta, nxt = best[k], k
            for k in range(m + 1):
                if k in used:
                    u[p[k]] += delta
                    v[k] -= delta
                else:
                    best[k] -= delta
            j = nxt
        while j:
            p[j], j = p[way[j]], way[j]
    return -sum(cost[i - 1][j - 1] for j, i in enumerate(p[1:], 1) if i)


def fold(ref, last, rule):
    gt, pred = json.loads(ref), obj(last)
    a, b = gt["creases"], pred.get("creases")
    if not isinstance(b, list):
        return Result(0, "缺少折痕数组或 JSON 格式错误。")

    def point(p):
        return (
            isinstance(p, list)
            and len(p) == 2
            and all(type(z) in (int, float) and abs(z) < math.inf for z in p)
        )

    if any(
        not isinstance(x, dict)
        or not point(x.get("u"))
        or not point(x.get("v"))
        or x.get("mv") not in ("M", "V")
        for x in b
    ):
        return Result(None, "存在不完整的线段。", "确认无效端点或山谷标签的处理。")
    n, m = len(a), len(b)

    def near(x, y):
        return all(
            abs(Decimal(str(i)) - Decimal(str(j))) <= Decimal(str(rule["tolerance"]))
            for i, j in zip(x, y)
        )

    def same(x, y):
        return any(near(x["u"], y[k]) and near(x["v"], y[l]) for k, l in (("u", "v"), ("v", "u")))

    matrix = [[same(x, y) for y in b] for x in a]
    base = n + 1
    best = 0
    for selection in product(*[((), g) for g in rule["flip_groups"]]):
        flip = {i for g in selection for i in g}
        # One extra geometric hit outweighs every possible tie-break on labels.
        cost = [
            [
                -(base + int((a[i]["mv"] == b[j]["mv"]) != (i + 1 in flip))) if ok else 0
                for j, ok in enumerate(row)
            ]
            + [0] * max(0, n - m)
            for i, row in enumerate(matrix)
        ]
        best = max(best, match_weights(cost))
    k, mv = divmod(best, base)
    faces = type(pred.get("num_faces")) is int and pred["num_faces"] == gt["num_faces"]
    face_w, geom_w, label_w = rule["weights"]
    return Result(
        (face_w * faces * (n + m) + geom_w * k + label_w * mv) / (rule["scale"] * (n + m)),
        f"面片数{'正确' if faces else '错误'}，几何 {k}/{n}，山谷 {mv}/{n}，提交 {m} 条。",
    )


def gestures(ref, last, rule):
    def parse(s):
        m = re.fullmatch(r"([0-9]+)\.([0-9]{2}),([UDLR])", s)
        return (int(m[1]) * 100 + int(m[2]), m[3]) if m and len(m[1]) < 12 else None

    a, b = list(map(parse, ref.split("。")[0].split())), list(map(parse, last.split()))
    dp = [0] * (len(b) + 1)
    for time, direction in a:
        row = [0]
        for j, item in enumerate(b, 1):
            ok = bool(item and item[1] == direction and abs(item[0] - time) <= rule["centiseconds"])
            row.append(max(row[-1], dp[j], dp[j - 1] + int(ok)))
        dp = row
    return Result(
        dp[-1] / max(len(a), len(b)),
        f"按时间配对 {dp[-1]} 次，参考 {len(a)} 次，提交 {len(b)} 次。",
    )


def score_json(raw, last, ref, rule):
    kind = rule["type"]
    data = obj(last if kind == "calculator" else raw)
    if not data:
        return Result(0, "JSON 为空、无效或存在重复键。")
    if kind == "fields":
        total = hits = 0
        names = []
        for k, (v, w, ignore) in rule["fields"].items():
            item = data.get(k)
            total += w
            if type(item) is type(v) and (item.casefold() == v.casefold() if ignore else item == v):
                hits += w
                names.append(k)
        return Result(hits / total, "正确字段为 " + (", ".join(names) or "无"))
    if kind == "calculator":
        keys, target = data.get("keys"), rule["keys"]
        d = (
            distance(target, keys)
            if isinstance(keys, list) and all(isinstance(x, str) for x in keys)
            else len(target)
        )
        exact = data.get("expression") == rule["expression"]
        w1, w2 = rule["weights"]
        return Result(
            (w1 * max(0, len(target) - d) / len(target) + w2 * exact) / (w1 + w2),
            f"按键编辑距离 {d}，最终算式{'正确' if exact else '错误'}。",
        )
    if kind == "sequence":
        seq = data.get("score_sequence")
        if not isinstance(seq, list) or not seq:
            return Result(0, "未给出非空比分数组。")
        if seq[0] == rule["initial"]:
            seq = seq[1:]
        target = ref.split(",")[1:]
        hits = sum(x == y for x, y in zip(seq, target))
        n = max(len(seq), len(target))
        return Result(hits / n, f"排除开局后命中 {hits}/{n}，提交 {len(seq)} 个比分。")
    hits = errors = 0
    seen = set()
    points = data.get("qualifying_points")
    for p in points if isinstance(points, list) else []:
        number = p.get("point_number") if isinstance(p, dict) else None
        if type(number) is not int or number in seen or str(number) not in rule["targets"]:
            errors += 1
            continue
        seen.add(number)
        hits += p.get("ending_type") == rule["targets"][str(number)]
    final = data.get("final_score") == rule["final_score"]
    wf, wh, we = rule["weights"]
    return Result(
        max(0, wf * final + wh * hits + we * errors) / rule["scale"],
        f"终局比分{'正确' if final else '错误'}，成对命中 {hits} 项，误报 {errors} 项。",
    )


def route(ref, predicted):
    counts = Counter(ref)
    hits = Counter(a for a, b in zip(ref, predicted) if a == b)
    return mean(hits[k] / n for k, n in counts.items())


def score(raw, label, rule, evidence=None):
    kind = rule["type"]
    ref = label["answer"].strip()
    raw = raw.strip()
    last = raw.splitlines()[-1].strip() if raw else ""
    if rule.get("parser"):
        from .answer_rules import Defer, parse

        try:
            value, parts = parse(raw, rule, route)
        except Defer as exc:
            return Result(None, str(exc), rule.get("reason") or rule.get("fallback") or str(exc))
        return Result(value, rule["parser"] + ": " + json.dumps(parts, ensure_ascii=False))
    if not last:
        return Result(0, "空答。")
    if kind == "edit":
        if last == label.get("prompt"):
            return Result(0, "复述题目。")
        return edits(ref, last, rule)
    if kind == "fold":
        return fold(ref, last, rule)
    if kind == "gestures":
        return gestures(ref, last, rule)
    if kind in ("fields", "calculator", "events", "sequence"):
        return score_json(raw, last, ref, rule)
    if kind == "expression":
        m = re.fullmatch(
            r"([0-9]+)([+*/-])([0-9]+)", re.sub("[xX×]", "*", re.sub(r"\s+", "", last))
        )
        if not m:
            return Result(0, "没有唯一算式。")
        ok = [a == b for a, b in zip(m.groups(), rule["tokens"])]
        weights = rule["weights"]
        return Result(
            sum(w for w, match in zip(weights, ok) if match) / sum(weights),
            "左数、运算符、右数依次为 " + "、".join("对" if v else "错" for v in ok),
        )
    if kind == "temperature":
        fields = [s.strip() for s in last.split(",")]
        expected = ref.split(",")
        if len(fields) > len(expected):
            return Result(0, "Too many values.")
        fields += [""] * (len(expected) - len(fields))
        ok = [
            fields[j] == expected[j]
            and bool(re.fullmatch(r"-?[0-9]{1,6}", fields[j + 1]))
            and abs(int(fields[j + 1]) - int(expected[j + 1])) <= rule["tolerance"]
            for j in range(0, len(expected), 2)
        ]
        return Result(sum(ok) / len(ok), f"Correct value pairs: {sum(ok)}/{len(ok)}.")
    if kind == "integer":
        if not re.fullmatch(r"[+-]?[0-9]{1,12}", last):
            return Result(0, "最终答案不是单个整数。")
        d = abs(int(last) - int(ref.rstrip("度")))
        return Result(int(d <= rule["tolerance"]), f"偏差 {d}，允许偏差 {rule['tolerance']}。")
    if kind == "distance":
        m = re.fullmatch(r"([+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+))\s*([a-z米英尺]*)", last.lower())
        if not m:
            return Result(0, "无法提取唯一数值。")
        scale = {
            "": 1,
            "m": 1,
            "meter": 1,
            "meters": 1,
            "metre": 1,
            "metres": 1,
            "米": 1,
            "ft": 0.3048,
            "feet": 0.3048,
            "英尺": 0.3048,
            "cm": 0.01,
            "mm": 0.001,
            "km": 1000,
            "yd": 0.9144,
        }
        if m[2] not in scale:
            return Result(None, "单位待换算。", "核对长度单位。")
        d = abs(Decimal(m[1]) * Decimal(str(scale[m[2]])) - Decimal(ref.rstrip("m")))
        return Result(int(d <= Decimal(str(rule["tolerance"]))), f"换算后误差 {d} 米。")
    if kind in ("literal", "keypress"):
        value = re.sub(r"[\s,\-]", "", last) if kind == "keypress" else last
        return Result(int(value == ref), "与标答完全一致。" if value == ref else "与标答不符。")
    if kind == "alias":

        def norm(x):
            x = x.casefold().strip("《》‘’“”'\" ")
            if rule.get("hyphen"):
                x = x.replace("-", "")
            return "".join(x.split())

        if norm(last) in {norm(x) for x in rule["choices"]}:
            return Result(1, "完整名称匹配。")
        if rule.get("fallback") and last != "?":
            return Result(
                (evidence or {}).get("suggested"),
                (evidence or {}).get("note", "需要核对非标准表述。"),
                rule["fallback"],
            )
        return Result(0, "未命中认可名称。")
    if kind == "song":
        title = last.strip("《》‘’“”'\" ").casefold()
        if title == ref.casefold():
            return Result(1, "曲名一致。")
        prefix = rule["lyric_prefix"]
        lyrics = any(
            x.startswith(prefix) and x[len(prefix) :].strip() for x in raw.splitlines()[-2:-1]
        )
        if lyrics or (title != "?" and distance(title, ref.casefold()) == rule["near"]):
            return Result(None, "曲名未完全命中。", "确认是否有唯一可判定的近似曲名或有效歌词。")
        return Result(0, "未命中曲名且没有可评分的歌词。")
    if kind == "music":

        def key(t):
            return "".join(
                c
                for c in ud.normalize("NFD", t.lower())
                if not (punct(c) or c.isspace() or c == "\u0304")
            )

        parts = last.split(",")
        if len(parts) != 2:
            return Result(0, "需要两项。")
        x, y = [key(s) in {key(a) for a in rule[k]} for s, k in zip(parts, ("names", "authors"))]
        wx, wy = rule["weights"]
        return Result((wx * x + wy * y) / (wx + wy), f"曲名 {int(x)}，作者 {int(y)}。")
    if kind == "pairs":

        def groups(t):
            return [
                sorted(group.split("+")) for group in re.sub(r"\s+", "", t.casefold()).split("|")
            ]

        a, b = groups(ref), groups(last)
        h = sum(x == y for x, y in zip(a, b)) if len(b) <= len(a) else 0
        return Result(h / len(a), f"完整命中 {h}/{len(a)} 组。")
    if kind == "positions":
        terms = [x.strip() for x in last.split(",")]
        allowed = rule["options"]
        n = len(allowed)
        if len(terms) > n or (rule.get("vegetables") and len(terms) != n):
            return Result(0, "项数不符合要求。")
        used = [x for x in terms if x in {k for items in allowed for k in items}]
        if rule.get("unique") and len(set(used)) != len(used):
            return Result(0, "提交了重复选项。")
        if rule.get("vegetables"):
            terms = [x.casefold() for x in terms]
            allowed = [
                words + [x + "s" if not x.endswith("s") else x[:-1] for x in words]
                for words in allowed
            ]
        h = sum(x in opts for x, opts in zip(terms, allowed))
        value = h / n
        places = rule.get("round_if_count", {}).get(str(n))
        if rule.get("vegetables") and places is not None:
            value = float(
                (Decimal(h) / n).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
            )
        return Result(value, f"逐位正确 {h}/{n}。")
    raise ValueError("Unknown scoring rule: " + kind)
