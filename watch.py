"""Read-only change detection. A refresh is published only for a stable snapshot."""

from dataclasses import dataclass
from pathlib import Path

from sources import Revision, InvalidSave, revision


class WorldChanged(InvalidSave):
    pass


class PendingWrite(Exception):
    def __init__(self, reason, gaps=None):
        super().__init__(reason)
        self.gaps = gaps


@dataclass
class Watch:
    # A probe only walks directory metadata. Two agreeing probes are required
    # before running the more expensive scan against the existing chunk cache.
    pending: Revision | None = None

    def observe(self, current, seen):
        if seen.busy:
            self.pending = None
            return "busy"
        if seen.digest == current.digest:
            self.pending = None
            return "same"
        if seen != self.pending:
            self.pending = seen
            return "settle"
        return "scan"

    def validate(self, old, new, after):
        if new.revision.busy or after.busy:
            raise PendingWrite("数据库仍有未合并的写入，暂时保留上次结果。")
        if not (self.pending == new.revision == after):
            raise PendingWrite("读取期间存档仍在变化，稍后重新检查。")
        if new.gaps.keys() - old.gaps.keys():
            raise PendingWrite("扫描时有数据缺失，请查看缺项提示。", new.gaps)
        if new.uid != old.uid or new.root != old.root:
            raise WorldChanged("该路径已指向其他世界，按 F5 确认重新读取。")
        if lost := old.chunks - new.chunks:
            raise PendingWrite(
                "本次可用区块变少，保留上次结果。", dict(new.gaps, map=f"少了 {len(lost):,} 个可用区块")
            )
        if new.skipped:
            raise PendingWrite("区块校验未通过，保留上次结果。可用 F5 手动检查。", new.gaps)
        if old.players and not new.players and any("角色库" in s for s in new.warnings):
            raise PendingWrite("角色库暂时不可读，保留上次结果。")
        if old.has_vehicles and not new.has_vehicles and any("车辆" in s for s in new.warnings):
            raise PendingWrite("车辆库暂时不可读，保留上次结果。")
        return new


def refresh_snapshot(old, target, prefs, cache, progress):
    """Run on the background thread. A failed refresh never mutates the open world."""
    from radar import analyze

    new = analyze(Path(old.path), prefs, progress, old.root or None, old.dictionary or None, cache)
    after = revision(old.path, old.dictionary, progress)
    return Watch(target).validate(old, new, after)
