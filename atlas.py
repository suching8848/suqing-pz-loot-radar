"""Read local game assets without launching the game or executing Lua."""

from __future__ import annotations

import json
import re
import struct
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from buildings import Town, metadata
from sources import MB, Cursor, limited


def game_root(value=""):
    if value:
        return Path(value)
    for path in (
        Path("D:/steam/steamapps/common/ProjectZomboid"),
        Path("C:/Program Files (x86)/Steam/steamapps/common/ProjectZomboid"),
        Path.cwd(),
    ):
        if (path / "media/maps/Muldraugh, KY").is_dir():
            return path
    return None


def version(path):
    if path.name == "common":
        return (0,)
    if re.fullmatch(r"42(?:\.\d+){0,2}", path.name):
        v = tuple(map(int, path.name.split(".")))
        if v <= (42, 22, 2):
            return v
    return (-1,)


def mod_dirs(g):
    bases = [Path.home() / "Zomboid/mods"]
    if g:
        workshop = g.parent.parent / "workshop/content/108600"
        if workshop.is_dir():
            bases.extend(p / "mods" for p in workshop.iterdir() if p.is_dir())
    for base in bases:
        if not base.is_dir():
            continue
        for mod in base.iterdir():
            if not mod.is_dir():
                continue
            branches = [d for d in mod.iterdir() if version(d) > (0,) and d.is_dir()]
            targets = [mod / "common", max(branches, key=version) if branches else mod]
            for t in targets:
                if (t / "media").is_dir():
                    yield t / "media"


def load_translations(p):
    raw = limited(p, 16 * MB).decode("utf-8-sig", "replace")
    try:
        labels = json.loads(raw)
        if not isinstance(labels, dict):
            return {}
    except ValueError:
        labels = dict(re.findall(r'(?:ItemName_|")([\w.\-\x27]+)"?\s*[:=]\s*"([^"\n]+)"', raw))
    return {
        k.removeprefix("ItemName_"): v.strip()
        for k, v in labels.items()
        if isinstance(v, str) and v.strip()
    }


def local_preset(name):
    if not re.fullmatch(r"[\w .()-]{1,150}", name):
        return []
    f = Path.home() / "Zomboid/Server" / (name + ".ini")
    if f.is_file():
        for line in limited(f, MB).decode("utf-8-sig", "replace").splitlines():
            if line.startswith("Map="):
                return [x.strip() for x in line[4:].split(";") if x.strip()]
    return []


def map_list(aux):
    if raw := aux.get("map_ver.bin"):
        if len(raw) >= 8:
            n = struct.unpack_from(">I", raw, 4)[0]
            if 0 < n <= 50000 and len(raw) >= 8 + 2 * n:
                return [
                    s.strip()
                    for s in raw[8 : 8 + n * 2].decode("utf-16be", "replace").split(";")
                    if s.strip()
                ]
    return []


def assets(game, src, ids, warnings, progress):
    names = map_list(src.aux)
    if not names:
        names = local_preset(src.name)
        if names:
            # Capture the preset used by this scan. Do not consult a changed INI on dismissal.
            src.preset_order = tuple(names)
        else:
            warnings.append("未找到地图顺序，按原版底图显示。")
    if "Muldraugh, KY" not in names:
        names.append("Muldraugh, KY")
    paths = {}
    translations = {"CN": {}, "EN": {}}
    mods = list(mod_dirs(game))

    # Load fallback names first, then compatibility packs, then official vanilla names.
    def prio(p):
        return (
            2 if "B42ModTrans" in str(p) else 1 if "translat" in str(p).lower() else 0,
            version(p.parent),
        )

    mods.sort(key=prio)
    if game:
        mods.append(game / "media")
    for i, media in enumerate(mods):
        if i % 100 == 0:
            progress(75 + int(i * 4 / len(mods)), f"索引游戏与工坊 · {i} / {len(mods)}")
        folder = media / "maps"
        if folder.is_dir():
            for p in folder.iterdir():
                if p.is_dir() and p.name in names:
                    paths[p.name] = p
        f = media / "lua/shared/Translate"
        if not f.is_dir():
            continue
        for lang, d in translations.items():
            for name in ("ItemName.json", "ItemName_" + lang + ".txt"):
                p = f / lang / name
                if p.is_file():
                    try:
                        d.update(load_translations(p))
                    except (OSError, ValueError):
                        pass
                    break
    if "Muldraugh, KY" not in paths:
        src.gaps["assets"] = "未找到游戏目录"
        warnings.append("未找到本机游戏资源，请在设置里选择 ProjectZomboid 目录再刷新。")
    if missing := [name for name in names if name not in paths]:
        src.gaps.setdefault("assets", "缺少地图模组")
        warnings.append("本机缺少部分地图 · " + "、".join(missing[:20]))
    return translations, [paths[name] for name in names if name in paths]


