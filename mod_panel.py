"""Per-world resource diagnostics. Public CSV columns never contain local paths."""

from collections import Counter
import csv
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
)

from look import btn, col, row, txt
from modmatch import read_server
from radar import safe
from views import combo


def overview(p):
    return f"{p.source}    ·    已匹配 {p.selected} / {len(p.order)}    ·    不可用 {p.missing}    ·    重复来源 {p.duplicate_count}"


def diagnostics(w):
    p = w.profile
    return [
        overview(p),
        f"字典标为已移除的物品有 {len(p.removed)} 种，其中发现 {sum(p.history.values()):,} 件历史记录，已从物资统计排除。",
        f"本次启用 {len(p.devices)} 条模组设备规则。可在底栏「模组兼容」查看来源和明细。",
        *p.notes,
    ]


@dataclass
class Line:
    fields: tuple
    detail: str
    tags: tuple
    search: str = ""


def lines_for(w):
    p = w.profile
    for r in p.rows:
        chosen = r.selected
        first = chosen or next(iter(r.candidates), None)
        fields = (r.status, r.mod, first.title if first else "", chosen.origin if chosen else "未加载")
        details = [r.note] if r.note else []
        for c in r.candidates:
            details.append(
                ("选用" if c is chosen else "候选")
                + "  ·  "
                + c.origin
                + "  "
                + c.title
                + ("  ·  " + c.problem if c.problem else "")
                + "\n"
                + str(c.root)
            )
        tags = ["all", "ok" if chosen else "bad"]
        if r.duplicate:
            tags.append("dup")
        if not chosen:
            tags.append(r.status)
        yield Line(
            fields,
            "\n".join(details),
            tuple(tags),
            " ".join(c.origin + " " + c.title for c in r.candidates),
        )
    for rid in sorted(p.removed, key=lambda i: (-p.history[i], i)):
        code, owner = w.ids[rid]
        n = p.history[rid]
        yield Line(
            ("历史残留", owner, code, f"{n:,} 件" if n else "无实物记录"),
            f"字典编号 {rid}    ·    {code}\n存档标记为已移除，地图、车辆和地面中读到 {n:,} 件。不会计入可搜刮物资。",
            ("history",),
        )
    if p.devices:
        found = Counter(m.full_id for m in w.machines.values() if m.mod)
        for code, name in p.devices.titles.items():
            yield Line(
                ("设备规则", p.devices.owners[code], name, code),
                f"{code}    ·    识别到 {found[code]} 个点位\n设备页可按名称、实体 ID 或模组 ID 查找。未生成的区块与不符合规则的设备无法统计。",
                ("devices",),
            )


def export_lines(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("状态", "模组 ID", "名称或物品 ID", "来源或明细"))
        for line in rows:
            writer.writerow(map(safe, line.fields))


def link_server(prefs, uid, path):
    files = dict(prefs.get("server_files", {}))
    if path:
        files[uid] = path
    else:
        files.pop(uid, None)
    prefs["server_files"] = files


