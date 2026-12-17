"""Resolve read-only game resources for one PZ snapshot. Never import mod scripts."""

from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from device_rules import Devices

from sources import MB, limited, server_fields
from version import CURRENT

BASE = "pz-vanilla"


def norm(s):
    return s.strip().lstrip("\\").casefold()


def unique(values):
    seen = set()
    for value in values:
        key = norm(value)
        if key and key not in seen:
            seen.add(key)
            yield value.strip().lstrip("\\")


def dirs(path):
    try:
        return sorted((p for p in path.iterdir() if p.is_dir()), key=lambda p: p.name.casefold())
    except OSError:
        return []


def libraries(game=None):
    roots = []
    if game:
        parent = game.parent.parent
        if parent.name.lower() == "steamapps":
            roots.append(parent.parent)
    if os.name == "nt":
        import winreg

        for hive, key, prop in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, key) as reg:
                    roots.append(Path(winreg.QueryValueEx(reg, prop)[0]))
            except (OSError, TypeError):
                pass
    roots.extend(
        Path(os.environ[k]) / "Steam" for k in ("ProgramFiles(x86)", "ProgramFiles") if os.environ.get(k)
    )
    roots.extend((Path("D:/steam"), Path("C:/Program Files (x86)/Steam")))
    for r in list(dict.fromkeys(roots)):
        for f in (r / "steamapps/libraryfolders.vdf", r / "config/libraryfolders.vdf"):
            try:
                raw = limited(f, 4 * MB).decode("utf-8-sig", "replace")
            except (OSError, ValueError):
                continue
            for s in re.findall(r'(?im)^\s*"(?:path|\d+)"\s*"([^"]+)"', raw):
                path = Path(s.replace("\\\\", "\\"))
                if path.is_absolute():
                    roots.append(path)
    return list(dict.fromkeys(r for r in roots if r.is_dir()))


def workshop_path(folder):
    if not folder:
        return None
    p = Path(folder)
    for option in (
        p,
        p / "108600",
        p / "content/108600",
        p / "workshop/content/108600",
        p / "steamapps/workshop/content/108600",
    ):
        if option.name == "108600" and option.is_dir():
            return option
    return None


def version(s):
    return tuple(map(int, s.split("."))) if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){0,2}", s) else ()


def fields(folder):
    try:
        text = limited(folder / "mod.info", MB).decode("utf-8-sig", "replace")
    except (OSError, ValueError):
        return {}
    return {
        k.lower(): v.strip()
        for k, v in re.findall(
            r"(?im)^[ \t]*(id|name|versionMin|versionMax|modversion)[ \t]*=[ \t]*([^\n\r]+)", text
        )
    }


@dataclass(frozen=True)
class Provider:
    mod: str
    title: str
    root: Path
    workshop: str
    branch: str
    media: tuple
    problem: str = ""
    release: str = ""

    @property
    def origin(self):
        return (
            (self.workshop or "本地")
            + " · "
            + self.branch
            + (" · " + self.release if self.release else "")
        )


def provider(root, workshop, target=CURRENT):
    folders = dirs(root)
    common = root / "common"
    branches = sorted(((version(d.name), d) for d in folders if version(d.name)), reverse=True)
    options = [p for v, p in branches if v <= target]
    options += [root] if not branches else []
    options.extend(p for v, p in branches if v > target)
    if not options:
        options = [root]
    fallback = None
    for branch in options:
        info = fields(branch) or fields(common) or fields(root)
        if not info.get("id"):
            continue
        lo = version(info.get("versionmin", ""))
        hi = version(info.get("versionmax", ""))
        issue = ""
        if (branch != root and version(branch.name) > target) or lo > target:
            issue = "需要更新的游戏分支"
        elif hi and target[: len(hi)] > hi:
            issue = "已超出声明的游戏版本"
        media = tuple(dict.fromkeys(d / "media" for d in (common, branch) if (d / "media").is_dir()))
        item = Provider(
            info["id"],
            info.get("name", ""),
            root,
            workshop,
            branch.name if branch != root else "根目录",
            media,
            issue,
            info.get("modversion", ""),
        )
        if not issue:
            return item
        if fallback is None:
            fallback = item
    return fallback


