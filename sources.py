"""Read only known B42 save members. Archive paths are never used as output paths."""

from __future__ import annotations
import hashlib
import os
import re
import sqlite3
import stat
import struct
import tarfile
import tempfile
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

MB = 1 << 20
DICT = ("worlddictionary.bin", "worlddictionaryreadable.lua")
AUX = {
    *DICT,
    "players.db",
    "players.db-wal",
    "players.db-journal",
    "map_basements.bin",
    "map_worldgen.bin",
    "map_meta.bin",
    "map_ver.bin",
    "mods.txt",
    "vehicles.db",
    "vehicles.db-wal",
    "vehicles.db-journal",
}
CHUNK = re.compile(r"(?:(.*?)/)?(?:map/)?(-?[0-9]{1,6})/(-?[0-9]{1,6})\.bin$", re.I)
NATIVE = re.compile(r"-?\d{1,6}$")
EXTENSIONS = (".zip", ".tar.gz", ".tgz", ".tar")


class InvalidSave(ValueError):
    pass


class NoDictionary(InvalidSave):
    pass


class Cancelled(Exception):
    pass


class ChooseWorld(InvalidSave):
    def __init__(self, choices):
        self.choices = choices
        super().__init__("压缩包里有多个世界，请选择其中一个。")


def local_saves():
    dirs = []
    for root in (
        Path.home() / "Zomboid/Saves",
        Path("D:/ProjectZomboidData/CoopClient4222/userdata/Saves"),
    ):
        if root.is_dir():
            for p in root.glob("*/*"):
                if (
                    (p / "map").is_dir()
                    and any((p / f).is_file() for f in DICT)
                    and any((p / "map").glob("*/*.bin"))
                ):
                    dirs.append(p)
    return sorted(dirs, key=lambda p: p.stat().st_mtime, reverse=True)


def limited(p, limit=64 * MB):
    if p.stat().st_size > limit:
        raise InvalidSave("文件过大，已跳过 " + p.name)
    return p.read_bytes()


def cap(name):
    if isinstance(name, str) and name.endswith(".db"):
        return 256 * MB
    if name in AUX:
        return 64 * MB
    return 16 * MB


def key_of(s):
    s = s.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    if s.startswith("/") or ":" in s or any(v in ("..", "") for v in s.split("/")):
        raise InvalidSave("压缩包包含不安全的路径，已停止读取。")
    root, _, name = s.rpartition("/")
    if name.lower() in AUX:
        return root, name.lower()
    if m := CHUNK.fullmatch(s):
        root = m[1] or ""
        # A directory containing just numeric subfolders is a standalone map.
        if root.lower() == "map":
            root = ""
        elif root.lower().endswith("/map"):
            root = root[:-4]
        return root, (int(m[2]), int(m[3]))
    return None, None


@dataclass(slots=True)
class Source:
    name: str
    aux: dict
    files: dict
    spool: object = None
    root: str = ""
    stamps: dict | None = None

    def chunks(self, skip=None):
        if self.spool is not None:
            for xy, (at, n) in self.files.items():
                if self.spool.tell() != at:
                    self.spool.seek(at)
                yield xy, self.spool.read(n)
        else:

            def readone(p):
                try:
                    return limited(p, 16 * MB)
                except (InvalidSave, OSError):
                    return b""

            it = ((k, v) for k, v in self.files.items() if not skip or k not in skip)
            from itertools import islice

            with ThreadPoolExecutor(10) as pool:
                while batch := list(islice(it, 384)):
                    yield from zip((v[0] for v in batch), pool.map(readone, (v[1] for v in batch)))