class ModPanel(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("模组兼容  ·  " + parent.w.name)
        self.resize(890, 610)
        self.w = parent.w
        p = self.w.profile
        self.server = parent.prefs.get("server_files", {}).get(self.w.uid, "")
        self.rows = list(lines_for(self.w))
        layout = col(self, 18, 10)
        layout.addWidget(txt(overview(p), "title", True))
        hint = (
            "字典只记录部分来源，无法还原全部启用项和顺序。"
            if p.source == "世界字典推断"
            else f"按本机文件和 {p.branch_label} 兼容分支匹配，无法验证服务器的具体模组版本。"
        )
        layout.addWidget(
            txt(hint + " 缺资源时仍可按 ID 搜索和导出，找不到时请重置筛选并选择全部评级。", "sub", True)
        )
        self.filter = combo(
            [
                (title + "  " + str(sum(tag in r.tags for r in self.rows)), tag)
                for title, tag in (
                    ("全部来源", "all"),
                    ("需处理", "bad"),
                    ("已匹配", "ok"),
                    ("重复来源", "dup"),
                    ("本机缺少", "本机缺少"),
                    ("版本不符", "版本不符"),
                    ("来源不符", "来源不符"),
                    ("名单外物品", "名单外物品"),
                    ("历史残留", "history"),
                    ("设备规则", "devices"),
                )
            ]
        )
        self.filter.setMinimumWidth(156)
        self.filter.setMaximumWidth(212)
        self.find = QLineEdit()
        self.find.setClearButtonEnabled(True)
        self.find.setPlaceholderText("搜索名称、Mod ID、工坊编号或物品 ID")
        self.total = txt("", "data")
        self.export = btn("导出 CSV")
        self.export.clicked.connect(self.write)
        layout.addLayout(row(self.filter, self.find, self.total, self.export))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["状态", "模组 ID", "名称 / 物品 ID", "来源 / 明细"])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setMinimumHeight(125)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(0, 120)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.currentCellChanged.connect(self.show_detail)
        layout.addWidget(self.table, 1)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFixedHeight(95)
        layout.addWidget(self.detail)
        associate = btn("关联服务器 INI")
        associate.clicked.connect(self.associate)
        auto = btn("自动识别")
        auto.setEnabled(bool(self.server))
        auto.clicked.connect(lambda: self.change(""))
        disable = btn("停用预设")
        disable.setEnabled(self.server != "-")
        disable.clicked.connect(lambda: self.change("-"))
        state = (
            "已停用预设"
            if self.server == "-"
            else ("手动关联 · " + Path(self.server).name if self.server else "自动识别")
        )
        status = txt("当前世界  ·  " + state + "    存档内的 mods.txt 和地图顺序优先。", "sub", True)
        status.setToolTip(
            self.server if self.server not in ("", "-") else "仅影响当前世界的服务器配置匹配。"
        )
        layout.addWidget(status)
        settings = btn("资源设置")
        settings.clicked.connect(lambda: self.done(3))
        close = btn("关闭", "", "", "teal")
        close.clicked.connect(self.reject)
        layout.addLayout(row(associate, auto, disable, 1, settings, close))
        for b in (associate, auto, disable, settings, close, self.export):
            b.setAutoDefault(False)
        self.filter.currentIndexChanged.connect(self.select)
        self.find.textChanged.connect(self.select)
        self.select()

    def select(self):
        term = self.find.text().strip().casefold()
        tag = self.filter.currentData()
        self.current_lines = [
            line
            for line in self.rows
            if tag in line.tags and term in (" ".join(line.fields) + " " + line.search).casefold()
        ]
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.current_lines))
        for i, line in enumerate(self.current_lines):
            for j, s in enumerate(line.fields):
                cell = QTableWidgetItem(s)
                self.table.setItem(i, j, cell)
        self.table.setUpdatesEnabled(True)
        self.total.setText(f"{len(self.current_lines)} 项")
        self.export.setEnabled(bool(self.current_lines))
        if self.current_lines:
            self.table.setCurrentCell(0, 0)
        self.show_detail()

    def show_detail(self, *_):
        i = self.table.currentRow()
        detail = (
            self.current_lines[i].detail
            if 0 <= i < len(self.current_lines)
            else "没有符合筛选条件的记录。"
        )
        self.detail.setPlainText("\n".join([detail, *self.w.profile.notes]))

    def write(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出当前筛选结果", "模组兼容.csv", "CSV (*.csv)")
        if path:
            try:
                export_lines(path, self.current_lines)
            except OSError as e:
                QMessageBox.warning(self, "导出失败", str(e))

    def associate(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择与此世界配套的服务器配置", "", "服务器配置 (*.ini)"
        )
        if not path:
            return
        try:
            if not read_server(Path(path)):
                raise ValueError("未找到 Mods、WorkshopItems 或 Map。")
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "配置不可用", str(e))
            return
        self.change(path)

    def change(self, value):
        self.server = value
        self.done(2)


def show_mods(parent):
    dialog = ModPanel(parent)
    action = dialog.exec()
    if parent.w is not dialog.w:
        return
    if action == 2:
        link_server(parent.prefs, parent.w.uid, dialog.server)
        parent.remember()
        parent.refresh()
    elif action == 3:
        parent.settings()
