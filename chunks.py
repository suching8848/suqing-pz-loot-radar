"""B42 containers and placed world items. Keep unresolved coordinates optional."""

import bisect
import re
import struct
import zlib
from dataclasses import dataclass

from device_rules import placed as placed_mod
from machines import placed
from version import FORMATS

HEADER = struct.Struct(">BIIQ")
STACK = struct.Struct(">IIHB")
NAME = re.compile(rb"\x00([\x01-\x50])([a-zA-Z][\w .\-]{0,79})(?=[\x00\x01][\x00-\x10])")
# A saved column has a 64-bit floor mask, followed by the first square's erosion data.
COLUMN = re.compile(
    rb"(?=\x00\x00.[\x01-\xff].\x00\x00\x00[\x00\x01\x03\x05\x07\x09\x0b\x11\x13\x21\x23\x41\x43])", re.S
)
# The previous square ends in a four-player visibility mask. A saved non-ground
# square starts with no erosion, then a bit header encoding the object count.
# Terrain sprites use the full 32-bit range, including large roof sprite IDs.
_OBJECTS = (
    rb"(?:[\x01\x03\x05\x11\x13\x15\x21\x23\x25\x31\x33\x35\x41\x43\x45\x51\x53\x55\x61\x63\x65\x71\x73\x75]"
    rb"|[\x09\x19\x29\x39\x49\x59\x69\x79](?:\x00[\x04-\xff]|[\x01-\x7f].))"
)
# Length-prefixed "Base.*" metadata can mimic a square with nine objects.
_FIRST = rb"\x00\x01\x00(?!.Base\.|[\x11\x13\x15\x19\x31\x33\x35\x39\x71]\x00\x01\x00).{4}[\x00-\x7f]"
FLOOR = re.compile(rb"(?=[\x00-\x0f]\x00" + _OBJECTS + _FIRST + rb")", re.S)
GROUND = re.compile(rb"(?=[\x00-\x0f][\x01\x03].[\x00-\x0c]." + _OBJECTS + _FIRST + rb")", re.S)
DROP = re.compile(rb"[\x04\x06]\x01\x06")
DROP_BODY = struct.Struct(">5fIHB")
BARRICADE = re.compile(rb"\x02\x01\x1b([\x00-\x07])\x04(.{12})", re.S)


@dataclass(slots=True)
class Box:
    kind: str
    start: int
    end: int
    seen: bool
    taken: bool
    capacity: int
    items: list
    x: int | None = None
    y: int | None = None
    z: int | None = None
    group: str = "地图容器"
    extra: str = ""


def one_box(data, start, ids, check_count=True):
    """Read ItemContainer.save with all stack sizes and trailing capacity checked."""
    try:
        size = struct.unpack_from(">H", data, start)[0]
        if not 1 <= size <= 80:
            return
        p = start + 2 + size
        kind = data[start + 2 : p].decode("ascii")
        if not re.fullmatch(r"[a-zA-Z][\w .\-]{0,79}", kind):
            return
        seen, n = struct.unpack_from(">BH", data, p)
        if seen > 1 or n > 4096 or p + 3 + 16 * n + 5 > len(data):
            return
        p += 3
        items = []
        for _ in range(n):
            count, size, rid, tag = STACK.unpack_from(data, p)
            end = p + 8 + size + 4 * (count - 1)
            if not (
                1 <= count <= 100000 and size >= 8 and end + 5 <= len(data) and rid in ids and tag == 255
            ):
                return
            items.append((rid, count, p + 4))
            p = end
        taken, cap = struct.unpack_from(">BI", data, p)
        if taken > 1 or not 1 <= cap <= 100000:
            return
        if check_count and not items and (cap > 5000 or not kind[0].islower()):
            return
        return Box(kind, start, p + 5, bool(seen), bool(taken), cap, items)
    except (UnicodeError, IndexError, struct.error):
        return


def boxes_in(data, ids):
    boxes = []
    through = 0
    for m in NAME.finditer(data):
        start = m.start()
        if start <= through or m[1][0] != len(m[2]) or not 1 <= data[start - 1] <= 8:
            continue
        for _ in range(data[start - 1]):
            box = one_box(data, start, ids)
            if not box:
                break
            boxes.append(box)
            start = through = box.end
    return boxes