def directory(path, progress):
    base = path if (path / "map").is_dir() else path.parent if path.name.lower() == "map" else path
    folder = path / "map" if (path / "map").is_dir() else path
    files = {}
    stamps = {}
    if not folder.is_dir():
        raise InvalidSave("找不到该存档目录。")
    for idx, d in enumerate(os.scandir(folder)):
        if (
            not NATIVE.fullmatch(d.name)
            or not d.is_dir(follow_symlinks=False)
            or os.path.isjunction(d.path)
        ):
            continue
        if idx % 32 == 0:
            progress(2, f"正在索引地图 · {len(files):,} 个区块")
        for f in os.scandir(d.path):
            if (
                f.name.lower().endswith(".bin")
                and NATIVE.fullmatch(f.name[:-4])
                and f.is_file(follow_symlinks=False)
            ):
                xy = int(d.name), int(f.name[:-4])
                if xy in files:
                    raise InvalidSave("发现两个同坐标区块。")
                files[xy] = Path(f.path)
                st = f.stat(follow_symlinks=False)
                stamps[xy] = f"{st.st_mtime_ns}/{st.st_size}"
    if not files:
        raise InvalidSave("没有找到地图区块。请选择包含 map 的世界文件夹、map 目录或存档压缩包。")
    aux = {}
    for p in base.iterdir():
        name = p.name.lower()
        if name not in AUX or not p.is_file() or p.is_symlink():
            continue
        if "journal" in name or name.endswith("-wal"):
            aux[name] = bool(p.stat().st_size)
        elif p.stat().st_size <= cap(name):
            aux[name] = limited(p, cap(name))
        else:
            aux[name] = None
    return Source(base.name, aux, files, stamps=stamps)


def members(path):
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as arc:
            for m in arc.infolist():
                if m.is_dir():
                    continue
                if stat.S_ISLNK(m.external_attr >> 16):
                    continue
                yield m.filename, m.file_size, lambda: arc.open(m)
    else:
        with tarfile.open(path, mode="r|*", bufsize=512 * 1024, stream=True) as arc:
            for m in arc:
                if m.isfile():
                    yield m.name, m.size, lambda: arc.extractfile(m)


def archive(path, spool, world, progress):
    groups = defaultdict(dict)
    total = 0
    with closing(members(path)) as it:
        for i, (name, size, opener) in enumerate(it):
            if i > 1500000:
                raise InvalidSave("压缩包条目过多，请改用世界目录。")
            if i % 512 == 0:
                progress(3, f"正在读取压缩包 · {i:,} 个文件")
            root, k = key_of(name)
            if k is None or (world is not None and world != root):
                continue
            if k in groups[root]:
                raise InvalidSave("压缩包内有重复的存档文件，无法确定版本。")
            if isinstance(k, str) and ("journal" in k or k.endswith("-wal")):
                groups[root][k] = size > 0
                continue
            total += size
            if size < 0 or size > cap(k) or total > 16 * 1024 * MB:
                raise InvalidSave("存档数据超过安全读取上限，请使用解压后的世界目录。")
            with opener() as stream:
                data = stream.read(size + 1)
            if len(data) != size:
                raise InvalidSave("压缩包数据不完整，建议重新下载。")
            groups[root][k] = spool.tell(), size
            spool.write(data)
    choices = {r: sum(isinstance(k, tuple) for k in d) for r, d in groups.items()}
    choices = {r: n for r, n in choices.items() if n}
    if not choices:
        raise InvalidSave("压缩包里没有找到 map/X/Y.bin 区块。请检查是否下载了世界数据。")
    if len(choices) > 1:
        raise ChooseWorld(choices)
    root = next(iter(choices))
    aux = {}
    files = {}
    for k, value in groups[root].items():
        if isinstance(k, tuple):
            files[k] = value
        elif isinstance(value, bool):
            aux[k] = value
        else:
            spool.seek(value[0])
            aux[k] = spool.read(value[1])
    return Source(root.split("/")[-1] or path.name.split(".")[0], aux, files, spool, root)


@contextmanager
def open_save(path, progress, world=None, dictionary=None):
    path = Path(path)
    if not path.exists():
        raise InvalidSave("找不到文件，请确认存档没有被移动或删除。")
    if not path.is_dir() and not path.name.lower().endswith(EXTENSIONS):
        raise InvalidSave("可打开世界目录、map 文件夹、ZIP、TAR、TAR.GZ 或 TGZ。")
    with tempfile.SpooledTemporaryFile(max_size=32 * MB) as spool:
        src = directory(path, progress) if path.is_dir() else archive(path, spool, world, progress)
        if dictionary:
            dp = Path(dictionary)
            src.aux.update(dict.fromkeys(DICT))
            src.aux[DICT[0] if dp.suffix.lower() == ".bin" else DICT[1]] = limited(dp)
        if not any(src.aux.get(name) for name in DICT):
            raise NoDictionary(
                "地图区块没有自带物品名称。请选择同一世界的 WorldDictionary.bin 或 WorldDictionaryReadable.lua。混用其他世界的字典会错配物品。"
            )
        yield src


