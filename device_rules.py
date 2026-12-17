"""Data-only, per-world B42 mod device rules. No Lua or user code is evaluated."""

from __future__ import annotations
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
import struct

from modmatch import norm
from sources import limited, MB


def singles(*tiles):
    return [[[v]] for v in tiles]


def spec(mod, entity, name, tiledef, sheet, layouts):
    return dict(mod=mod, entity=entity, name=name, tiledef=tiledef, sheet=sheet, layouts=layouts)


def standard():
    water = "Waterpipes"
    yield spec(water, "Base.WaterSprinkler", "洒水器", 2282, 1, singles(7))
    yield spec(water, "Base.WaterPump", "水泵", 2282, 1, singles(24, 25))
    food = "Chinesecuisine4213"
    for entity, title, faces in (
        ("Intestine", "肠粉蒸板机", singles(0, 1, 2, 3)),
        ("Beer", "啤酒酿造桶", singles(32, 37)),
        ("FruitWine", "果酒酿造桶", singles(31, 39)),
        ("Baijiu", "白酒酿造缸", singles(29, 28)),
        ("juicer", "榨汁机", singles(8, 9, 10, 11)),
        ("Ricemachine", "碾米机", [[[6, 7]], [[5], [4]]]),
        ("filter", "过滤器", [[[14, 15]], [[13], [12]]]),
    ):
        yield spec(food, "Base." + entity, title, 195, 6, faces)
    yield spec("TerziMasasi", "Base.TM_TerziMasasi", "裁缝台", 4721, 1, [[[0, 1]], [[3], [2]]])
    yield spec(
        "TerziMasasi", "Base.TM_TerziMasasiGelismis", "高级裁缝台", 4721, 2, [[[0, 1]], [[3], [2]]]
    )
    yield spec(
        "SuQingFreshnessFridge",
        "SuQingFreshnessFridge.FreshnessFridge",
        "蘇清的返鲜冰箱",
        7825,
        1,
        singles(0, 1, 2, 3),
    )
    for i, (suffix, color) in enumerate(
        [
            ("", ""),
            ("_White", "白色"),
            ("_LightBlue", "浅蓝色"),
            ("_Silver", "银色"),
            ("_Green", "绿色"),
            ("_Red", "红色"),
            ("_Black", "黑色"),
            ("_Orange", "橙色"),
            ("_Blue", "蓝色"),
        ]
    ):
        yield spec(
            "LULB42",
            "Base.LUL_LegendaryFridge" + suffix,
            color + "传奇冰箱",
            5847,
            1,
            singles(*(12 * i + d for d in (9, 6, 3, 0))),
        )


def read_rules(path):
    values = json.loads(limited(Path(path), MB).decode("utf-8-sig"))
    if not isinstance(values, list) or len(values) > 128:
        raise ValueError("需要一个 JSON 数组，最多 128 条规则")
    return values


@dataclass
class Devices:
    parts: dict = field(default_factory=dict)
    titles: dict = field(default_factory=dict)
    owners: dict = field(default_factory=dict)
    marker: object = None
    key: str = ""

    def __len__(self):
        return len(self.titles)


def number(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def compile_rules(active, custom=()):
    devices = Devices()
    selected = []
    markers = []
    for item in [*standard(), *custom]:
        if not isinstance(item, dict) or set(item) != {
            "mod",
            "entity",
            "name",
            "tiledef",
            "sheet",
            "layouts",
        }:
            raise ValueError("字段应为 mod、entity、name、tiledef、sheet、layouts")
        code, mod, title = item["entity"], item["mod"], item["name"]
        if not all(
            isinstance(s, str) and s.strip() and len(s) <= 128 and s.isprintable()
            for s in (code, mod, title)
        ):
            raise ValueError("名称和 ID 必须是有效文本")
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_.-]+", code)
            or not number(item["tiledef"], 1, 16381)
            or not number(item["sheet"], 1, 512)
        ):
            raise ValueError("请检查完整实体 ID、tiledef 或图块组编号")
        layouts = item["layouts"]
        if not isinstance(layouts, list) or not 1 <= len(layouts) <= 16:
            raise ValueError("每种设备需要 1 至 16 个朝向")
        parts = {}
        for orientation, rows in enumerate(layouts):
            if (
                not isinstance(rows, list)
                or not 1 <= len(rows) <= 8
                or not all(isinstance(row, list) and 1 <= len(row) <= 8 for row in rows)
            ):
                raise ValueError("设备布局应由最多 8 × 8 格组成")
            if len({len(r) for r in rows}) != 1:
                raise ValueError("同一朝向各行的格子数应一致")
            for dy, row in enumerate(rows):
                for dx, tile in enumerate(row):
                    if not number(tile, 0, 511):
                        raise ValueError("格子编号必须为 0 至 511 的整数")
                    sprite = ((item["tiledef"] + 2) << 18) + ((item["sheet"] - 1) << 9) + tile
                    if sprite in parts:
                        raise ValueError("同一实体的图块编号重复")
                    parts[sprite] = (code, orientation, dx, dy, sum(map(len, rows)), None)
        if norm(mod) not in active:
            continue
        if code in devices.titles or devices.parts.keys() & parts.keys():
            raise ValueError("规则与已启用设备冲突 · " + code)
        devices.parts.update(parts)
        devices.titles[code] = title
        devices.owners[code] = mod
        selected.append(item)
        encoded = code.encode("ascii")
        markers.append(re.escape(struct.pack(">H", len(encoded)) + encoded))
    if markers:
        devices.marker = re.compile(rb"\x00\x09\x00\x01(?:" + b"|".join(markers) + rb")")
        devices.key = hashlib.sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest()
    return devices


def prepare(profile, prefs, gaps):
    path = prefs.get("device_rules")
    if path:
        try:
            return compile_rules(profile.active, read_rules(path))
        except (OSError, ValueError, RecursionError) as e:
            gaps["rules"] = "文件或格式异常"
            profile.notes.append("设备规则未生效 · " + str(e)[:180])
    return compile_rules(profile.active)


# A matching entity marker may follow a large stored inventory. Skip only known
# container spans, never assume a fixed length for the inventory itself.
HEADER = re.compile(rb"(?=([\x00\x02]\x01[\x00\x12].{4}[\x40-\x7f]))", re.S)


def placed(data, boxes, devices):
    if not devices or b"\x00\x09\x00\x01" not in data:
        return
    names = list(devices.marker.finditer(data))
    if not names:
        return
    starts = []
    for h in HEADER.finditer(data):
        sprite = struct.unpack_from(">I", data, h.start() + 3)[0]
        if sprite in devices.parts and not any(b.start <= h.start() < b.end for b in boxes):
            starts.append((h.start(), sprite))
    for i, (p, sprite) in enumerate(starts):
        limit = starts[i + 1][0] if i + 1 < len(starts) else len(data)
        code = devices.parts[sprite][0]
        for tag in names:
            if tag.start() < p + 8 or tag.end() > limit:
                continue
            if tag[0][6:].decode("ascii") != code or any(b.start <= tag.start() < b.end for b in boxes):
                continue
            inventories = sum(
                b.end - b.start
                for b in boxes
                if b.group == "地图容器" and p <= b.start < b.end <= tag.start()
            )
            if tag.start() - p - inventories <= 1536:
                yield code, p, tag.end(), str(sprite)
                break
