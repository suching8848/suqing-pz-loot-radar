"""B42 container decoder. Locations are deliberately optional at both resolutions."""

import bisect
import re
import struct
import zlib
from dataclasses import dataclass

HEADER = struct.Struct(">BIIQ")
STACK = struct.Struct(">IIHB")
NAME = re.compile(rb"\x00([\x01-\x50])([a-zA-Z][\w .\-]{0,79})(?=[\x00\x01][\x00-\x10])")
# A saved column has a 64-bit floor mask, followed by the first square's erosion data.
COLUMN = re.compile(
    rb"(?=\x00\x00.[\x01-\xff].\x00\x00\x00[\x00\x01\x03\x05\x07\x09\x0b\x11\x13\x21\x23\x41\x43])", re.S
)
# Floors above and below ground have uninitialised erosion and a first floor object.
FLOOR = re.compile(
    rb"(?=[\x00-\x0f]\x00(?:[\x01\x03\x05\x11\x13\x15\x21\x23\x25\x31\x33\x35\x41\x43\x45\x51\x53\x55\x61\x63\x65\x71\x73\x75]|[\x09\x19\x29\x39\x49\x59\x69\x79]\x00[\x04-\xff])\x00\x01\x00[\x00-\x0f])"
)
GROUND = re.compile(
    rb"(?=[\x00-\x0f][\x01\x03].[\x00-\x0c].(?:[\x01\x03\x05\x11\x13\x15\x21\x23\x25\x31\x33\x35\x41\x43\x45\x51\x53\x55\x61\x63\x65\x71\x73\x75]|[\x09\x19\x29\x39\x49\x59\x69\x79]\x00[\x04-\xff])\x00\x01\x00\x00)",
    re.S,
)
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


def grid_start(d):
    h = 22 + 4 * bool(d[18] != 15 and d[19])
    h += 2 + 9 * struct.unpack_from(">H", d, h)[0]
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
        if p != begin and d[p - 1] > 15:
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
    if (
        len(cols) != 64
        or cols[0][0] != begin
        or any(b - a < 17 for (a, _), (b, _) in zip(cols, cols[1:]))
    ):
        return []
    return cols


def floor_at(d, left, right, mask, point, blocked):
    if mask == 1 << 32:
        return 0
    levels = [i - 32 for i in range(mask.bit_length()) if mask & (1 << i)]

    def candidates(pat):
        starts = []
        for m in pat.finditer(d, left + 16, right):
            a = m.start() + 1
            if any(u <= a < v or (a < u < min(a + 9, right)) for u, v in blocked):
                continue
            if starts and a - starts[-1] < 8:
                continue
            starts.append(a)
        return starts

    upper = candidates(FLOOR)
    if levels[0] < 0:
        ground = candidates(GROUND)
        if len(ground) != 1:
            return None
        g = ground[0]
        if point < g:
            under = [v for v in upper if v < g]
            if len(under) != levels.index(0) - 1:
                return None
            return levels[bisect.bisect_right(under, point)]
        upper = [v for v in upper if v > g]
    levels = levels[levels.index(0) :]
    if len(upper) != len(levels) - 1:
        return None
    return levels[bisect.bisect_right(upper, point)]


def locate(d, boxes, cx, cy):
    try:
        cols = columns(d, boxes)
    except (ValueError, IndexError, struct.error):
        return
    if not cols:
        return
    starts = [a for a, b in cols] + [len(d)]
    blocked = [(b.start, b.end) for b in boxes]
    for b in boxes:
        k = bisect.bisect_right(starts, b.start) - 1
        if not 0 <= k < 64 or b.start < starts[k] + 8 or b.end > starts[k + 1]:
            continue
        b.x, b.y = cx * 8 + k // 8, cy * 8 + k % 8
        b.z = floor_at(d, starts[k], starts[k + 1], cols[k][1], b.start, blocked)


def decode(d, xy, ids):
    if len(d) < 40:
        return 0, [], "空文件或截断"
    debug, ver, size, crc = HEADER.unpack_from(d)
    if size != len(d) or zlib.crc32(memoryview(d)[17:]) != crc:
        return ver, [], "长度或 CRC 错误"
    if debug or ver not in (249, 250, 251):
        return ver, [], f"不支持的区块格式 {ver}" + (" 调试" if debug else "")
    boxes = boxes_in(d, ids)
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
    if boxes:
        boxes.sort(key=lambda b: b.start)
        locate(d, boxes, *xy)
    return ver, boxes, ""
