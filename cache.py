"""Chunk cache. It stores only parsed results, never opaque save data or executable objects."""

import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager

from chunks import Box, decode
from sources import InvalidSave
from version import FORMATS

# Keep 253 payloads out of the older reader, which trusts cache hits.
SCHEMA = 9


def unpack(raw):
    return [Box(*row) for row in json.loads(raw)] if raw else []


def pack(boxes):
    return (
        json.dumps(
            [[getattr(b, f) for f in Box.__slots__] for b in boxes],
            separators=(",", ":"),
            ensure_ascii=False,
        )
        if boxes
        else ""
    )


@contextmanager
def store(folder, uid, ids, reset, device_key=""):
    if not folder:
        yield None
        return
    folder.mkdir(exist_ok=True, parents=True)
    key = hashlib.sha256(str(SCHEMA).encode())
    if device_key:
        key.update(("devices-1:" + device_key).encode())
    for rid, (code, mod) in sorted(ids.items()):
        key.update(f"{rid}={code}\0{mod}\n".encode())
    with closing(
        sqlite3.connect(folder / (uid + "-" + key.hexdigest()[:12] + ".sqlite3"), timeout=8)
    ) as db:
        db.execute("pragma trusted_schema=OFF")
        db.execute(
            "create table if not exists chunks (cx integer,cy integer,stamp text, hash blob,ver integer, payload text,primary key(cx,cy)) without rowid"
        )
        with db:
            if reset:
                db.execute("delete from chunks")
            yield db


def scan_map(source, ids, progress, db):
    versions = Counter()
    errors = Counter()
    total = len(source.files)
    seen = set()
    found = []
    old = {}
    same = 0

    def update(n):
        progress(6 + int(65 * n / total), f"分析区块 · {n:,} / {total:,}   已复用 {same:,}")

    if db:
        for x, y, stamp, h, v, raw in db.execute("select * from chunks"):
            xy = x, y
            if xy not in source.files or v not in FORMATS:
                continue
            if source.stamps and stamp and source.stamps.get(xy) == stamp:
                seen.add(xy)
                versions[v] += 1
                if raw:
                    found.append((xy, unpack(raw)))
                same += 1
                if same % 2048 == 0:
                    update(same)
            else:
                old[xy] = (h, v, raw)
    missing = total - len(seen)
    batch = []
    for i, (xy, d) in enumerate(source.chunks(seen)):
        if i % max(128, min(1024, missing // 100)) == 0:
            update(total - missing + i)
        digest = hashlib.blake2b(d, digest_size=16).digest() if db else None
        prior = old.pop(xy, None)
        if prior and prior[0] == digest:
            _, v, raw = prior
            boxes = unpack(raw)
            same += 1
        else:
            v, boxes, error = decode(d, xy, ids, source.profile.devices if source.profile else None)
            if error:
                errors[error] += 1
                if db:
                    db.execute("delete from chunks where cx=? and cy=?", xy)
                continue
            raw = pack(boxes) if db else ""
        versions[v] += 1
        if boxes:
            found.append((xy, boxes))
        seen.add(xy)
        if db and (not prior or prior[0] != digest or source.stamps):
            batch.append((*xy, source.stamps.get(xy) if source.stamps else "", digest, v, raw))
            if len(batch) >= 2048:
                db.executemany("insert or replace into chunks values(?,?,?,?,?,?)", batch)
                batch.clear()
    if batch:
        db.executemany("insert or replace into chunks values(?,?,?,?,?,?)", batch)
    if not seen:
        raise InvalidSave("没有可用的 B42 区块。" + "、".join(f"{k} × {n}" for k, n in errors.items()))
    return found, seen, versions, errors, same
