"""Explain which results can be trusted for the currently selected save."""

from atlas import map_list

FEATURES = {
    "mods": (
        "模组资源",
        "查看底栏“模组兼容”，检查启用名单、服务器配置和工坊目录。可识别的物品 ID 和坐标仍会保留。",
    ),
    "rules": ("设备规则", "自定义规则未能载入，内置设备识别仍可用。请在设置中检查 JSON 文件。"),
    "source": ("存档来源", "存档路径暂时不可用或内容无法读取。请核对原目录或压缩包。"),
    "dictionary": (
        "物品字典",
        "找不到可用的 WorldDictionary.bin 或 WorldDictionaryReadable.lua，无法更新。",
    ),
    "vehicles.db": ("车内物资", "车辆位置和车内物资未读取或仅部分可用。"),
    "players.db": ("角色位置", "角色位置不可用。可在地图右键设置参照点。"),
    "map_basements.bin": ("地下室入口", "缺少动态地下室房间与入口线索。区块中已知的负数楼层仍可用。"),
    "map_meta.bin": ("建筑探索", "无法核对建筑到访和探索状态。符合木板封挡条件的住宅仍会列为“可能”。"),
    "map_ver.bin": (
        "地图顺序",
        "未能完整核对地图顺序。可在“模组兼容”关联同一世界的服务器 INI，检查本机地图是否齐全。",
    ),
    "map_worldgen.bin": ("世界标识", "已改用世界名与字典匹配标记。更名或更换字典会影响标记与对比。"),
    "map": ("部分区块", "缺失、损坏或不支持的区块无法读取，该处物资和设备可能缺失。"),
    "assets": ("地图资源", "本机地图资源不全，底图与建筑匹配可能受影响。"),
}


def inspect_source(src):
    missing = {}
    for name in FEATURES:
        if name in ("map", "assets", "dictionary", "source", "mods", "rules"):
            continue
        data = src.aux.get(name)
        if name not in src.aux:
            missing[name] = "未提供"
        elif data is None:
            missing[name] = "超过读取上限"
        elif not data:
            missing[name] = "文件为空"
        elif name.endswith(".db") and (src.aux.get(name + "-wal") or src.aux.get(name + "-journal")):
            missing[name] = "写入日志未合并"
        elif name == "map_worldgen.bin" and (not data.startswith(b"WGEN") or len(data) < 26):
            missing[name] = "无法识别"
        elif name == "map_ver.bin" and not map_list(src.aux):
            missing[name] = "无法识别"
    return missing


def preset_title(w):
    label = w.profile.config if w.profile and w.profile.config else "本机同名预设"
    return f"地图顺序来自{label}  ·  {len(w.preset_order)} 项"


def preset_notes(w):
    if not w.preset_order:
        return []
    reason = (
        "存档未提供 map_ver.bin" if "map_ver.bin" not in w.gaps else "未能从 map_ver.bin 读取地图顺序"
    )
    file = w.name + ".ini" if w.profile and w.profile.config == "本机同名预设" else "关联的服务器配置"
    return [
        preset_title(w),
        f"{reason}，已使用 {file} 的地图设置。请确认与服务器配置一致。",
    ]


def can_ignore_preset(w, pending=None):
    # A pending refresh refers to a different snapshot. Never mute its warnings.
    return bool(w.preset_order and not w.gaps and not pending)


def preset_ignored(w, prefs):
    saved = prefs.get("ignored_map_orders", {})
    return isinstance(saved, dict) and saved.get(w.uid) == [w.name, *w.preset_order]


def set_preset_ignored(w, prefs, ignored):
    if not can_ignore_preset(w):
        return
    if not isinstance(prefs.get("ignored_map_orders"), dict):
        prefs["ignored_map_orders"] = {}
    saved = prefs["ignored_map_orders"]
    if ignored:
        saved[w.uid] = [w.name, *w.preset_order]
    else:
        saved.pop(w.uid, None)


def summary(gaps):
    affected = [FEATURES[k][0] for k in FEATURES if k in gaps]
    if not affected:
        return ""
    labels = "、".join(affected[:3])
    if len(affected) > 3:
        labels += f"等 {len(affected)} 项"
    if gaps.keys() <= {"mods", "assets", "rules"}:
        return f"本机资源待核对   ·   {labels}受影响"
    return f"数据不全   ·   {labels}受影响"


def guidance(gaps):
    if not gaps:
        return []
    lines = [summary(gaps), "以下内容未读到或仅能部分读取。空结果不代表该处没有物品或设备。"]
    for k, reason in gaps.items():
        name = {"assets": "本机地图", "mods": "模组资源", "rules": "设备规则"}.get(k, k)
        lines.append(f"• {name}（{reason}）  {FEATURES[k][1]}")
    unsupported = {k for k, reason in gaps.items() if "不支持" in reason}
    if unsupported:
        lines.append("雷达暂不支持上述格式，重新选择同一目录无法补齐。请使用适配该格式的雷达版本。")
    if gaps.keys() - unsupported - {"assets", "mods", "rules"}:
        lines.append(
            "建议打开退出游戏或停服后的完整世界目录或备份。让配套文件与 map 文件夹同级，使用同一世界、同一时刻的数据。"
        )
        lines.append("原目录补齐后按 F5，压缩包需重新打包并打开。请勿混用其他存档的字典或数据库。")
    if "assets" in gaps:
        lines.append("在设置中指定含 media 的游戏目录，核对本机地图模组后刷新。")
    return lines