def header_rooms(path, groups=None):
    f = BytesIO(limited(path, 32 * MB))
    magic = f.read(4) == b"LOTH"
    if not magic:
        f.seek(0)

    def integer():
        return struct.unpack("<i", f.read(4))[0]

    def count(lim):
        n = integer()
        if n < 0 or n > lim:
            raise ValueError("图块头部异常")
        return range(n)

    v = integer()
    if v not in (0, 1):
        raise ValueError("未知地图版本")
    for _ in count(500000):
        f.readline()
    f.seek((1 if v == 0 else 0) + (12 if v == 0 else 16), 1)
    cx, cy = map(int, path.stem.split("_"))
    dim = 256 if magic else 300
    rooms = []
    indexed = []
    for _ in count(100000):
        room = []
        indexed.append(room)
        name = f.readline().rstrip(b"\r\n").decode("utf8", "replace")
        z = integer()
        for _ in count(10000):
            x, y, w, h = struct.unpack("<4i", f.read(16))
            if name != "emptyoutside" and 0 < w < 2000 and 0 < h < 2000:
                row = (cx * dim + x, cy * dim + y, w, h, z, name)
                rooms.append(row)
                room.append(row)
        f.seek(12 * len(count(500000)), 1)
    if groups is not None:
        # Building lists contain room ordinals, including slots for emptyoutside.
        count_refs = 0
        for _ in count(100000):
            refs = count(20000)
            count_refs += len(refs)
            if count_refs > len(indexed) * 2:
                raise ValueError("建筑房间引用过多")
            ids = [integer() for _ in refs]
            if any(not 0 <= j < len(indexed) for j in ids):
                raise ValueError("未知房间序号")
            groups.append([indexed[j] for j in dict.fromkeys(ids) if indexed[j]])
    return rooms


def basement_data(data, groups=None):
    c = Cursor(data)
    magic, ver, sub = c.get("4sII")
    if magic != b"BSMT" or sub != 1 or ver not in (249, 250, 251):
        raise ValueError("格式不支持")
    access = []
    rooms = []
    for _ in c.count(500000):
        x, y, z, w, h = c.get("iiihh")
        name = c.string()
        if z == 0:
            access.append((x, y, name))
    for _ in c.count(500000):
        first = len(rooms)
        for _ in range(c.get("H")):
            name = c.string()
            z, n = c.get("bH")
            for _ in range(n):
                x, y, w, h = c.get("hhhh")
                if 0 < w < 2000 and 0 < h < 2000:
                    rooms.append((x, y, w, h, z, name))
        if groups is not None:
            groups.append(rooms[first:])
    if c.p != len(data):
        raise ValueError("地下室数据尾部不匹配")
    return access, rooms