def providers(game, workshop="", target=CURRENT):
    custom = workshop_path(workshop)
    shelves = ([custom] if custom else []) + [
        r / "steamapps/workshop/content/108600" for r in libraries(game)
    ]
    if game:
        shelves.append(game.parent.parent / "workshop/content/108600")
    roots = [(Path.home() / "Zomboid/mods", "")]
    for shelf in dict.fromkeys(shelves):
        roots.extend((item / "mods", item.name) for item in dirs(shelf) if item.name.isdecimal())
    seen = set()
    for shelf, wid in roots:
        for folder in dirs(shelf):
            if folder in seen:
                continue
            seen.add(folder)
            choice = provider(folder, wid, target)
            if choice:
                yield choice


@dataclass
class Match:
    mod: str
    selected: Provider | None
    candidates: tuple
    status: str
    note: str = ""

    @property
    def duplicate(self):
        return len(self.candidates) > 1


@dataclass
class Profile:
    source: str = "世界字典推断"
    config: str = ""
    order: tuple = ()
    workshop: tuple = ()
    maps: tuple = ()
    owners: dict = field(default_factory=dict)
    removed: set = field(default_factory=set)
    rows: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    workshop_path: str = ""
    game: Path | None = None
    history: Counter = field(default_factory=Counter)
    devices: Devices | tuple = ()
    target: tuple[int, int, int] = CURRENT

    @property
    def branch_label(self):
        return "B" + ".".join(map(str, self.target))

    @property
    def active(self):
        return {norm(m) for m in self.order}

    @property
    def media(self):
        return [p for r in self.rows if r.selected for p in r.selected.media]

    @property
    def missing(self):
        return sum(r.status in ("本机缺少", "版本不符", "来源不符") for r in self.rows)

    @property
    def duplicate_count(self):
        return sum(r.duplicate for r in self.rows)

    @property
    def selected(self):
        return sum(r.selected is not None for r in self.rows)

    def counts(self):
        return dict(
            source=self.source,
            resource_branch=self.branch_label,
            expected=len(self.order),
            matched=self.selected,
            missing=self.missing,
            duplicates=self.duplicate_count,
            removed_ids=len(self.removed),
            historical_qty=sum(self.history.values()),
            device_rules=len(self.devices),
            statuses=dict(Counter(r.status for r in self.rows)),
        )


def server_path(name):
    if re.fullmatch(r"[\w .()-]{1,150}", name):
        return Path.home() / "Zomboid/Server" / (name + ".ini")


def read_server(path):
    return server_fields(limited(path, 2 * MB))


def parse_list(data):
    if not data:
        return None
    text = data.decode("utf-8-sig", "replace")
    section = re.search(r"(?is)\bmods\s*\{([^{}]*)\}", text)
    if not section:
        return None
    block = section[1]
    mods = list(unique(re.findall(r"(?im)(?:^|,)\s*mod\s*=\s*([^\r\n]+?)(?=,\s*mod\s*=|,?\s*$)", block)))
    if not mods and block.strip():
        return None
    return mods


