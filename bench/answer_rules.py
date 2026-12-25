"""Deterministic answer parsing. Patterns, categories and credit come from local data."""

import re
import unicodedata
from collections import defaultdict


class Defer(Exception):
    """Ambiguous output. Do not treat a parser's uncertainty as an incorrect answer."""


def norm(s):
    s = unicodedata.normalize("NFKC", s).casefold().strip(" \t\n*。\u201c\u201d\"'.!！，")
    return " ".join(s.split())


def check(s):
    if re.search(
        r"\b(?:no longer|neither|cannot|can[’']t|not|isn['’]t|instead|except|without|either|or|rather than|alternatively|never)\b|[/|]|不是|或者|并非",
        s,
    ):
        raise Defer("Possible alternative or negated claim")


def numbered(lines, limit):
    records = defaultdict(list)
    for line in reversed(lines):
        match = re.fullmatch(r"(\d{1,4})\s*,\s*(.*)", line)
        if not match:
            break
        records[int(match[1])].append(match[2])
    count = sum(map(len, records.values()))
    if any(re.match(r"^\d+\s*,", line) for line in lines[: len(lines) - count]):
        raise Defer("Several numbered blocks")
    if not records:
        raise Defer("Cannot locate final numbered block")
    if count > limit:
        return None
    if set(records) - set(range(1, limit + 1)):
        raise Defer("Unexpected clip index")
    return {k: v[0] for k, v in records.items() if len(v) == 1}


def numbered_pairs(lines, rule):
    n = rule["clips"]
    rows = numbered(lines, n)
    if rows is None:
        return 0, "Too many clips"
    hits = []
    variants = rule["variants"]
    for i, fields in sorted(rows.items()):
        if fields.count(",") != 1:
            raise Defer("Ambiguous fields")
        category, title = map(norm, fields.split(","))
        check(category)
        check(title)
        category = re.sub(r"[-‐–() ]+", " ", category).strip()
        expected = variants[i - 1]
        if re.fullmatch(expected["pattern"], category):
            hits.append(f"{i}:category")
        elif re.search(rule["uncertain"], category) and not any(
            re.fullmatch(item["pattern"], category) for item in variants
        ):
            raise Defer("Unlisted category variant")
        if title in expected["names"]:
            hits.append(f"{i}:title")
    return len(hits) / (2 * n), hits


def names(lines, rule):
    last = lines[-1]
    if any(re.search(p, last) for p in rule["exclude"]):
        return 0, "Excluded alternative"
    check(last)
    name = re.sub(rule["prefix"], "", last)
    if name in {norm(x) for x in rule["choices"]}:
        return 1, "Final line: accepted name"
    if re.search(rule["uncertain"], last):
        raise Defer("Unclear name")
    return 0, "Missing required name"


def matches(text, patterns):
    return all(re.search(pattern, text) for pattern in patterns)


def components(lines, rule):
    last = lines[-1]
    check(last)
    parts = list(map(norm, last.split(",")))
    weights = rule["weights"]
    if len(parts) != len(rule["components"]) or len(parts) != len(weights):
        raise Defer("Ambiguous fields")
    hits = []
    for part, config in zip(parts, rule["components"]):
        hit = any(matches(part, patterns) for patterns in config["accept"])
        if (
            "ambiguous" in config
            and re.search(config["ambiguous"], part)
            and not re.search(config["clarify"], part)
        ):
            raise Defer("Ambiguous description")
        if hit and any(re.search(p, part) for p in config.get("conflict", ())):
            raise Defer("Conflicting claims")
        if "reject" in config and re.search(config["reject"], part):
            hit = False
        if not hit and "uncertain" in config and re.search(config["uncertain"], part):
            raise Defer("Unrecognized variant")
        hits.append(hit)
    return sum(w for w, h in zip(weights, hits) if h) / sum(weights), hits


