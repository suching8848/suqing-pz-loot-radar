"""Token search, stable selection and ordered grouping. No widgets in this module."""

import math
import re
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from pypinyin import lazy_pinyin


@lru_cache(maxsize=32000)
def pronunciation(name):
    # The displayed label remains authoritative, phonetic keys are only used to search.
    chars = "".join(re.findall(r"[\u3400-\u9fff]", name))
    if not chars:
        return "", ""
    syllables = lazy_pinyin(chars)
    return "".join(s[:1] for s in syllables), "".join(syllables)


def terms(text):
    return tuple(
        tuple(block.split())
        for block in re.split(r"[,，;；|、\n]", text.strip().casefold())
        if block.strip()
    )


def matches(m, groups):
    if not groups:
        return True

    def accepts(t):
        if t in m.text:
            return True
        if len(t) < 2 or not t.isascii() or not t.isalpha():
            return False
        abbr, full = pronunciation(m.name)
        return abbr.startswith(t) or (len(t) > 2 and t in abbr) or (len(t) >= 4 and t in full)

    return any(all(accepts(t) for t in block) for block in groups)


def stamp(world, h):
    return (world.items[h.rid].code, h.at.key, h.at.x, h.at.y, h.at.z)


def index_map(rows, items):
    places = defaultdict(list)
    for pos, h in enumerate(rows):
        places[h.at].append(pos)
    buckets = defaultdict(list)
    for b, indices in places.items():
        grade = max(items[rows[x].rid].rank for x in indices)
        buckets[int(b.u // 256), int(b.v // 256)].append((b, grade))
    return places, buckets


@dataclass(slots=True)
class Result:
    rows: list
    groups: dict
    indexed: tuple
    count: int
    # groups maps a registry ID to [units, nearest row, container count].
    by_item: dict

    def positions(self, rid):
        rows = self.rows
        return sorted(self.by_item.get(rid, ()), key=lambda i: rows[i].at.distance)

    def list_rows(self, grouped):
        return list(self.groups) if grouped else range(len(self.rows))


def collect(world, query, prefs, *, diff=None, view=None, rid=None, checkpoint=None):
    """Index each row once. The ordered rows remain available for ungrouped view and CSV."""
    hits = query.run(world, prefs, bounds=view, only=rid, checkpoint=checkpoint)
    if diff is not None:
        from comparison import increases

        hits = list(increases(diff, world, hits))
    groups = {}
    by_item = defaultdict(list)
    places = defaultdict(list)
    items = world.items
    distance_order = query.order in ("grade", "distance")
    for k, h in enumerate(hits):
        if checkpoint and not k % 8192:
            checkpoint()
        tag = h.rid
        places[h.at].append(k)
        by_item[tag].append(k)
        r = groups.get(tag)
        if r is None:
            r = groups[tag] = [0, k, set()]
        r[0] += h.count
        if not distance_order and h.at.distance < hits[r[1]].at.distance:
            r[1] = k
        r[2].add(h.at)
    for row in groups.values():
        row[2] = len(row[2])
    buckets = defaultdict(list)
    for k, (b, indices) in enumerate(places.items()):
        if checkpoint and not k % 4096:
            checkpoint()
        grade = (
            items[hits[indices[0]].rid].rank
            if query.order == "grade"
            else max(items[hits[x].rid].rank for x in indices)
        )
        buckets[int(b.u // 256), int(b.v // 256)].append((b, grade))
    return Result(hits, groups, (places, buckets), sum(r[0] for r in groups.values()), by_item)


def heading(world, b):
    if not world.origin:
        return ""
    x, y = b.u - world.origin[1], b.v - world.origin[2]
    if abs(x) < 1 and abs(y) < 1:
        return "脚下"
    return ("东", "东南", "南", "西南", "西", "西北", "北", "东北")[
        int((math.atan2(y, x) * 4 / math.pi + 8.5)) % 8
    ]


def in_bounds(place, rect):
    return rect[0] <= place.u < rect[2] and rect[1] <= place.v < rect[3]


def location_index(w):
    cells = defaultdict(list)
    for p in w.places:
        cells[p.cx // 8, p.cy // 8].append(p)
    return cells


def nearby(w, rect):
    """Each bucket is 8 by 8 chunks. Avoid traversing the entire world for local queries."""
    if not w.grid:
        return None
    x0, y0, x1, y1 = (int(v // 64) for v in rect)
    if (x1 - x0 + 1) * (y1 - y0 + 1) > max(64, len(w.grid) // 2):
        return None
    return [
        p
        for x in range(x0, x1 + 1)
        for y in range(y0, y1 + 1)
        for p in w.grid.get((x, y), ())
        if in_bounds(p, rect)
    ]