def bind(src, uid, ids, removed, prefs, saved_maps):
    """A config is evidence only for the current world. Do not infer utility mods from the dictionary."""
    profile = Profile(removed=removed, workshop_path=prefs.get("workshop", ""))
    profile.owners = {
        norm(m): m
        for rid, (_, m) in ids.items()
        if rid not in removed and norm(m) not in (BASE, "未知", "")
    }
    mods = parse_list(src.aux.get("mods.txt"))
    settings = prefs.get("server_files", {})
    manual = settings.get(uid) if isinstance(settings, dict) else None
    cfg = {}
    origin = ""
    if manual and manual != "-":
        path = Path(manual)
        origin = "手动关联"
    elif src.server and not manual:
        path = None
        cfg = src.server
        origin = "包内配置"
    elif mods is None and not manual and (profile.owners or not saved_maps):
        path = server_path(src.name)
        origin = "本机同名预设"
    else:
        path = None
    if path and (manual or path.is_file()):
        try:
            cfg = read_server(path)
            if not cfg:
                raise ValueError("没有可用的 Mods、Map 或 WorkshopItems 字段")
        except (OSError, ValueError):
            profile.notes.append("服务器配置不可读取，请重新关联。")
            src.gaps["mods"] = "服务器配置不可用"
    configured = list(unique(cfg.get("mods", ())))
    declared = {norm(m) for m in configured}
    if cfg:
        wrong = profile.owners.keys() - declared
        if origin == "本机同名预设" and configured and not profile.owners and mods is None:
            profile.notes.append("字典没有可比对的模组来源，已跳过本机同名预设。可手动关联服务器配置。")
            cfg = {}
            configured = []
        elif wrong or (mods is not None and configured and declared != {norm(m) for m in mods}):
            profile.notes.append(
                f"{origin}与存档不匹配，已停用该配置。未覆盖 {len(wrong)} 个当前物品来源。"
            )
            src.gaps["mods"] = "配置与存档不匹配"
            cfg = {}
            configured = []
        else:
            profile.config = origin
            if not saved_maps:
                profile.maps = tuple(cfg.get("map", ()))
    if mods is not None:
        profile.source = "存档 mods.txt"
        profile.order = tuple(mods)
    elif configured:
        profile.source = origin
        profile.order = tuple(configured)
    else:
        # Stable first appearance, never the load order of another user's game.
        profile.order = tuple(profile.owners.values())
        if profile.order or "mods.txt" in src.aux:
            src.gaps.setdefault("mods", "未取得可用的启用名单")
            profile.notes.append("仅按物品来源尝试匹配。纯翻译、地图和工具模组可能不在字典中。")
        elif any(m == "未知" for _, m in ids.values()):
            src.gaps.setdefault("mods", "物品来源未知")
        else:
            profile.source = "未发现模组物品"
    profile.workshop = tuple(x for x in cfg.get("workshopitems", ()) if x.isdecimal())
    if profile.owners.keys() - profile.active:
        src.gaps["mods"] = "启用名单与字典不一致"
        profile.notes.append("未列入启用名单的来源保留物品记录，不从本机加载相应模组。")
    if profile.workshop_path and not workshop_path(profile.workshop_path):
        src.gaps["mods"] = "指定的工坊目录不可用"
    return profile


def match(profile, options, src):
    candidates = defaultdict(list)
    for p in options:
        candidates[norm(p.mod)].append(p)
    allowed = {wid: i for i, wid in enumerate(profile.workshop)}
    for mod in profile.order:
        found = candidates.get(norm(mod), [])
        candidates_here = [p for p in found if not allowed or p.workshop in allowed]
        valid = [p for p in candidates_here if not p.problem]
        if valid:
            # Stable tie-break. An explicitly supplied library is searched first.
            best = min(valid, key=lambda p: allowed.get(p.workshop, 0))
            row = Match(
                mod,
                best,
                tuple(found),
                "已匹配" if len(found) == 1 else "重复来源",
                "按工坊清单及库优先级选取"
                if allowed and len(found) > 1
                else "优先本地版本，其次按库顺序选取"
                if len(found) > 1
                else "",
            )
        elif candidates_here:
            row = Match(mod, None, tuple(found), "版本不符", candidates_here[0].problem)
        elif found:
            row = Match(mod, None, tuple(found), "来源不符", "候选不在此服务器的 WorkshopItems 中")
        else:
            row = Match(mod, None, (), "本机缺少", "未在已发现的模组目录找到")
        profile.rows.append(row)
    for key in sorted(profile.owners.keys() - profile.active):
        profile.rows.append(
            Match(profile.owners[key], None, (), "名单外物品", "保留物品和坐标，不加载本机资源")
        )
    if profile.missing:
        src.gaps.setdefault("mods", f"{profile.missing} 个模组资源不可用")
    if profile.duplicate_count:
        profile.notes.append(f"{profile.duplicate_count} 个 Mod ID 有多个候选。选中行可查看选用的来源。")