def ordered(lines, rule):
    check(lines[-1])
    for patterns, value in rule["cases"]:
        if matches(lines[-1], patterns):
            if value is None:
                break
            return value, "Matched classification"
    raise Defer("Unclassified response")


def numbered_sets(lines, rule):
    expected = rule["expected"]
    rows = numbered(lines, len(expected))
    if rows is None:
        return 0, "Too many clips"
    hits = []
    for i, desc in sorted(rows.items()):
        found = set()
        for fragment in desc.split("+"):
            x = norm(fragment)
            check(x)
            tags = {
                tag
                for tag, patterns in rule["tags"].items()
                if any(re.search(p, x) for p in patterns)
                and not (tag in rule["unless"] and re.search(rule["unless"][tag], x))
            }
            if not tags:
                if not re.search(rule["unknown"], x):
                    raise Defer("Unknown category")
                tags.add(None)
            found.update(tags)
        target = set(expected[i - 1])
        if found <= target:
            hits.extend(sorted(found))
        elif found & target and None in found:
            raise Defer("Possibly extra category")
    return len(hits) / sum(map(len, expected)), hits


def category(lines, rule):
    text = " ".join(lines)
    check(text)
    if re.search(rule["revision"], text):
        raise Defer("Possible revision or comparison")
    phrase = re.split(r"[.!?\n。]", text, 1)[0]
    phrase = re.sub(rule["prefix"], "", phrase)
    phrase = re.sub(rule["remove"], "", phrase)
    phrase = re.split(rule["trailing"], phrase, 1)[0].strip()
    for kind, pattern in rule["patterns"].items():
        if re.fullmatch(pattern, phrase):
            return rule["points"].get(kind, 0), kind
    raise Defer("Unclassified subject")


def timed(lines, rule, route):
    indices = [i for i, s in enumerate(lines) if re.fullmatch(rule["codes"], s)]
    if len(indices) != 1:
        raise Defer("Expected one state sequence")
    i = indices[0]
    codes = [s.strip().upper() for s in lines[i].split(",")]
    if len(codes) > len(rule["states"]):
        return 0, "Too many states"
    if len(codes) < len(rule["states"]):
        raise Defer("Check missing state alignment")
    hits = set()
    last_time = -1
    for line in lines[i + 1 :]:
        m = re.fullmatch(rule["time_format"], line)
        if not m:
            raise Defer("Unparsed action or timestamp")
        t = float(m[1])
        end = float(m[2] or m[1])
        if (
            end < t
            or t < 0
            or end > rule["max_time"]
            or end - t > rule["max_span"]
            or t < last_time
        ):
            raise Defer("Unclear event time")
        last_time = t
        a = m[3]
        check(a)
        for required, conflict in rule["conflicts"]:
            if matches(a, required) and re.search(conflict, a):
                raise Defer("Ambiguous action")
        for j, event in enumerate(rule["events"], 1):
            if (
                t < event["start"]
                or t > event["end"]
                or (event.get("exclusive") and t == event["end"])
            ):
                continue
            if matches(a, event["match"]):
                if "conflict" in event and re.search(event["conflict"], a):
                    raise Defer("Ambiguous action")
                hits.add(j)
    state = route(rule["states"], codes)
    weight = rule["state_weight"]
    return (weight * state + len(hits)) / (weight + len(rule["events"])), {
        "state": state,
        "action_ids": sorted(hits),
    }


def parse(raw, rule, route):
    lines = [norm(x) for x in raw.strip().splitlines() if x.strip()]
    if not lines:
        raise Defer("No text")
    handler = rule["handler"]
    if handler == "timed":
        return timed(lines, rule, route)
    handlers = {
        "numbered_pairs": numbered_pairs,
        "names": names,
        "components": components,
        "ordered": ordered,
        "numbered_sets": numbered_sets,
        "category": category,
    }
    if handler not in handlers:
        raise ValueError("Unsupported local parser profile")
    return handlers[handler](lines, rule)
