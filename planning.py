"""A local, per-world shopping list. Route order uses straight-line estimates."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from heapq import nsmallest
from math import hypot


def book(prefs, uid):
    page = prefs.setdefault("plans", {}).setdefault(uid, {})
    for name, default in (("wanted", {}), ("paused", []), ("pins", []), ("done", []), ("reviews", {})):
        page.setdefault(name, default)
    return page


def status(b, page):
    value = page["reviews"].get(b.key)
    if value == "yes":
        return 3
    if value == "no":
        return -1
    return b.signal


def label_for(b, page):
    return {-1: "手动排除", 0: "", 1: "可能", 2: "高度疑似", 3: "手动确认"}[status(b, page)]


def set_done(page, key, flag):
    if flag and key not in page["done"]:
        page["done"].append(key)
    if not flag and key in page["done"]:
        page["done"].remove(key)


@dataclass(slots=True)
class Stop:
    key: str
    title: str
    x: int
    y: int
    building: str = ""
    amounts: Counter = field(default_factory=Counter)
    spots: dict = field(default_factory=lambda: defaultdict(list))
    take: dict = field(default_factory=dict)
    leg: float = 0
    pin: bool = False


@dataclass(slots=True)
class Journey:
    stops: list
    remaining: dict
    available: Counter
    unknown: Counter
    distance: float
    start: tuple | None


def active(page):
    return {k: v for k, v in page["wanted"].items() if k not in page["paused"] and v > 0}


def plan(w, prefs, origin=None, limit=60):
    page = book(prefs, w.uid)
    need = active(page)
    done = set(page["done"])
    checked = set(prefs.get("checked", {}).get(w.uid, ()))
    if origin is None and w.origin:
        origin = (w.origin[1], w.origin[2])
    x, y = origin or (0, 0)
    start = origin
    targets = {}
    available = Counter()
    unknown = Counter()
    for rid, entries in w.hits.items():
        code = w.items[rid].code
        if code not in need:
            continue
        for h in entries:
            p = h.at
            if p.key in checked or p.building in done:
                continue
            if p.x is None:
                unknown[code] += h.count
                continue
            key = p.building or ("car/" + p.source if p.vehicle else f"tile/{p.x}/{p.y}")
            target = targets.get(key)
            if target is None:
                b = w.atlas.town.houses.get(p.building)
                target = Stop(
                    key, b.title if b else p.room, b.x if b else p.x, b.y if b else p.y, p.building
                )
                targets[key] = target
            target.amounts[code] += h.count
            target.spots[code].append(h)
            available[code] += h.count
    for pin in page["pins"]:
        if pin.get("visit"):
            name = "pin/" + pin["id"]
            targets[name] = Stop(name, pin["name"], pin["x"], pin["y"], pin=True)

    def dist(t):
        return hypot(t.x + 0.5 - x, t.y + 0.5 - y) if origin else 0.0

    # Large worlds may have thousands of copies. Retain nearby and high-yield alternatives.
    if len(targets) > 1400:
        keep = {k for k, t in targets.items() if t.pin}
        for code in need:
            pool = [t for t in targets.values() if code in t.amounts]
            keep.update(t.key for t in nsmallest(limit * 2, pool, key=lambda t: (dist(t), t.key)))
            keep.update(
                t.key
                for t in nsmallest(limit * 2, pool, key=lambda t: (-t.amounts[code], dist(t), t.key))
            )
        targets = {k: t for k, t in targets.items() if k in keep}
    stops = []
    while targets and len(stops) < limit:
        best = None
        key = None
        for t in targets.values():
            gain = sum(min(v, need[c]) / need[c] for c, v in t.amounts.items() if need.get(c))
            if t.pin:
                gain = 1
            if not gain:
                continue
            d = dist(t)
            score = ((90 + d) / gain, d, t.key)
            if key is None or score < key:
                key, best = score, t
        if best is None:
            break
        for code, v in best.amounts.items():
            n = min(need.get(code, 0), v)
            if n:
                best.take[code] = n
                need[code] -= n
        stops.append(best)
        targets.pop(best.key)
        x, y = best.x + 0.5, best.y + 0.5
        origin = (x, y)
    # Order the chosen stops from the player and shorten avoidable detours.
    x, y = start or ((stops[0].x + 0.5, stops[0].y + 0.5) if stops else (0, 0))
    origin = (x, y)
    ordered = []
    while stops:
        current = min(stops, key=lambda t: (dist(t), t.key))
        stops.remove(current)
        ordered.append(current)
        x, y = current.x + 0.5, current.y + 0.5
    for _ in range(3):
        changed = False

        def link(i, j):
            if j >= len(ordered):
                return 0.0
            if i < 0:
                return (
                    hypot(ordered[j].x + 0.5 - start[0], ordered[j].y + 0.5 - start[1]) if start else 0.0
                )
            return hypot(ordered[i].x - ordered[j].x, ordered[i].y - ordered[j].y)

        for i in range(0 if start else 1, len(ordered) - 1):
            for j in range(i + 1, len(ordered)):
                if link(i - 1, i) + link(j, j + 1) > link(i - 1, j) + link(i, j + 1) + 0.01:
                    ordered[i : j + 1] = ordered[i : j + 1][::-1]
                    changed = True
        if not changed:
            break
    total = 0
    x, y = start or (0, 0)
    for i, t in enumerate(ordered):
        t.leg = dist(t) if i or start else 0.0
        total += t.leg
        x, y = t.x + 0.5, t.y + 0.5
    return Journey(ordered, {c: n for c, n in need.items() if n}, available, unknown, total, start)


def allocations(stop):
    for code, amount in stop.take.items():
        for hit in stop.spots[code]:
            n = min(hit.count, amount)
            if n:
                yield hit, n
            amount -= n
            if not amount:
                break


def export_buildings(path, w, page, clues=False):
    """Export includes covered buildings, even if marked done, independently of item filters."""
    import csv

    from catalog import GRADES
    from radar import safe

    houses = [b for b in w.atlas.town.houses.values() if not clues or status(b, page) > 0]
    houses.sort(key=lambda b: (-status(b, page), b.distance, -b.points, b.key))
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "序号",
                "幸存者屋判断",
                "建筑类型",
                "代表点 X",
                "代表点 Y",
                "参照距离（格）",
                "一楼外墙木板位置数",
                "一楼外墙金属位置数",
                "房间数",
                "非空容器",
                "物资种类",
                "总件数",
                "S 及以上件数",
                "最高评级",
                "价值分",
                "区块覆盖",
                "本机已搜",
                "判断依据",
                "建筑键",
                "地面散落件数",
            ]
        )
        for n, b in enumerate(houses, 1):
            writer.writerow(
                map(
                    safe,
                    [
                        n,
                        label_for(b, page) or "线索不足",
                        b.title,
                        b.x,
                        b.y,
                        round(b.distance, 1) if w.origin else "",
                        len(b.wood),
                        len(b.metal),
                        b.rooms,
                        sum(not p.ground for p in b.places),
                        len(b.counts),
                        b.total,
                        b.premium,
                        GRADES[b.grade] if b.total else "",
                        b.points,
                        "部分" if b.partial else "地上房间已覆盖",
                        "是" if b.key in page["done"] else "否",
                        b.reason(),
                        b.key,
                        sum(p.ground for p in b.places),
                    ],
                )
            )
    return len(houses)