def world_items(data, ids, containers):
    """Read B42 WorldInventoryItem objects, never the interior of an item payload."""
    items = []
    through = 0
    k = 0
    for m in DROP.finditer(data):
        p = m.start()
        if p < through or p + 44 > len(data):
            continue
        while k < len(containers) and containers[k].end <= p:
            k += 1
        if k < len(containers) and containers[k].start <= p:
            continue
        x, y, z, dx, dy, size, rid, tag = DROP_BODY.unpack_from(data, p + 3)
        end = p + 27 + size
        if not (tag == 255 and rid in ids and size >= 8 and end + 9 <= len(data)):
            continue
        # The first three floats are placement offsets within a tile, not world XYZ.
        if not (-2 <= x <= 3 and -2 <= y <= 3 and -2 <= z <= 4 and abs(dx) <= 4096 and abs(dy) <= 4096):
            continue
        when, flags = struct.unpack_from(">dB", data, end)
        if not -1 <= when <= 1e9 or flags & ~7:
            continue
        end += 9
        if flags & 2:
            # A GameEntity stores a component count followed by sized ByteBlocks.
            if end >= len(data) or data[end] > 127:
                continue
            count = data[end]
            end += 1
            valid = True
            for _ in range(count):
                if end + 6 > len(data):
                    valid = False
                    break
                n = struct.unpack_from(">I", data, end)[0]
                if n < 2 or end + 4 + n > len(data):
                    valid = False
                    break
                end += 4 + n
            if not valid:
                continue
        through = end
        # One world object is one physical item. The per-item ID survives a
        # reordering on the same tile and avoids hiding other drops when marked.
        uid = struct.unpack_from(">I", data, p + 30)[0]
        items.append(
            Box(
                "地面散落", p, end, False, False, 0, [(rid, 1, p + 23)], group="地面散落", extra=str(uid)
            )
        )
    return items


def grid_start(d):
    h = 22 + 4 * bool(d[18] != 15 and d[19])
    h += 2 + 12 * struct.unpack_from(">H", d, h)[0]
    top, low, n = struct.unpack_from(">iii", d, h)
    if not (-32 <= low <= 0 <= top <= 31 and 0 <= n <= 1000):
        raise ValueError("区块高度或头部异常")
    return h + 12 + 9 * n, low, top


def columns(d, boxes):
    begin, lo, hi = grid_start(d)
    if lo < -8 or hi > 15:
        return []
    valid = ((1 << (hi - lo + 1)) - 1) << (lo + 32)
    cols = []
    k = 0
    for m in COLUMN.finditer(d, begin):
        p = m.start()
        if p + 13 > len(d) or (p != begin and d[p - 1] > 15):
            continue
        mask = struct.unpack_from(">Q", d, p)[0]
        if mask & ~valid or not mask & (1 << 32):
            continue
        first = d[p + 8]
        if mask & 0xFFFFFFFF:
            if first != 0 or d[p + 9] & 15 not in (0, 1, 3, 5, 9):
                continue
        elif first == 0 or d[p + 10] > 12 or (first in (1, 3) and d[p + 12] & 15 not in (0, 1, 3, 5, 9)):
            continue
        while k < len(boxes) and boxes[k].end <= p:
            k += 1
        if k < len(boxes) and boxes[k].start < p + 8:
            continue
        cols.append((p, mask))
    if len(cols) > 64:
        # A mask sometimes occurs inside an object's auxiliary data. Only
        # recover when exactly 64 columns also pass the terrain check.
        def terrain(p):
            if d[p] == 0:
                return _TERRAIN.match(d, p + 1)
            if d[p] in (1, 3):
                return _TERRAIN.match(d, p + 4)
            return erosion_end(d, p, len(d))

        cols = [(p, mask) for p, mask in cols if terrain(p + 8)]
    if (
        len(cols) != 64
        or cols[0][0] != begin
        or any(b - a < 14 for (a, _), (b, _) in zip(cols, cols[1:]))
    ):
        return []
    return cols


# For squares with erosion regions, skip the category payloads, including
# vines or cracks which may continue onto the tile above.
_EROSION = re.compile(
    rb"(?=[\x00-\x0f][\x05\x07\x09\x0b\x11\x13\x21\x23\x41\x43].[\x00-\x0c].[\x00-\x03])", re.S
)
_TERRAIN = re.compile(_OBJECTS + _FIRST, re.S)
_CATEGORY = {(0, 0): 4, (0, 1): 4, (0, 2): 3, (0, 3): 5, (1, 0): 9, (2, 0): 9, (2, 1): 12, (3, 0): 1}


def erosion_end(d, start, end):
    code = d[start] >> 2
    p = start + 4
    n = code.bit_length()
    if code == 16:
        n = d[p]
        p += 1
        if n < 5 or n > 32:
            return None
    for _ in range(n):
        if p + 4 > end:
            return None
        region, kind = d[p], d[p + 1]
        size = _CATEGORY.get((region, kind))
        if not size:
            return None
        p += 4 + (d[p + 3] >> 7) + size
        if region == 2:
            if p > end or d[p - 1] > 1:
                return None
            p += d[p - 1] * (7 if kind == 0 else 11)
    return p if p < end and _TERRAIN.match(d, p, end) else None


def single_floor(d, start, right):
    """Reject object fragments that imitate a complete one-object square."""
    header = d[start + 1]
    if header & 15 != 1 or header & 64:
        return True
    flags = d[start + 9]
    p = start + 10
    if flags & 2 and not flags & 1:
        return False
    if flags & (4 | 64):  # Variable names or a secondary object header.
        return True
    if flags & 1:
        if p >= right:
            return False
        n = 1 if flags & 2 else d[p]
        if not flags & 2:
            p += 1
        for _ in range(n):
            if p + 5 > right or d[p + 4] & ~31:
                return False
            bits = d[p + 4]
            p += 5 + (15 if bits & 2 else 0) + (4 if bits & 16 else 0)
    if flags & 8:
        p += 3
    # With no secondary header the visibility byte ends the square.
    return (
        p < right
        and d[p] <= 15
        and (p + 1 == right or d[p + 1] in (0, 1, 3, 5, 7, 9, 11, 17, 19, 33, 35, 65, 67))
    )


