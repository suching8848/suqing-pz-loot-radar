"""Read item icon references and atlases from the user's own installation, on demand."""

import re
import struct
from collections import OrderedDict

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QPixmap

import atlas
from look import icon
from sources import MB, limited

MODULE = re.compile(rb"\bmodule\s+([\w.]+)\s*\{", re.I)
ITEM = re.compile(rb"\bitem\s+([A-Za-z0-9_.\-]+)\s*\{([^{}]{0,60000})", re.I)
ICON = re.compile(rb"(?:^|[,\n\r])\s*(?:Icon|IconsForTexture)\s*=\s*([A-Za-z0-9_.\-]+)", re.I)


def scripts(media):
    root = media / "scripts"
    if not root.is_dir():
        return
    if (root / "generated/items").is_dir():
        root = root / "generated/items"
    for path in root.rglob("*.txt"):
        try:
            raw = limited(path, 10 * MB)
        except (ValueError, OSError):
            continue
        if b"icon" not in raw.lower():
            continue
        raw = re.sub(rb"/\*.*?\*/|//[^\r\n]*", b"", raw, flags=re.S)
        mods = list(MODULE.finditer(raw))
        for n, m in enumerate(mods):
            prefix = m[1].decode() + "."
            for item in ITEM.finditer(
                raw, m.end(), mods[n + 1].start() if n + 1 < len(mods) else len(raw)
            ):
                if match := ICON.search(item[2]):
                    name = match[1].decode().lower()
                    if name not in ("none", "null", "question"):
                        yield prefix + item[1].decode(), name


def pack_index(path):
    data = limited(path, 32 * MB)
    magic, version, pages = struct.unpack_from("<4sII", data)
    if magic != b"PZPK" or version != 1 or pages > 1024:
        return
    pos = 12

    def length():
        nonlocal pos
        n = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        return n

    def string():
        nonlocal pos
        size = length()
        if size > 4096:
            raise ValueError("invalid texture name")
        pos += size
        return data[pos - size : pos].decode("utf8", "replace")

    for _ in range(pages):
        string()
        count = length()
        length()
        regions = []
        if count > 250000:
            raise ValueError("invalid region count")
        for _ in range(count):
            name = string().lower()
            x, y, w, h, ox, oy, tw, th = struct.unpack_from("<8i", data, pos)
            pos += 32
            if name.startswith("item_") and 0 < w <= 256 and 0 < h <= 256:
                regions.append((name[5:], (x, y, w, h)))
        size = length()
        if pos + size > len(data) or data[pos : pos + 4] != b"\x89PNG":
            return
        for key, r in regions:
            yield key, (path, pos, size, r)
        pos += size


class LocalArt:
    def __init__(self):
        self.failed = set()
        self.keys = {}
        self.files = {}
        self.sheet_bytes = 0
        self.images = OrderedDict()
        self.pix = OrderedDict()

    def prepare(self, game, items, progress):
        if not game or not (game / "media").is_dir():
            return
        for f in ("UI", "UI2", "IconsMoveables"):
            try:
                self.files.update(pack_index(game / "media/texturepacks" / (f + ".pack")))
            except (ValueError, OSError, struct.error):
                pass
        items = list(items)
        known = {item.code for item in items}
        mods = {item.mod.casefold() for item in items}
        branches = {}
        for media in atlas.mod_dirs(game):
            root = media.parent.parent if atlas.version(media.parent) >= (0,) else media.parent
            branches.setdefault(root, []).append(media)
        roots = [game / "media"]
        for idx, dirs in enumerate(branches.values()):
            if idx % 32 == 0:
                progress(99, "匹配本机模组")
            for media in reversed(dirs):
                try:
                    info = limited(media.parent / "mod.info", MB).decode("utf-8-sig", "replace")
                except (OSError, ValueError):
                    continue
                if m := re.search(r"(?im)^\s*id\s*=\s*([^\n\r]+)", info):
                    if m[1].strip().casefold() in mods:
                        roots.extend(reversed(dirs))
                    break
        for index, media in enumerate(roots):
            if index % 4 == 0:
                progress(99, f"读取本机物品图标 · {index} / {len(roots)}")
            for code, key in scripts(media):
                if code in known:
                    self.keys.setdefault(code, key)
            folder = media / "textures"
            if folder.is_dir():
                for file in folder.glob("item_*.png"):
                    self.files.setdefault(file.stem[5:].lower(), (file, 0, 0, None))
        for code in known:
            self.keys.setdefault(code, code.split(".", 1)[-1].lower())

    def resolve(self, code):
        name = self.keys.get(code, "")
        return self.files.get(name) or self.files.get(name.removeprefix("item_"))

    def item(self, item):
        # Only called from the GUI thread. Keep a bounded number of texture pages and pixmaps.
        if item.code in self.pix:
            self.pix.move_to_end(item.code)
            return self.pix[item.code]
        ref = self.resolve(item.code)
        pic = None
        if ref:
            try:
                path, pos, n, rect = ref
                if not n:
                    img = QImage.fromData(limited(path, 2 * MB))
                else:
                    pair = (path, pos)
                    if pair not in self.images:
                        with path.open("rb") as f:
                            f.seek(pos)
                            self.images[pair] = QImage.fromData(f.read(n))
                        self.sheet_bytes += self.images[pair].sizeInBytes()
                        while len(self.images) > 1 and self.sheet_bytes > 28 * MB:
                            _, old = self.images.popitem(last=False)
                            self.sheet_bytes -= old.sizeInBytes()
                    self.images.move_to_end(pair)
                    sheet = self.images[pair]
                    img = sheet.copy(*rect) if not sheet.isNull() else sheet
                if not img.isNull():
                    if max(img.width(), img.height()) > 96:
                        img = img.scaled(
                            96,
                            96,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    pic = QPixmap.fromImage(img)
            except (OSError, ValueError):
                pass
        if not pic:
            self.failed.add(item.code)
            pic = icon(
                ("star", "file", "settings", "folder", "plus", "layers", "star", "smallmap")[item.kind],
                "#64ac98",
                32,
            ).pixmap(QSize(36, 36))
        self.pix[item.code] = pic
        if len(self.pix) > 384:
            self.pix.popitem(last=False)
        return pic
