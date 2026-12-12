"""Same-seed snapshots. Missing coverage is separate from observed quantity changes."""

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
import csv
from radar import safe
from catalog import GRADES
from sources import InvalidSave


@dataclass(slots=True)
class Difference:
    before: str
    after: str
    new_chunks: int
    absent_chunks: int
    rows: list = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)
    increased: set = field(default_factory=set)

    def summary(self):
        t = self.counts
        return (
            f"当前   {self.after}\n旧档   {self.before}\n\n"
            f"已解析区块   新覆盖 {self.new_chunks:,}   ·   本次未覆盖 {self.absent_chunks:,}\n"
            f"同范围物品   增加 {t['增加']:,} 件   ·   减少 {t['减少']:,} 件\n"
            f"新覆盖范围   {t['新覆盖']:,} 件   ·   本次未覆盖范围上次有 {t['未覆盖']:,} 件\n\n"
            "按物品 ID 和容器比较。两次位置精度不一致时，同种物品按 8×8 区块合计。车辆按车辆 ID 和容器比较。\n"
            "减少可能来自搬运或物资刷新。未覆盖表示缺少可比数据。新增筛选显示关联位置的当前物资，差额见 CSV。"
        )

    def export(self, path):
        with Path(path).open("w", newline="", encoding="utf-8-sig") as f:
            out = csv.writer(f)
            out.writerow(
                [
                    "变化",
                    "物品",
                    "物品 ID",
                    "评级",
                    "旧档件数",
                    "当前件数",
                    "数量变化",
                    "位置或区块",
                    "房间或车辆",
                    "容器",
                    "来源",
                ]
            )
            for title, code, name, rank, old, new, pos, room, container, source in self.rows:
                delta = new - old if title in ("增加", "减少") else ""
                out.writerow(
                    map(
                        safe,
                        [title, name, code, GRADES[rank], old, new, delta, pos, room, container, source],
                    )
                )


def compare(old, new, progress=lambda *args: None):
    if old.uid != new.uid:
        raise InvalidSave("两份存档的世界标识不同，无法可靠比较。请使用同一世界不同时刻的备份。")
    d = Difference(
        old.path.name, new.path.name, len(new.chunks - old.chunks), len(old.chunks - new.chunks)
    )
    vehicles_ok = old.has_vehicles and new.has_vehicles

    def groups(w):
        return {w.items[rid].code: ls for rid, ls in w.hits.items()}

    before, after = groups(old), groups(new)
    codes = sorted(before.keys() | after.keys())
    for ix, code in enumerate(codes):
        if ix % 256 == 0:
            progress(99, f"对比物资数量 · {ix:,} / {len(codes):,}")
        left, right = before.get(code, []), after.get(code, [])
        vague = {
            (b.cx, b.cy) for seq in (left, right) for h in seq if (b := h.at).z is None and not b.vehicle
        }

        def totals(entries):
            counts = Counter()
            first = {}
            for h in entries:
                b = h.at
                if b.vehicle and not vehicles_ok:
                    continue
                xy = (b.cx, b.cy)
                group = xy if not b.vehicle and xy in vague else b.key
                counts[group] += h.count
                first.setdefault(group, h)
            return counts, first

        a, first = totals(left)
        b, last = totals(right)
        for k in a.keys() | b.keys():
            if a[k] == b[k]:
                continue
            h = last[k] if k in last else first[k]
            item = (new if k in last else old).items[h.rid]
            p = h.at
            xy = p.cx, p.cy
            plus = b[k] > a[k]
            state = "增加" if plus else "减少"
            if not p.vehicle:
                if xy not in old.chunks:
                    state = "新覆盖"
                elif xy not in new.chunks:
                    state = "未覆盖"
            d.counts[state] += abs(b[k] - a[k])
            coarse = isinstance(k, tuple)
            if plus:
                d.increased.add((code, k))
            d.rows.append(
                (
                    state,
                    code,
                    item.name,
                    item.rank,
                    a[k] if state != "新覆盖" else "",
                    b[k] if state != "未覆盖" else "",
                    f"区块 {p.cx}, {p.cy}" if coarse else p.coords,
                    "" if coarse else p.room,
                    "区块合计" if coarse else p.kind,
                    p.source,
                )
            )
    d.rows.sort(key=lambda row: (-row[3], row[0], row[1], row[7]))
    return d


def increases(diff, w, hits):
    for h in hits:
        code = w.items[h.rid].code
        p = h.at
        if (code, p.key) in diff.increased or (not p.vehicle and (code, (p.cx, p.cy)) in diff.increased):
            yield h