def near_cells(chunks, size, margin):
    # Form contiguous saved regions before expanding to legacy 300-tile map cells.
    coarse = {(x // 32, y // 32) for x, y in chunks}
    return {
        (a, b)
        for x, y in coarse
        for a in range((x * 256 - margin) // size, ((x + 1) * 256 - 1 + margin) // size + 1)
        for b in range((y * 256 - margin) // size, ((y + 1) * 256 - 1 + margin) // size + 1)
    }


CELL = re.compile(rb'<cell\s+x="(-?\d+)"\s+y="(-?\d+)"[^>]*>')


def geometry(p, wanted):
    # The game's worldmap XML still uses 300-tile cells, independently of LOTH.
    data = limited(p, 128 * MB)
    if b"<!DOCTYPE" in data:
        raise ValueError("不读取自定义 XML 实体")
    for m in CELL.finditer(data):
        cx, cy = int(m[1]), int(m[2])
        if (cx, cy) not in wanted:
            continue
        end = data.find(b"</cell>", m.end())
        if end < 0:
            continue
        for ft in ET.fromstring(data[m.start() : end + 7]).findall("feature"):
            props = {v.get("name"): v.get("value") for v in ft.iter("property")}
            kind = next(
                (s for s in ("natural", "water", "railway", "highway", "building") if s in props), None
            )
            if not kind:
                continue
            for geom in ft.findall("geometry"):
                line = geom.get("type") == "LineString"
                rings = []
                for part in geom.findall("coordinates"):
                    pts = [
                        (cx * 300 + int(pt.get("x")), cy * 300 + int(pt.get("y")))
                        for pt in part.findall("point")
                    ]
                    if len(pts) >= 2:
                        rings.append(pts)
                if rings:
                    yield (cx, cy), (kind, props[kind], line, rings)


@dataclass
class Atlas:
    town: Town = field(default_factory=Town)
    geo: dict = field(default_factory=lambda: defaultdict(list))
    rooms: dict = field(default_factory=lambda: defaultdict(list))
    entries: list = field(default_factory=list)
    maps: list = field(default_factory=list)

    def add(self, row):
        x, y, w, h, z, name = row
        for a in range(x // 256, (x + w - 1) // 256 + 1):
            for b in range(y // 256, (y + h - 1) // 256 + 1):
                self.rooms[a, b].append(row)

    def room(self, x, y, z):
        if z is None or x is None:
            return ""
        return next(
            (
                name
                for u, v, w, h, lev, name in self.rooms.get((x // 256, y // 256), ())
                if z == lev and u <= x < u + w and v <= y < v + h
            ),
            "",
        )


def load_atlas(src, paths, chunks, warnings, progress):
    a = Atlas()
    cellar = []
    # Generated basement rooms take priority over static .lotheader definitions.
    if data := src.aux.get("map_basements.bin"):
        try:
            places, rooms = basement_data(data, cellar)
            a.entries = [e for e in places if (e[0] // 8, e[1] // 8) in chunks]
            for row in rooms:
                if (row[0] // 8, row[1] // 8) in chunks or row[4] < 0:
                    a.add(row)
        except (ValueError, IndexError, struct.error) as e:
            src.gaps["map_basements.bin"] = "格式异常"
            cellar.clear()
            warnings.append("无法读取地下室 · " + str(e))
    cells = near_cells(chunks, 256, 0)
    legacy = near_cells(chunks, 300, 50)
    meta = {}
    if src.aux.get("map_meta.bin"):
        try:
            meta = metadata(src.aux["map_meta.bin"], cells | legacy)
        except (ValueError, struct.error):
            src.gaps["map_meta.bin"] = "格式异常"
            warnings.append("建筑探索记录无法读取，幸存者屋仅显示线索。")
    errors = 0
    for i, d in enumerate(paths):
        progress(80 + int(14 * i / max(1, len(paths))), "读取房间与地形 · " + d.name)
        if not d.is_dir():
            continue
        headers = list(d.glob("*.lotheader"))
        if headers or (d / "worldmap.xml").is_file():
            a.maps.append(d.name)
        for f in headers:
            try:
                cell = tuple(map(int, f.stem.split("_")))
                if cell in cells or cell in legacy:
                    groups = []
                    try:
                        rooms = header_rooms(f, groups)
                    except (ValueError, struct.error):
                        groups = []
                        rooms = header_rooms(f)
                        errors += 1
                    for room in rooms:
                        a.add(room)
                    for block in groups:
                        a.town.add(cell, block, meta, chunks)
            except (OSError, ValueError, struct.error):
                errors += 1
        for f in (d / "worldmap.xml", d / "worldmap-forest.xml"):
            if f.is_file():
                try:
                    for cell, shape in geometry(f, legacy):
                        a.geo[cell].append(shape)
                except (ET.ParseError, OSError, ValueError, TypeError):
                    errors += 1
    if errors:
        src.gaps["assets"] = "部分资源无法读取"
        warnings.append(f"{errors} 个地图资源未成功读取，部分区域可能缺少背景或房间。")
    # A server backup may rely on the Map setting in Server/<world>.ini.
    # Keep malformed files and incomplete local resources as actionable gaps.
    if (
        src.preset_order
        and "map_ver.bin" not in src.aux
        and "assets" not in src.gaps
        and tuple(a.maps[: len(src.preset_order)]) == src.preset_order
    ):
        src.gaps.pop("map_ver.bin", None)
    a.town.basements(a.entries, cellar)
    return a