class Cursor:
    def __init__(self, data, pos=0):
        self.data, self.p = data, pos

    def get(self, fmt):
        s = struct.Struct(">" + fmt)
        v = s.unpack_from(self.data, self.p)
        self.p += s.size
        return v if len(v) > 1 else v[0]

    def byte(self):
        b = self.data[self.p]
        self.p += 1
        return b

    def string(self):
        n = self.get("H")
        self.p += n
        if self.p > len(self.data):
            raise InvalidSave("字符串被截断。")
        return self.data[self.p - n : self.p].decode("utf8")

    def count(self, lim):
        n = self.get("I")
        if n > lim:
            raise InvalidSave("集合大小超出范围。")
        return range(n)


def binary_dict(data):
    c = Cursor(data)
    if c.get("I") != 1:
        raise InvalidSave("未知物品字典版本。")
    c.p = 11
    mods = [c.string() for _ in c.count(32768)]
    modules = [c.string() for _ in c.count(32768)]

    def idx(arr):
        return arr[c.get("H") if len(arr) > 127 else c.byte()]

    items = {}
    for _ in c.count(65536):
        rid = c.get("H")
        full = idx(modules) + "." + c.string()
        flags = c.byte()
        mod = idx(mods) if flags & 1 else "pz-vanilla"
        if flags & 16:
            for _ in range(c.byte() if flags & 32 else 1):
                idx(mods)
        if rid in items:
            raise InvalidSave("字典含有重复 ID。")
        items[rid] = (full, mod)
    if not items or c.p >= len(data):
        raise InvalidSave("物品表为空或不完整。")
    return items


def text_dict(data):
    txt = data.decode("utf-8-sig", errors="replace").split("---- ENTITIES", 1)[0]
    rows = re.findall(
        r'registryID\s*=\s*(\d+),\s*fulltype\s*=\s*"([^"\n]+)"(?:,\s*modID\s*=\s*"([^"\n]+)")?', txt
    )
    res = {int(i): (s, m or "未知") for i, s, m in rows}
    if not res or len(res) != len(rows):
        raise InvalidSave("可读字典的记录缺失或重复。")
    return res


def dictionary_of(aux, warnings):
    variants = []
    for name, parse in zip(DICT, (binary_dict, text_dict)):
        if aux.get(name):
            try:
                variants.append(parse(aux[name]))
            except (IndexError, ValueError, struct.error) as ex:
                warnings.append(f"{name} 未能解析 · {ex}")
    if not variants:
        raise NoDictionary("无法读取物品表，请补充同一世界的有效字典。")
    if len(variants) == 2 and variants[0] != variants[1]:
        warnings.append("二进制字典与可读字典有差异，已采用二进制字典。")
    return variants[0]


def identity(src):
    gen = src.aux.get("map_worldgen.bin")
    if gen and gen.startswith(b"WGEN") and len(gen) >= 26:
        return hashlib.sha256(gen[8:26]).hexdigest()[:24]
    # Without a seed, bind notes to the dictionary as well as the world name.
    return hashlib.sha256(
        src.name.encode() + next(src.aux[k] for k in DICT if src.aux.get(k))
    ).hexdigest()[:24]


@contextmanager
def database(data):
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(data)
        db.execute("pragma trusted_schema=OFF")
        db.execute("pragma query_only=ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 32 * MB)
        budget = iter(range(400))
        db.set_progress_handler(lambda: next(budget, None) is None, 50000)
        yield db


def players_of(aux, warnings):
    result = []
    if aux.get("players.db-wal") or aux.get("players.db-journal"):
        warnings.append("角色库有未合并的日志，已跳过角色定位。请使用正常停服后的快照。")
        return result
    if not aux.get("players.db"):
        return result
    try:
        with database(aux["players.db"]) as db:
            tables = {n[0] for n in db.execute("select name from sqlite_master where type='table'")}
            for table, col in [("networkPlayers", "username"), ("localPlayers", "name")]:
                if table not in tables:
                    continue
                for name, x, y, z in db.execute(
                    f"select {col},x,y,z from {table} where isDead=0 order by id limit 512"
                ):
                    x, y, z = float(x), float(y), int(z)
                    if abs(x) < 8000000 and abs(y) < 8000000 and abs(z) < 33:
                        result.append((str(name or "角色")[:50], x, y, z))
    except (sqlite3.Error, TypeError, ValueError, OverflowError) as e:
        warnings.append("无法读取角色位置 · " + str(e))
    return result