def floor_index(d, left, right, mask, blocked):
    """Find square starts once for a whole column, even under a pile of items."""
    levels = [i - 32 for i in range(mask.bit_length()) if mask & (1 << i)]
    depth = levels.index(0)

    def candidates(pat):
        starts = []
        for m in pat.finditer(d, left + 16, right):
            a = m.start() + 1
            k = bisect.bisect_left(blocked, (a + 9,))
            if k and blocked[k - 1][1] > a:
                continue
            if pat is FLOOR and not single_floor(d, a, right):
                continue
            if starts and a - starts[-1] < 8:
                continue
            starts.append(a)
        return starts

    upper = candidates(FLOOR)
    if not depth:
        return ([left + 8] + upper, levels) if len(upper) == len(levels) - 1 else ([], [])

    ground = candidates(GROUND)
    ground.extend(g for g in candidates(_EROSION) if erosion_end(d, g, right))
    # The last byte of a ground erosion header can also look like the
    # uninitialised erosion of an upstairs square. Do not count both.
    if len(ground) > 1:
        ground = [g for g in ground if bisect.bisect_left(upper, g) == depth - 1]
        if len(ground) > 1:
            ground = [
                g
                for g in ground
                if len(upper) - bisect.bisect_right(upper, g + 3) == len(levels) - depth - 1
            ]
    if len(ground) != 1:
        return [], []
    g = ground[0]
    below = [left + 8] + [v for v in upper if v < g]
    above = [g] + [v for v in upper if v > g + 3]
    # A bad roof or missing boundary on one side does not invalidate the
    # other side of the independently recognised ground-floor boundary.
    low = levels[:depth] if len(below) == depth else [None] * len(below)
    high = levels[depth:] if len(above) == len(levels) - depth else [None] * len(above)
    return below + above, low + high


def locate(d, boxes, cx, cy):
    try:
        cols = columns(d, boxes)
    except (ValueError, IndexError, struct.error):
        return
    if not cols:
        return
    starts = [a for a, b in cols] + [len(d)]
    blocked = [(b.start, b.end) for b in boxes]
    floors = {}
    for b in boxes:
        k = bisect.bisect_right(starts, b.start) - 1
        if not 0 <= k < 64 or b.start < starts[k] + 8 or b.end > starts[k + 1]:
            continue
        b.x, b.y = cx * 8 + k // 8, cy * 8 + k % 8
        mask = cols[k][1]
        if mask == 1 << 32:
            b.z = 0
            continue
        if k not in floors:
            floors[k] = floor_index(d, starts[k], starts[k + 1], mask, blocked)
        boundaries, levels = floors[k]
        j = bisect.bisect_right(boundaries, b.start) - 1
        if j >= 0 and (j + 1 == len(boundaries) or b.end <= boundaries[j + 1]):
            b.z = levels[j]


def decode(d, xy, ids, devices=None):
    if len(d) < 40:
        return 0, [], "空文件或截断"
    debug, ver, size, crc = HEADER.unpack_from(d)
    if size != len(d) or zlib.crc32(memoryview(d)[17:]) != crc:
        return ver, [], "长度或 CRC 错误"
    if debug or ver not in FORMATS:
        return ver, [], f"不支持的区块格式 {ver}" + (" 调试" if debug else "")
    boxes = boxes_in(d, ids)
    if b"\x04\x01\x06" in d or b"\x06\x01\x06" in d:
        drops = world_items(d, ids, boxes)
        if drops:
            # Some placed bags also contain an embedded ItemContainer.
            # Do not expose nested contents as independent room containers.
            starts = [p.start for p in drops]

            def outside(box):
                k = bisect.bisect_right(starts, box.start) - 1
                return k < 0 or box.start >= drops[k].end

            boxes = [b for b in boxes if outside(b)] + drops
    # Barricades are evidence only. They need not indicate a survivor event.
    for m in BARRICADE.finditer(d):
        hp = struct.unpack(">6h", m[2])
        if (
            min(hp) < 0
            or max(hp) == 0
            or max(hp) > 20000
            or any(b.start <= m.start() < b.end for b in boxes)
        ):
            continue
        if sum(map(bool, (any(hp[:4]), hp[4], hp[5]))) > 1:
            continue
        label = "木板" if any(hp[:4]) else "金属板" if hp[4] else "金属栅栏"
        boxes.append(Box(label, m.start(), m.end(), False, False, 0, [], group="封板线索"))
    for code, start, end, sprite in placed(d, boxes):
        boxes.append(Box(code, start, end, False, False, 0, [], group="地图设备", extra=sprite))
    if devices:
        for code, start, end, sprite in placed_mod(d, boxes, devices):
            boxes.append(Box(code, start, end, False, False, 0, [], group="地图设备", extra=sprite))
    if boxes:
        boxes.sort(key=lambda b: b.start)
        locate(d, boxes, *xy)
    return ver, boxes, ""
