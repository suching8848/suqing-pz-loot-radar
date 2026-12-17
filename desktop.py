"""Native Windows desktop workspace."""

import math
import time
import traceback
from copy import deepcopy
from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QCursor, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QWidget,
)

import atlas
from catalog import GRADES, KINDS, level_name
from comparison import compare
from coverage_info import (
    summary as data_summary,
    guidance,
    can_ignore_preset,
    preset_ignored,
    preset_title,
    preset_notes,
    set_preset_ignored,
)
from mod_panel import overview, show_mods
from dialogs import Settings, load_prefs, save_prefs, show_report
from discovery import Result, collect, heading, stamp
from look import Motif, btn, col, grade_color, icon, logo, recolor, row, theme, txt
from radar import Query, analyze, data_home, export_csv
from sources import Cancelled, ChooseWorld, InvalidSave, NoDictionary, local_saves, revision
from watch import PendingWrite, Watch, WorldChanged, refresh_snapshot
from version import TITLE, VERSION
from views import Canvas, Model, ResultDelegate, combo, distance, shorten
from workspace import Planner


class Scanner(QThread):
    progress = Signal(int, str)

    def __init__(self, path, prefs, root, dictionary, reset, home, current=None):
        super().__init__()
        self.current = current
        self.path = path
        self.prefs = dict(prefs)
        self.root = root
        self.dictionary = dictionary
        self.reset = reset
        self.home = home
        self.result = None
        self.error = None

    def update(self, n, text):
        if self.isInterruptionRequested():
            raise Cancelled()
        self.progress.emit(n, text)

    def run(self):
        try:
            loaded = analyze(
                self.path,
                self.prefs,
                self.update,
                self.root,
                self.dictionary,
                self.home / "cache",
                self.reset,
            )
            self.result = compare(loaded, self.current, self.update) if self.current else loaded
        except Exception as e:
            self.error = e
            if not isinstance(e, (InvalidSave, Cancelled)):
                try:
                    self.home.mkdir(exist_ok=True, parents=True)
                    (self.home / "scan-error.txt").write_text(traceback.format_exc(), "utf-8")
                except OSError:
                    pass


class Work(QThread):
    def __init__(self, fn, token):
        super().__init__()
        self.fn = fn
        self.token = token
        self.value = None
        self.error = None

    def run(self):
        try:
            self.value = self.fn()
        except Exception as e:
            self.error = e


class Window(QMainWindow):
    def __init__(self, home=None, offline=False):
        super().__init__()
        self.home = home or data_home()
        self.prefs = load_prefs(self.home)
        self.w = None
        self.worker = None
        self.filling = False
        self.index = -1
        self.near = []
        self.diff = None
        self.serial = 0
        self.again = False
        self.closing = False
        self.result = None
        self.last_mark = None
        self.restore_key = None
        self.search_job = None
        self.art_job = None
        self.pending = None
        self.drill = None
        self.offline = offline
        self.watch = Watch()
        self.auto_job = None
        self.auto_epoch = 0
        self.auto_timer = QTimer(self)
        self.auto_timer.setSingleShot(True)
        self.auto_timer.timeout.connect(self.auto_poll)
        self.setWindowTitle(TITLE + "  v" + VERSION)
        self.setWindowIcon(QIcon(logo()))
        self.setMinimumSize(940, 620)
        self.resize(1340, 856)
        self.setAcceptDrops(True)
        base = QWidget()
        self.setCentralWidget(base)
        layout = col(base)
        self.pages = QStackedWidget()
        self.landing = QWidget()
        self.landing.setObjectName("landing")
        self.work = QWidget()
        self.loading = QWidget()
        for page in [self.landing, self.work, self.loading]:
            self.pages.addWidget(page)
        layout.addWidget(self.header())
        layout.addWidget(self.pages, 1)
        self.setup_landing()
        self.setup_work()
        self.setup_loading()
        self.shortcuts = []
        for key, fn in [
            ("Ctrl+O", self.choose_archive),
            ("Ctrl+F", self.focus_search),
            ("F5", self.refresh),
            ("Escape", self.escape),
            ("Ctrl+B", self.collapse),
            ("Ctrl+Z", self.undo),
            ("Alt+Up", lambda: self.floor_step(1)),
            ("Alt+Down", lambda: self.floor_step(-1)),
        ]:
            sh = QShortcut(QKeySequence(key), self)
            sh.activated.connect(fn)
            self.shortcuts.append(sh)
        self.recent_files()
        self.set_appearance()

    def remember(self):
        try:
            save_prefs(self.prefs, self.home)
        except OSError as e:
            QMessageBox.warning(self, "无法保存本机偏好", str(e))

    def header(self):
        head = QFrame()
        head.setObjectName("header")
        head.setFixedHeight(66)
        top = QHBoxLayout(head)
        top.setContentsMargins(20, 0, 18, 0)
        top.setSpacing(9)
        brand = txt()
        brand.setPixmap(
            logo(68).scaled(
                36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        top.addWidget(brand)
        top.addWidget(txt(TITLE, "brand"))
        top.addSpacing(12)
        self.current = txt("B42.23.0 · B42.22.2    /    本地只读", "ghost")
        self.current.setMinimumWidth(0)
        self.current.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        top.addWidget(self.current, 1)
        self.open_b = btn("导入存档", "import", "打开压缩包、目录或本机存档", "mint")
        self.menu = QMenu(self)
        self.menu.addAction("打开压缩包…     Ctrl+O", self.choose_archive)
        self.menu.addAction("选择存档或 map 文件夹…", self.choose_dir)
        self.menu.addSeparator()
        self.menu.addAction("本机存档与最近打开", self.home_page)
        self.cmp = btn("对比", "compare", "查找同一世界新增和减少的物资", "dark")
        comparisons = QMenu(self.cmp)
        self.cmp.setMenu(comparisons)
        self.cmp.setEnabled(False)
        self.compare_arc = comparisons.addAction("对比旧存档压缩包…", lambda: self.compare_file(False))
        self.compare_folder = comparisons.addAction("对比旧存档文件夹…", lambda: self.compare_file(True))
        for action in (self.compare_arc, self.compare_folder):
            action.setEnabled(False)
        self.open_b.setMenu(self.menu)
        self.refresh_b = btn("刷新", "sync", "跳过未变化的区块 · F5", "dark")
        self.refresh_b.clicked.connect(self.refresh)
        self.export_b = btn("导出", "export", "导出当前筛选结果", "dark")
        menu = QMenu(self.export_b)
        menu.addAction("物资清单  ·  CSV", self.csv)
        menu.addAction("全部建筑  ·  CSV", lambda: self.planner.csv(False))
        menu.addAction("幸存者屋候选  ·  CSV", lambda: self.planner.csv(True))
        menu.addAction("当前地图  ·  PNG", self.png)
        self.export_b.setMenu(menu)
        self.switch = btn("", "sun", "切换到浅色", "dark")
        self.switch.clicked.connect(self.toggle_theme)
        self.tools = btn("", "settings", "偏好设置与价值规则", "dark")
        self.tools.clicked.connect(self.settings)
        for b in [self.open_b, self.refresh_b, self.cmp, self.export_b, self.switch, self.tools]:
            top.addWidget(b)
        self.refresh_b.setEnabled(False)
        self.export_b.setEnabled(False)
        return head

    def setup_landing(self):
        main = QHBoxLayout(self.landing)
        main.setContentsMargins(42, 24, 42, 24)
        central = QWidget()
        central.setMaximumWidth(940)
        main.addWidget(central)
        full = col(central, 0, 14)
        full.addStretch(1)
        hero = Motif()
        hero.setMinimumHeight(236)
        hero.setMaximumHeight(288)
        lay = col(hero, 34, 10)
        lay.addStretch(1)
        lay.addWidget(txt("PROJECT ZOMBOID    /    LOCAL MAP     05", "heroTag"))
        lay.addWidget(txt("拖入存档，查找物资和设备", "hero"))
        lay.addWidget(
            txt(
                "推荐完整存档目录或 ZIP、TAR.GZ。单独复制 map 会缺数据。只读扫描，数据留在本机。",
                "heroSub",
            )
        )
        lay.addSpacing(12)
        arc = btn("打开存档压缩包", "import", "", "mint")
        arc.clicked.connect(self.choose_archive)
        folder = btn("选择文件夹", "folder", "", "dark")
        folder.clicked.connect(self.choose_dir)
        for b in (arc, folder):
            b.setMinimumHeight(26)
        lay.addLayout(row(arc, folder, 1, gap=12))
        lay.addStretch(1)
        full.addWidget(hero, 3)
        full.addSpacing(5)
        self.back = btn("返回地图", "arrow", "", "flat")
        self.back.clicked.connect(lambda: self.pages.setCurrentWidget(self.work))
        self.back.hide()
        full.addLayout(row(txt("最近打开与本机存档", "title"), 1, self.back))
        self.recents = QListWidget()
        self.recents.setObjectName("saves")
        self.recents.setMinimumHeight(94)
        self.recents.setMaximumHeight(246)
        self.recents.itemDoubleClicked.connect(self.from_recent)
        full.addWidget(self.recents, 4)
        go = btn("打开所选存档", "arrow", "", "teal")
        go.clicked.connect(lambda: self.from_recent(self.recents.currentItem()))
        full.addLayout(row(txt("建议使用正常退出游戏或停服后保存的快照。", "sub"), 1, go))
        full.addStretch(1)

    def recent_files(self):
        self.recents.clear()
        seen = set()

        def add(p, what, root=None, dictionary=None):
            if not p.exists() or (str(p), root) in seen:
                return
            seen.add((str(p), root))
            stamp = time.strftime("%m-%d  %H:%M", time.localtime(p.stat().st_mtime))
            showname = root or p.name
            item = QListWidgetItem(
                icon("folder" if p.is_dir() else "file", "#227667"),
                f"   {what}     /     {showname}       ·       {stamp}",
            )
            item.setData(Qt.ItemDataRole.UserRole, (str(p), root, dictionary))
            item.setToolTip(str(p))
            self.recents.addItem(item)

        try:
            for entry in self.prefs.get("recent", []):
                add(Path(entry[0]), "最近打开", *entry[1:])
            # List only panel-style exports in the user's Desktop directory.
            desk = Path.home() / "Desktop"
            for p in sorted(
                desk.glob("archive-*.tar.gz"), key=lambda p: p.stat().st_mtime, reverse=True
            )[:3]:
                add(p, "桌面备份")
            for p in local_saves()[:30]:
                add(p, "本机联机" if p.parent.name == "Multiplayer" else "本机单人")
        except OSError:
            pass
        if self.recents.count():
            self.recents.setCurrentRow(0)
        else:
            q = QListWidgetItem("   尚未发现本机存档。拖入压缩包，或点击上方按钮选择文件夹。")
            q.setFlags(Qt.ItemFlag.NoItemFlags)
            self.recents.addItem(q)

    def from_recent(self, item):
        if item and (data := item.data(Qt.ItemDataRole.UserRole)):
            self.start_scan(*data)

    def home_page(self):
        self.recent_files()
        self.pages.setCurrentWidget(self.landing)

    def setup_loading(self):
        lay = col(self.loading, 50, 14)
        lay.addStretch()
        box = QFrame()
        box.setObjectName("float")
        box.setMaximumWidth(610)
        box.setMinimumWidth(510)
        sub = col(box, 30, 14)
        self.fname = txt("", "title")
        sub.addWidget(self.fname)
        self.progress_text = txt("读取地图", "data")
        sub.addWidget(self.progress_text)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(9)
        sub.addWidget(self.progress)
        cancel = btn("取消扫描")
        cancel.clicked.connect(self.stop_scan)
        sub.addLayout(row(txt("只读扫描中，大型世界首次导入可能需要几分钟。", "sub"), 1, cancel))
        lay.addWidget(box, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addStretch()

    def setup_work(self):
        outer = col(self.work)
        self.gap_bar = QFrame()
        self.gap_bar.setObjectName("gapNotice")
        self.gap_bar.setStyleSheet(
            "QFrame#gapNotice { background: #fff1d2; border-bottom:1px solid #e3bb68; } QLabel { background: transparent; color:#713c04; font-weight:600; }"
        )
        self.gap_text = txt("", wrap=True)
        self.gap_action = btn("查看缺项与补齐方法", "", "查看数据范围并选择完整存档", "chip")
        self.gap_action.clicked.connect(lambda: show_report(self))
        self.gap_ignore = btn(
            "忽略", "", "仅忽略这个世界当前的地图顺序提醒。可在扫描详情中恢复。", "chip"
        )
        self.gap_ignore.setAccessibleName("忽略此世界的地图顺序提醒")
        self.gap_ignore.clicked.connect(lambda: self.set_map_notice_ignored(True))
        panel = row(self.gap_text, self.gap_action, self.gap_ignore)
        panel.setStretch(0, 1)
        panel.setContentsMargins(15, 4, 12, 4)
        self.gap_bar.setLayout(panel)
        self.gap_bar.hide()
        self.pending_gaps = {}
        outer.addWidget(self.gap_bar)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setHandleWidth(4)
        self.split.setChildrenCollapsible(False)
        self.side = side = QFrame()
        side.setObjectName("white")
        side.setMinimumWidth(350)
        side.setMaximumWidth(570)
        right = QFrame()
        right.setObjectName("white")
        self.split.addWidget(side)
        self.split.addWidget(right)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([self.prefs.get("sidebar", 378), 950])
        outer.addWidget(self.split, 1)
        self.canvas = Canvas()
        self.canvas.changed.connect(self.choose_point)
        self.planner = Planner(self, side)
        self.setup_side(self.planner.sections["loot"])
        self.setup_map(right)
        footer = QFrame()
        footer.setObjectName("bar")
        foot = QHBoxLayout(footer)
        foot.setContentsMargins(15, 4, 13, 4)
        self.stats = txt("", "status")
        self.stats.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.xy = txt("", "data")
        self.undo_b = btn("撤销", "undo", "撤销上次搜刮标记 · Ctrl+Z", "flat")
        self.undo_b.clicked.connect(self.undo)
        self.undo_b.hide()
        self.info = btn("扫描详情", "info", "", "flat")
        self.info.clicked.connect(lambda: show_report(self))
        self.recheck = btn("强制重扫", "", "忽略缓存，从源文件完整重读", "flat")
        self.recheck.clicked.connect(lambda: self.refresh(True))
        foot.addWidget(self.stats, 1)
        foot.addWidget(self.xy)
        foot.addSpacing(6)
        foot.addWidget(self.undo_b)
        self.auto_b = QCheckBox("自动刷新")
        self.auto_b.setChecked(bool(self.prefs.get("auto_refresh", False)))
        self.auto_b.setAccessibleName("自动刷新存档")
        self.auto_b.toggled.connect(self.auto_toggle)
        self.auto_state()
        foot.addWidget(self.auto_b)
        self.mod_status = btn("模组兼容", "", "", "flat")
        self.mod_status.clicked.connect(lambda: show_mods(self))
        foot.addWidget(self.mod_status)
        foot.addWidget(self.info)
        foot.addWidget(self.recheck)
        self.canvas.moved.connect(self.xy.setText)
        outer.addWidget(footer)

    def setup_side(self, side):
        stack = col(side)
        head = col(None, 14, 10)
        self.search = QLineEdit()
        self.search.setObjectName("find")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("搜索物资")
        self.search.setPlaceholderText("物品、拼音或 ID  ·  Ctrl+F")
        self.search.setToolTip("空格表示同时满足，逗号分隔多个目标。例如  传奇 背包，发电机  ·  Ctrl+F")
        self.search.addAction(icon("search", "#66998e"), QLineEdit.ActionPosition.LeadingPosition)
        self.hist = btn("", "history", "最近搜索和常用目标", "pad")
        self.history_menu = QMenu(self.hist)
        self.hist.setMenu(self.history_menu)
        self.history_menu.aboutToShow.connect(self.history)
        self.search.returnPressed.connect(self.commit_search)
        self.search.setMaxLength(250)
        head.addLayout(row(self.search, self.hist, gap=4))
        self.kind = combo([("全部分类", -1)] + [(s, i) for i, s in enumerate(KINDS)])
        self.rank = combo(
            [
                ("全部评级", 0),
                ("B 及以上", 1),
                ("A 及以上", 2),
                ("S 及以上", 3),
                ("SS 及以上", 4),
                ("仅 SSS", 5),
            ],
            3,
        )
        self.floor = combo([("全部楼层", "all")])
        self.radius = combo(
            [("不限距离", 0)] + [(f"{n} 格内", n) for n in (50, 100, 250, 500, 1000, 2000)]
        )
        self.source = combo(
            [("全部来源", ""), ("地图容器", "map"), ("地面散落", "ground"), ("仅车辆", "cars")]
        )
        self.source.setToolTip("地面散落包含地面和桌面等位置的独立摆放物。")
        self.mod = combo([("全部模组", "")])
        self.starred = btn("关注", "star", "仅显示关注的 ID", "chip")
        self.starred.setCheckable(True)
        self.more = btn("筛选", "filter", "展开距离、来源和模组", "chip")
        self.more.setCheckable(True)
        self.clear = btn("重置", "", "恢复 S 及以上和默认筛选", "flat")
        self.clear.clicked.connect(self.reset)
        self.view_only = btn("视野内", "fit", "只看视野内的物资，拖动地图更新结果", "chip")
        self.view_only.setCheckable(True)
        self.hidden = QCheckBox("隐藏已搜刮")
        self.hidden.setChecked(True)
        head.addLayout(row(self.starred, self.view_only, self.more, 1, self.clear, gap=5))
        head.addLayout(row(self.rank, self.kind))
        self.more_panel = QWidget()
        panel = col(self.more_panel, 0, 7)
        panel.addLayout(row(self.radius, self.source))
        panel.addLayout(row(self.mod, self.hidden))
        self.more_panel.hide()
        self.more.toggled.connect(self.more_panel.setVisible)
        head.addWidget(self.more_panel)
        self.changebar = QWidget()
        self.only_added = QCheckBox("仅看增加和新覆盖")
        self.only_added.toggled.connect(self.schedule)
        report = btn("对比报告", "chart", "", "flat")
        report.clicked.connect(self.show_diff)
        self.changebar.setLayout(row(self.only_added, 1, report))
        self.changebar.hide()
        head.addWidget(self.changebar)
        stack.addLayout(head)
        line = QFrame()
        line.setObjectName("bar")
        top = QHBoxLayout(line)
        top.setContentsMargins(12, 6, 11, 6)
        top.setSpacing(5)
        self.count = txt("", "data")
        self.count.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.order = combo([("价值优先", "grade"), ("距离优先", "distance"), ("名称排序", "name")])
        self.order.setFixedWidth(117)
        self.group_btn = btn("合并", "grid", "在按物品分组和逐条显示之间切换", "chip")
        self.group_btn.setCheckable(True)
        self.group_btn.setChecked(self.prefs.get("group", True))
        self.group_btn.clicked.connect(self.regroup)
        top.addWidget(self.count, 1)
        top.addWidget(self.order)
        top.addWidget(self.group_btn)
        stack.addWidget(line)
        self.pathbar = QFrame()
        self.pathbar.setObjectName("bar")
        path = QHBoxLayout(self.pathbar)
        path.setContentsMargins(12, 2, 12, 2)
        back = btn("返回", "prev", "", "flat")
        back.clicked.connect(self.back_list)
        self.where = txt("", "link")
        self.where.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        path.addWidget(back)
        path.addWidget(self.where, 1)
        self.pathbar.hide()
        stack.addWidget(self.pathbar)
        self.model = Model()
        self.results = QListView()
        self.results.setModel(self.model)
        self.results.setUniformItemSizes(True)
        self.results.setItemDelegate(ResultDelegate(self.results))
        self.results.setMouseTracking(True)
        self.results.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results.clicked.connect(self.row_click)
        self.results.doubleClicked.connect(self.closeup)
        for name in ("Return", "Enter"):
            key = QShortcut(QKeySequence(name), self.results)
            key.setContext(Qt.ShortcutContext.WidgetShortcut)
            key.activated.connect(lambda: self.row_click(self.results.currentIndex()))
        stack.addWidget(self.results, 1)
        self.nothing = QWidget()
        empty = col(self.nothing, 16, 10)
        empty.addStretch(1)
        info = txt("没有符合条件的物品", "heading")
        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty.addWidget(info)
        self.empty_msg = txt("试试放宽评级或取消视野限制", "sub", True)
        self.empty_msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty.addWidget(self.empty_msg)
        relax = btn("放宽筛选，保留搜索词", "", "", "teal")
        relax.clicked.connect(self.relax)
        empty.addWidget(relax, 0, Qt.AlignmentFlag.AlignCenter)
        empty.addStretch(1)
        self.nothing.hide()
        stack.addWidget(self.nothing, 1)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(165)
        self.timer.timeout.connect(self.filter)
        for c in (self.kind, self.floor, self.rank, self.radius, self.source, self.mod, self.order):
            c.currentIndexChanged.connect(self.schedule)
        self.search.textChanged.connect(self.schedule)
        self.starred.toggled.connect(self.schedule)
        self.hidden.toggled.connect(self.schedule)
        self.view_only.toggled.connect(self.schedule)
        self.canvas.viewportChanged.connect(self.viewport_changed)
        self.canvas.menuPoint.connect(self.map_menu)
        self.canvas.floorStep.connect(self.floor_step)

    def setup_map(self, right):
        layout = col(right)
        bar = QHBoxLayout()
        bar.setContentsMargins(14, 11, 14, 11)
        bar.setSpacing(8)
        self.actor = combo([])
        self.actor.setMaximumWidth(218)
        self.actor.setMinimumWidth(100)
        self.actor.currentIndexChanged.connect(self.actor_change)
        toggle = btn("", "side", "收起或展开侧栏 · Ctrl+B", "pad")
        toggle.clicked.connect(self.collapse)
        bar.addWidget(toggle)
        self.floor.setMinimumWidth(115)
        self.floor.setMaximumWidth(150)
        bar.addWidget(self.floor)
        self.place_title = txt("建筑总览", "tag")
        bar.addWidget(self.place_title)
        self.place_title.hide()
        bar.addWidget(txt("参照", "sub"))
        bar.addWidget(self.actor, 1)
        bar.addStretch(1)
        self.show_results = btn("定位结果", "fit", "缩放到所有匹配项与角色")
        self.show_results.clicked.connect(self.fit_results)
        bar.addWidget(self.show_results)
        self.layers = btn("图层", "layers")
        popup = QMenu(self.layers)
        self.layer_actions = {}
        for key, title, checked in [
            ("shelters", "幸存者屋候选与手动确认", True),
            ("pins", "个人地标", True),
            ("route", "清单路线与站点", True),
            ("names", "稀疏标记显示物品名称", True),
            ("coverage", "已保存区块范围", True),
            ("rooms", "房间轮廓", True),
            ("labels", "放大后显示房间名", True),
            ("cars", "车辆位置", False),
            ("basement", "地下室入口线索", False),
            ("barricade", "门窗封板线索", False),
            ("heat", "匹配物资热力图", False),
        ]:
            act = popup.addAction(title)
            act.setCheckable(True)
            act.setChecked(checked)
            act.toggled.connect(partial(self.layer, key))
            self.layer_actions[key] = act
        self.layers.setMenu(popup)
        bar.addWidget(self.layers)
        layout.addLayout(bar)
        layout.addWidget(self.canvas, 1)
        self.details = QFrame(self.canvas)
        self.canvas.overlay = self.details
        self.details.setObjectName("inspector")
        dock = col(self.details, 14, 8)
        self.itemname = txt("", "title")
        self.itemname.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.grade = combo([("自动评级", -1)] + [(g, i) for i, g in enumerate(GRADES)])
        self.grade.activated.connect(self.rate)
        self.follow = btn("关注", "star")
        self.follow.clicked.connect(self.follow_id)
        close = btn("", "cross", "收起详情", "pad")
        close.clicked.connect(self.clear_selection)
        dock.addLayout(row(self.itemname, self.follow, close))
        self.loc = txt("", "link")
        self.loc.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.identifier = txt("", "sub")
        self.identifier.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        for a in (self.loc, self.identifier):
            a.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            dock.addWidget(a)
        self.copy = btn("复制坐标", "copy", "", "chip")
        self.copy.clicked.connect(lambda: self.copy_pos(False))
        self.tele = btn("复制指令", "", "仅复制到剪贴板，不会在游戏中执行", "chip")
        self.tele.clicked.connect(lambda: self.copy_pos(True))
        self.mark = btn("标已搜刮", "check", "仅在本机标记此容器或散落物", "chip")
        self.mark.clicked.connect(self.mark_place)
        self.prev = btn("", "prev", "此处上一条", "pad")
        self.prev.clicked.connect(lambda: self.cycle(-1))
        self.next = btn("", "next", "此处下一条", "pad")
        self.next.clicked.connect(lambda: self.cycle(1))
        self.which = txt("", "sub")
        self.at_here = btn("同格清单", "list", "查看当前位置的匹配物资", "chip")
        self.at_here.clicked.connect(self.place_list)
        dock.addLayout(row(self.grade, self.at_here, 1, self.prev, self.which, self.next, gap=5))
        dock.addLayout(row(self.copy, self.tele, self.mark, 1, gap=5))
        self.add_b = btn("加入清单", "plus", "设置所需数量", "chip")
        self.add_b.clicked.connect(self.add_current)
        self.house_b = btn("查看整栋", "grid", "显示所在建筑的全部物资", "chip")
        self.house_b.clicked.connect(self.show_current_building)
        dock.addLayout(row(self.add_b, self.house_b, 1, gap=5))
        self.details.hide()

    def add_current(self):
        if self.index >= 0:
            self.planner.ask_quantity(self.model.rows[self.index].rid)

    def show_current_building(self):
        if self.index >= 0:
            self.planner.open_house(self.model.rows[self.index].at.building)

    def dragEnterEvent(self, e):
        if (
            not self.worker
            and e.mimeData().hasUrls()
            and any(u.isLocalFile() for u in e.mimeData().urls())
        ):
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        d = next(
            (
                p
                for p in paths
                if p.name.lower() in ("worlddictionary.bin", "worlddictionaryreadable.lua")
            ),
            None,
        )
        if p := next((p for p in paths if p != d), None):
            e.acceptProposedAction()
            self.start_scan(str(p), dictionary=str(d) if d else None)

    def choose_archive(self):
        if self.worker:
            return
        p, _ = QFileDialog.getOpenFileName(
            self, "选择存档压缩包", str(Path.home() / "Desktop"), "存档 (*.zip *.tar.gz *.tgz *.tar)"
        )
        if p:
            self.start_scan(p)

    def choose_dir(self):
        if self.worker:
            return
        p = QFileDialog.getExistingDirectory(
            self, "选择世界文件夹或 map 目录", str(Path.home() / "Zomboid/Saves")
        )
        if p:
            self.start_scan(p)

    def compare_file(self, directory):
        if not self.w or self.worker:
            return
        if directory:
            p = QFileDialog.getExistingDirectory(self, "选择同一世界的旧档目录", str(self.w.path.parent))
        else:
            p, _ = QFileDialog.getOpenFileName(
                self,
                "选择同一世界的旧存档压缩包",
                str(self.w.path.parent),
                "存档 (*.zip *.tar.gz *.tgz *.tar)",
            )
        if p:
            self.start_scan(p, current=self.w)

    def show_diff(self):
        if not self.diff:
            return
        d = QMessageBox(self)
        d.setWindowTitle("同一世界 · 物资对比")
        d.setTextFormat(Qt.TextFormat.PlainText)
        d.setText(self.diff.summary())
        save = d.addButton("导出变化 CSV", QMessageBox.ButtonRole.ActionRole)
        d.addButton("关闭", QMessageBox.ButtonRole.RejectRole)
        d.exec()
        if d.clickedButton() == save:
            target, _ = QFileDialog.getSaveFileName(
                self, "保存变化明细", "物资雷达-变化明细.csv", "CSV (*.csv)"
            )
            if target:
                try:
                    self.diff.export(target)
                    self.toast("变化明细已保存")
                except OSError as e:
                    QMessageBox.warning(self, "导出失败", str(e))

    def auto_state(self, label="自动刷新", tip=""):
        self.auto_b.setText(label)
        self.auto_b.setToolTip(tip or "后台检查存档和字典的变化，等写入稳定后刷新。对比期间暂停。")

    def auto_cancel(self):
        self.auto_timer.stop()
        self.watch.pending = None
        self.auto_epoch += 1
        if self.auto_job:
            self.auto_job.requestInterruption()

    def auto_schedule(self, delay=15000):
        if not self.offline and not self.closing and self.w and self.auto_b.isChecked():
            self.auto_timer.start(delay)

    def auto_toggle(self, enabled):
        self.auto_cancel()
        self.prefs["auto_refresh"] = enabled
        self.remember()
        self.auto_state("自动 · 已开" if enabled else "自动刷新")
        if enabled:
            self.auto_schedule(250)

    def auto_ready(self):
        return (
            self.auto_b.isChecked()
            and self.w
            and not self.closing
            and not self.worker
            and not self.diff
            and self.pages.currentWidget() is self.work
            and not QApplication.activeModalWidget()
            and not QApplication.activePopupWidget()
        )

    def auto_poll(self):
        if self.auto_job or not self.auto_ready():
            if self.diff and self.auto_b.isChecked():
                self.auto_state("对比暂停", "为保留对比结果，自动刷新已暂停。按 F5 结束对比并刷新。")
            self.auto_schedule(3000)
            return
        self.auto_run(False)

    def auto_run(self, scan):
        old, target, prefs, cache = self.w, self.watch.pending, deepcopy(self.prefs), self.home / "cache"

        def progress(*args):
            if QThread.currentThread().isInterruptionRequested():
                raise Cancelled()

        def run():
            progress()
            if scan:
                return refresh_snapshot(old, target, prefs, cache, progress)
            return revision(old.path, old.dictionary, progress)

        if scan:
            self.auto_state("后台刷新中", "可以继续查看原结果。取消勾选可停止自动刷新。")
        self.auto_job = Work(run, (self.auto_epoch, old, scan, prefs))
        self.auto_job.finished.connect(self.auto_done)
        self.auto_job.start()

    def auto_done(self):
        task = self.auto_job
        self.auto_job = None
        task.deleteLater()
        if self.closing:
            self.close()
            return
        epoch, old, scan, prefs = task.token
        if epoch != self.auto_epoch or old is not self.w:
            return
        if not self.auto_ready():
            self.watch.pending = None
            self.auto_state("自动 · 暂停")
            self.auto_schedule(3000)
            return
        if task.error:
            self.watch.pending = None
            if isinstance(task.error, NoDictionary):
                self.show_gaps({"dictionary": "缺少有效字典"})
            elif getattr(task.error, "gaps", None):
                self.show_gaps(task.error.gaps)
            elif isinstance(task.error, (InvalidSave, OSError)) and not isinstance(
                task.error, WorldChanged
            ):
                self.show_gaps({"source": "未能更新"})
            if isinstance(task.error, WorldChanged):
                self.auto_state("世界已更换", str(task.error))
                return
            status = "等待写入" if isinstance(task.error, PendingWrite) else "稍后重试"
            self.auto_state(status, f"已保留上次结果。{task.error}")
            self.auto_schedule(30000)
            return
        if not scan:
            decision = self.watch.observe(old.revision, task.value)
            if decision == "same" and self.pending_gaps:
                self.show_gaps()
            if decision == "scan":
                return self.auto_run(True)
            if decision == "settle":
                self.auto_state("等待稳定", "检测到变化。等待 3 秒后再次核对。")
                return self.auto_schedule(3000)
            if decision == "busy":
                self.auto_state("等待写入", "数据库日志仍在写入，当前结果暂时保留。")
            else:
                self.auto_state("自动 · 已开", f"上次核对 {time.strftime('%H:%M:%S')}，未发现新变化。")
            self.auto_schedule()
            return
        if any(
            prefs.get(k) != self.prefs.get(k)
            for k in ("game", "workshop", "server_files", "device_rules", "ratings", "keywords")
        ):
            self.auto_state("等待稳定", "筛选偏好已更改，将按新设置重新读取。")
            self.auto_schedule(3000)
            return
        # Snapshot at delivery time, not scan start. The player may have moved
        # the view, changed filters, marked a building or edited the list.
        self.pending = self.snapshot()
        self.timer.stop()
        self.bind(task.value)
        self.auto_state("已刷新 " + time.strftime("%H:%M"), "已更新物资和路线，保留当前视野和筛选。")

    def start_scan(
        self, path, root=None, dictionary=None, reset=False, current=None, refresh_state=None
    ):
        if self.worker:
            return
        self.auto_cancel()
        self.timer.stop()
        self.serial += 1
        self.again = False
        self.pending = refresh_state
        if self.search_job:
            self.search_job.requestInterruption()
        self.progress.setValue(0)
        self.progress_text.setText("检查存档…")
        shorten(self.fname, Path(path).name, 480)
        self.pages.setCurrentWidget(self.loading)
        for b in [self.open_b, self.refresh_b, self.cmp, self.export_b, self.switch, self.tools]:
            b.setEnabled(False)
        job = Scanner(path, self.prefs, root, dictionary, reset, self.home, current)
        self.worker = job
        job.progress.connect(self.update_progress)
        job.finished.connect(self.complete)
        job.start()

    def update_progress(self, n, s):
        self.progress.setValue(n)
        self.progress_text.setText(s)

    def stop_scan(self):
        if self.worker:
            self.worker.requestInterruption()
            self.progress_text.setText("正在取消…")

    def complete(self):
        job = self.worker
        self.worker = None
        job.deleteLater()
        if self.closing:
            return
        for b in [self.open_b, self.switch, self.tools]:
            b.setEnabled(True)
        for b in [self.refresh_b, self.cmp, self.export_b]:
            b.setEnabled(bool(self.w or job.result))
        if job.result and job.current:
            self.diff = job.result
            if self.auto_b.isChecked():
                self.auto_state("对比暂停", "按 F5 结束对比并恢复自动刷新。")
            self.pages.setCurrentWidget(self.work)
            self.changebar.show()
            self.only_added.setChecked(False)
            self.filter()
            self.show_diff()
            return
        if job.result:
            self.bind(job.result)
            return
        self.pages.setCurrentWidget(self.work if self.w else self.landing)
        if self.w:
            self.filter()
        self.auto_schedule()
        exc = job.error
        if isinstance(exc, Cancelled):
            return
        if isinstance(exc, ChooseWorld):
            choices = list(exc.choices)
            labels = [f"{key or '根目录'}    ·    {exc.choices[key]:,} 区块" for key in choices]
            choice, ok = QInputDialog.getItem(self, "选择世界", str(exc), labels, 0, False)
            if ok:
                self.start_scan(
                    job.path, choices[labels.index(choice)], job.dictionary, job.reset, job.current
                )
        elif isinstance(exc, NoDictionary):
            QMessageBox.information(self, "补充同一世界的字典", str(exc))
            d, _ = QFileDialog.getOpenFileName(
                self,
                "选择同一世界的字典文件",
                str(Path(job.path).parent),
                "物品字典 (WorldDictionary.bin WorldDictionaryReadable.lua *.lua *.bin)",
            )
            if d:
                self.start_scan(job.path, job.root, d, job.reset, job.current, self.pending)
        else:
            QMessageBox.warning(self, "未能导入存档", str(exc) or "文件无法读取，请检查格式和完整性。")

    def show_gaps(self, pending=None):
        self.pending_gaps = pending or {}
        issues = self.pending_gaps or self.w.gaps
        preset = can_ignore_preset(self.w, pending)
        visible = bool(issues) or (preset and not preset_ignored(self.w, self.prefs))
        title = preset_title(self.w) if preset else data_summary(issues)
        if pending:
            title = "当前显示上次结果   ·   " + title
        self.gap_text.setText(title)
        self.gap_action.setText("查看详情" if preset else "查看缺项与补齐方法")
        self.gap_action.setToolTip(
            "查看本次扫描使用的地图顺序" if preset else "查看数据范围并选择完整存档"
        )
        self.gap_ignore.setVisible(preset and visible)
        self.gap_bar.setToolTip("\n".join(preset_notes(self.w) if preset else guidance(issues)))
        self.gap_bar.setVisible(visible)

    def set_map_notice_ignored(self, ignored):
        if not self.w or not can_ignore_preset(self.w, self.pending_gaps):
            return
        set_preset_ignored(self.w, self.prefs, ignored)
        self.remember()
        self.show_gaps()
        if ignored:
            self.toast("已忽略此世界的地图顺序提醒，可在“扫描详情”中恢复。")

    def bind(self, w):
        self.auto_cancel()
        self.filling = True
        state = self.pending
        self.pending = None
        if state and state["world"] != w.uid:
            state = None
        self.drill = None
        self.result = None
        self.restore_key = None
        if not state:
            self.last_mark = None
            self.undo_b.hide()
        self.pathbar.hide()
        self.near = []
        self.w = w
        self.show_gaps()
        self.model.replace(w, Result([], {}, ({}, {}), 0, {}), [], False)
        self.results.hide()
        self.nothing.hide()
        self.cmp.setEnabled(True)
        self.index = -1
        self.diff = None
        self.changebar.hide()
        for action in (self.compare_arc, self.compare_folder):
            action.setEnabled(True)
        self.back.show()
        self.details.hide()
        self.pages.setCurrentWidget(self.work)
        shorten(self.current, w.name + "    /    只读", 345)
        self.actor.clear()
        for n, *_ in w.players:
            self.actor.addItem(n)
        if not w.players:
            self.actor.addItem("角色位置未读取" if "players.db" in w.gaps else "无存活角色")
        self.actor.setEnabled(bool(w.players))
        self.radius.setEnabled(bool(w.players))
        self.floor.clear()
        self.floor.addItem("全部楼层", "all")
        self.floor.addItem("仅地下室", "underground")
        for z in sorted({b.z for b in w.places if b.z is not None}):
            self.floor.addItem(f"{level_name(z)}  ·  Z {z}", z)
        self.floor.addItem("位置待确认", "unknown")
        self.mod.clear()
        self.mod.addItem("全部模组", "")
        for m in sorted({w.items[r].mod for r in w.hits}, key=str.lower):
            self.mod.addItem(m if m != "pz-vanilla" else "原版物品", m)
        self.layer_actions["cars"].setEnabled(w.has_vehicles)
        self.layer_actions["basement"].setEnabled("map_basements.bin" not in w.gaps)
        self.canvas.bind(w)
        for k, a in self.layer_actions.items():
            self.canvas.scene.options[k] = a.isChecked()
        self.filling = False
        if state:
            self.restore(state)
        else:
            self.reset()
        self.planner.bind(w, bool(state))
        cars = f"车内 {w.stats['vehicle_stacks']:,} 条" if w.has_vehicles else "车内物资未读取"
        self.stats.setText(
            f"{len(w.chunks):,} 区块   ·   容器 {w.stats['stacks']:,} 条   ·   散落 {w.stats['ground']:,} 件   ·   {cars}   ·   自动候选 {len(w.atlas.town.clues)} 栋   ·   {w.elapsed:.1f} 秒"
        )
        self.stats.setToolTip(self.stats.text())
        self.mod_status.setText("模组兼容" + (f" ({w.profile.missing})" if w.profile.missing else ""))
        self.mod_status.setToolTip(overview(w.profile))
        self.info.setText("扫描详情" + (f" ({len(w.warnings)})" if w.warnings else ""))
        self.info.setToolTip("\n".join(w.warnings) or "查看扫描统计与使用说明")
        entry = [str(w.path), w.root or None, w.dictionary or None]
        self.prefs["recent"] = [entry] + [v for v in self.prefs.get("recent", []) if v[:2] != entry[:2]][
            :7
        ]
        self.remember()
        if w.skipped:
            self.toast(f"已跳过 {sum(w.skipped.values())} 个区块，请查看扫描详情")
        if not state:
            QTimer.singleShot(0, self.refit)
        if not self.offline:
            self.prepare_icons(w)
            self.auto_state("自动 · 已开" if self.auto_b.isChecked() else "自动刷新")
            self.auto_schedule()

    def refit(self):
        if self.w:
            self.canvas.scene.start()
            self.canvas.update()

    def refresh(self, force=False):
        if self.w and not self.worker:
            self.start_scan(
                self.w.path,
                self.w.root or None,
                self.w.dictionary or None,
                force,
                refresh_state=self.snapshot(),
            )

    def settings(self):
        keys = ("game", "workshop", "device_rules")
        previous = tuple(self.prefs.get(k, "") for k in keys)
        if Settings(self).exec():
            self.set_appearance()
            self.remember()
            if self.w and previous != tuple(self.prefs.get(k, "") for k in keys):
                self.refresh()
            elif self.w:
                for i in self.w.items.values():
                    i.apply(self.prefs)
                for b in self.w.atlas.town.houses.values():
                    b.score(self.w.items)
                self.planner.list_houses()
                self.planner.house_header()
                self.planner.house_items()
                self.filter()

    def focus_search(self):
        if self.w and not self.worker:
            self.pages.setCurrentWidget(self.work)
            if self.side.isHidden():
                self.collapse()
            if self.planner.mode == "machine":
                self.planner.machine_query.setFocus()
                self.planner.machine_query.selectAll()
                return
            if self.planner.mode != "loot":
                self.planner.switch("loot")
            self.search.setFocus()
            self.search.selectAll()

    def reset(self):
        self.filling = True
        self.drill = None
        self.search.clear()
        self.view_only.setChecked(False)
        self.more.setChecked(False)
        self.only_added.setChecked(False)
        for c in (self.kind, self.floor, self.radius, self.source, self.mod, self.order):
            c.setCurrentIndex(0)
        self.rank.setCurrentIndex(3)
        self.hidden.setChecked(True)
        self.starred.setChecked(False)
        self.filling = False
        self.filter()

    def set_appearance(self):
        dark = self.prefs.get("dark", True)
        size = self.prefs.get("size", 15)
        self.model.dark = dark
        self.model.size = size
        QApplication.instance().setProperty("darkTheme", dark)
        QApplication.instance().setStyleSheet(theme(dark, size))
        self.switch.setProperty("symbol", "sun" if dark else "theme")
        self.switch.setToolTip("切换到浅色" if dark else "切换到深色")
        recolor(self, dark)
        self.results.doItemsLayout()
        self.results.viewport().update()
        self.canvas.set_appearance(dark)
        self.grade.setFixedWidth(117 + max(0, size - 15) * 5)
        self.order.setFixedWidth(117 + max(0, size - 15) * 4)
        self.side.setMinimumWidth(max(350, 334 + (size - 15) * 17))
        self.actor.setMinimumWidth(119 + (size - 15) * 5)
        if self.index >= 0:
            self.select(self.index, False)

    def toggle_theme(self):
        self.prefs["dark"] = not self.prefs.get("dark", True)
        self.set_appearance()
        self.remember()

    def collapse(self):
        if not self.w or self.worker:
            return
        if self.side.isVisible():
            self.prefs["sidebar"] = self.side.width()
            self.side.hide()
        else:
            self.side.show()
            self.split.setSizes(
                [self.prefs.get("sidebar", 378), max(400, self.width() - self.prefs.get("sidebar", 378))]
            )

    def history(self):
        m = self.history_menu
        m.clear()

        def add(s):
            m.addAction(s, lambda: self.lookup_term(s))

        for s in self.prefs.get("searches", [])[:7]:
            add(s)
        if m.actions():
            m.addAction("清空搜索记录", self.forget_queries)
            m.addSeparator()
        for s in ("传奇背包", "传奇", "发电机", "技能书", "工具箱", "cqbb"):
            add(s)

    def forget_queries(self):
        self.prefs["searches"] = []
        self.remember()

    def lookup_term(self, s):
        self.search.setText(s)
        self.focus_search()
        self.commit_search()

    def commit_search(self):
        self.track_term()
        self.filter()

    def track_term(self):
        s = self.search.text().strip()
        if s and self.prefs.get("searches", [None])[:1] != [s]:
            self.prefs["searches"] = [s] + [k for k in self.prefs.get("searches", []) if k != s][:7]
            self.remember()

    def map_menu(self, u, v):
        if not self.w:
            return
        x, y = math.floor(u), math.floor(v)
        menu = QMenu()
        scene = self.canvas.scene
        p = scene.lookup(*scene.pixel(u, v))
        z = self.floor.currentData()
        if p and p[0].x is not None and all((b.x, b.y) == (p[0].x, p[0].y) for b in p):
            x, y = p[0].x, p[0].y
            if all(b.z == p[0].z for b in p):
                z = p[0].z
        house = self.w.atlas.town.find(x, y, z if isinstance(z, int) else scene.floor_z())
        if house:
            menu.addAction(f"查看整栋 · {house.title}", lambda: self.planner.open_house(house.key))
        menu.addAction("在此添加地标", lambda: self.planner.edit_pin(x, y))
        menu.addSeparator()
        menu.addAction(f"复制平面坐标   {x}, {y}", lambda: QApplication.clipboard().setText(f"{x},{y}"))
        if isinstance(z, int):
            menu.addAction(
                f"复制 Z={z} 的传送指令",
                lambda: QApplication.clipboard().setText(f"/teleportto {x},{y},{z}"),
            )
        menu.addAction("以此处为中心查看附近 100 格", lambda: self.anchor_point(x, y, 100))
        menu.addAction("设为距离参照点", lambda: self.anchor_point(x, y, 0))
        if p:
            total = sum(len(scene.marker_rows[b]) for b in p)
            dataset = self.result

            def show():
                if dataset is self.result:
                    self.show_positions([i for b in p for i in scene.marker_rows[b]], "地图选区")

            menu.addSeparator()
            menu.addAction(f"查看此处 {total:,} 条记录", show)
        menu.exec(QCursor.pos())

    def anchor_point(self, x, y, r):
        if not self.w:
            return
        self.w.anchor = (f"自定点 {x}, {y}", x + 0.5, y + 0.5, 0)
        self.filling = True
        self.actor.clear()
        for name, *_ in self.w.players:
            self.actor.addItem(name)
        self.actor.addItem(self.w.anchor[0])
        self.actor.setEnabled(True)
        self.radius.setEnabled(True)
        self.actor.setCurrentIndex(len(self.w.players))
        self.radius.setCurrentIndex(self.radius.findData(r))
        self.more.setChecked(True)
        self.filling = False
        self.actor_change(self.actor.currentIndex())

    def floor_step(self, k):
        if self.worker or self.pages.currentWidget() != self.work or self.planner.mode != "loot":
            return
        z = self.floor.currentData()
        levels = sorted(
            v for i in range(self.floor.count()) if isinstance(v := self.floor.itemData(i), int)
        )
        if not levels:
            return
        if not isinstance(z, int):
            z = -1 if k < 0 and -1 in levels else 0 if 0 in levels else levels[0]
        else:
            n = levels.index(z) + k
            if n < 0 or n >= len(levels):
                self.floor.setCurrentIndex(0)
                return
            z = levels[n]
        self.floor.setCurrentIndex(self.floor.findData(z))

    def viewport_changed(self):
        if self.view_only.isChecked() and self.w and not self.worker and self.planner.mode == "loot":
            self.schedule()

    def relax(self):
        self.filling = True
        for c in (self.kind, self.floor, self.radius, self.source, self.mod, self.rank):
            c.setCurrentIndex(0)
        self.starred.setChecked(False)
        self.view_only.setChecked(False)
        self.only_added.setChecked(False)
        self.hidden.setChecked(False)
        self.filling = False
        self.filter()

    def undo(self):
        if not self.last_mark or not self.w or self.worker:
            return
        if len(self.last_mark) == 3:
            _, key, flag = self.last_mark
            self.last_mark = None
            self.undo_b.hide()
            self.planner.finish_mark(key, flag)
            return
        self.planner.invalidate()
        key, flag = self.last_mark
        checked = self.prefs["checked"][self.w.uid]
        if flag and key not in checked:
            checked.append(key)
        if not flag and key in checked:
            checked.remove(key)
        self.last_mark = None
        self.undo_b.hide()
        self.remember()
        self.filter()

    def regroup(self):
        self.prefs["group"] = self.group_btn.isChecked()
        self.remember()
        self.back_list()

    def show_positions(self, indices, title, drill=None, restoring=False):
        if not indices:
            return
        self.drill = drill
        if not restoring:
            self.track_term()
            if self.side.isHidden():
                self.collapse()
        self.pathbar.show()
        shorten(self.where, title + f"  ·  {len(indices)} 条", max(165, self.side.width() - 112))
        self.model.replace(self.w, self.result, self.prefs.get("favorites", []), False, indices)
        self.results.scrollToTop()
        self.select(indices[0], False)

    def back_list(self):
        if self.result is None:
            return
        self.drill = None
        self.pathbar.hide()
        self.model.replace(
            self.w, self.result, self.prefs.get("favorites", []), self.group_btn.isChecked()
        )
        if self.index >= 0:
            visible = self.model.display_index(self.index)
            self.results.scrollTo(self.model.index(visible), QAbstractItemView.ScrollHint.EnsureVisible)
        self.clear_selection()

    def place_list(self, restoring=False):
        if self.index < 0:
            return
        p = self.model.rows[self.index].at
        self.show_positions(
            self.near, f"{p.x}, {p.y}" if p.x is not None else p.coords, ("tile", p.u, p.v), restoring
        )

    def escape(self):
        if self.w and self.planner.mode != "loot":
            self.planner.switch("house" if self.planner.home else "loot")
            return
        if self.pathbar.isVisible():
            self.back_list()
        else:
            self.clear_selection()

    def row_click(self, idx):
        if not idx.isValid() or idx.row() >= len(self.model.order):
            return
        n = self.model.which(idx.row())
        self.track_term()
        if self.model.grouped:
            h = self.model.rows[n]
            if self.model.groups[h.rid][0] > h.count:
                indices = self.result.positions(h.rid)
                self.show_positions(
                    indices, self.w.items[h.rid].name, ("item", self.w.items[h.rid].code)
                )
        self.select(n, True)

    def closeup(self, idx):
        if self.index < 0:
            return
        self.canvas.scene.scale = max(24.0, self.canvas.scene.scale)
        self.select(self.index, True)

    def choose_point(self, n):
        if n < 0:
            self.clear_selection()
            return
        if self.pathbar.isVisible():
            self.back_list()
        self.select(n, False)
        if len(self.near) > 1:
            self.place_list()
            self.select(n, False)

    def schedule(self, *args):
        if not self.filling and self.w and not self.worker:
            self.serial += 1
            if self.search_job:
                self.search_job.requestInterruption()
            self.export_b.setEnabled(False)
            self.timer.start()

    def actor_change(self, index):
        if self.filling or not self.w:
            return
        self.w.center(index)
        self.planner.invalidate()
        self.planner.list_houses()
        self.planner.list_devices()
        if self.planner.mode == "pins":
            self.planner.list_pins()
        self.canvas.player()
        self.filter()

    def layer(self, key, on):
        if self.w:
            self.canvas.scene.options[key] = on
            self.canvas.update()

    def fit_results(self):
        if self.w and self.planner.mode != "loot":
            return self.planner.fit()
        if self.w:
            self.canvas.scene.fit(True)
            self.canvas.position_card()
            self.canvas.update()
            self.viewport_changed()

    def prepare_icons(self, w):
        if self.art_job:
            self.art_job.requestInterruption()
            return
        root = atlas.game_root(self.prefs.get("game"))

        def work():
            from localicons import LocalArt

            a = LocalArt()

            def notify(*args):
                if QThread.currentThread().isInterruptionRequested():
                    raise Cancelled()

            a.prepare(root, [w.items[i] for i in w.hits], notify, w.profile)
            from discovery import pronunciation

            for j, rid in enumerate(w.hits):
                if j % 128 == 0:
                    notify()
                pronunciation(w.items[rid].name)
            return a

        self.art_job = Work(work, w)
        self.art_job.finished.connect(self.art_done)
        self.art_job.start()

    def art_done(self):
        task = self.art_job
        self.art_job = None
        task.deleteLater()
        if self.closing:
            self.close()
            return
        if task.token is self.w:
            self.w.art = task.value
            if task.error and not isinstance(task.error, Cancelled):
                self.w.warnings.append("未能载入本机物品图标，已使用等级标识。")
                self.info.setText(f"扫描详情 ({len(self.w.warnings)})")
            self.results.viewport().update()
            if self.index >= 0:
                self.select(self.index, False)
        elif self.w:
            self.prepare_icons(self.w)

    def filter(self):
        if self.filling or not self.w or self.worker or self.closing:
            return
        self.timer.stop()
        self.serial += 1
        self.more.setText(
            "筛选"
            + (
                " •"
                if self.radius.currentIndex() > 0
                or self.source.currentIndex() > 0
                or self.mod.currentIndex() > 0
                or not self.hidden.isChecked()
                else ""
            )
        )
        q = Query(
            self.search.text(),
            self.rank.currentData(),
            self.kind.currentData(),
            self.source.currentData(),
            self.floor.currentData(),
            self.mod.currentData(),
            self.radius.currentData(),
            self.starred.isChecked(),
            self.hidden.isChecked(),
            self.order.currentData(),
        )
        if self.search_job:
            self.search_job.requestInterruption()
            self.again = True
            return
        diff = self.diff if self.only_added.isChecked() else None
        view = self.canvas.scene.bounds() if self.view_only.isChecked() else None
        prefs = dict(self.prefs)
        w = self.w

        def checkpoint():
            if QThread.currentThread().isInterruptionRequested():
                raise Cancelled()

        def work():
            return collect(w, q, prefs, diff=diff, view=view, checkpoint=checkpoint)

        if (
            not self.offline
            and w.stats["stacks"] + w.stats["ground"] + w.stats["vehicle_stacks"] > 50000
        ):
            self.count.setText("正在筛选…")
            self.search_job = Work(work, self.serial)
            self.search_job.finished.connect(self.finish_search)
            self.search_job.start()
            self.export_b.setEnabled(False)
        else:
            self.render_result(work())

    def finish_search(self):
        task = self.search_job
        self.search_job = None
        task.deleteLater()
        if self.closing:
            self.close()
            return
        if self.worker:
            return
        if self.again:
            self.again = False
            if not self.timer.isActive():
                self.filter()
            return
        if task.token != self.serial:
            return
        if task.error:
            self.count.setText("筛选失败")
            self.toast(str(task.error))
            return
        self.render_result(task.value)

    def render_result(self, result):
        self.export_b.setEnabled(True)
        token = self.restore_key
        if not token and self.index >= 0 and self.model.w is self.w:
            token = stamp(self.w, self.model.rows[self.index])
        self.restore_key = None
        self.result = result
        hits = result.rows
        self.pathbar.hide()
        self.model.replace(self.w, result, self.prefs.get("favorites", []), self.group_btn.isChecked())
        compact = f"{len(hits) / 10000:.1f} 万" if len(hits) >= 100000 else f"{len(hits):,}"
        self.count.setText(f"{len(result.groups):,} 种 · {compact} 条")
        self.count.setToolTip(
            f"{len(result.groups):,} 种，{len(hits):,} 条，{result.count:,} 件，{len(result.indexed[0]):,} 处物资"
        )
        self.results.setVisible(bool(hits))
        self.nothing.setVisible(not hits)
        self.empty_msg.setText(
            "视野内没有匹配结果，可取消视野限制。"
            if self.view_only.isChecked()
            else (
                "还没有匹配的关注物品，试试在详情页点关注。"
                if self.starred.isChecked()
                else "散落物大多为普通评级，试试切换到全部评级。"
                if self.source.currentData() == "ground" and self.rank.currentData()
                else "当前为" + self.rank.currentText() + "，可放宽筛选或换个关键词。"
            )
        )
        if not hits and self.source.currentData() == "cars" and not self.w.has_vehicles:
            self.count.setText("车辆数据未读取")
            self.count.setToolTip("请查看上方数据提示")
            self.empty_msg.setText("车内物资未读取。请打开含有可用 vehicles.db 的完整存档。")
        s = self.canvas.scene
        s.floor = self.floor.currentData()
        s.selected = None
        self.canvas.level.setText(
            ("B" + str(-s.floor) if s.floor < 0 else f"{s.floor + 1}F")
            if isinstance(s.floor, int)
            else {"all": "全部", "unknown": "待定", "underground": "地下"}.get(s.floor, "全部")
        )
        s.set_hits(hits, result.indexed)
        self.index = -1
        self.details.hide()
        drill = self.drill
        self.drill = None
        if token and hits and self.planner.mode == "loot":
            rid = next((rid for rid in result.groups if self.w.items[rid].code == token[0]), None)
            n = next(
                (
                    k
                    for k in result.by_item.get(rid, ())
                    if hits[k].at.key == token[1] and stamp(self.w, hits[k]) == token
                ),
                None,
            )
            if n is not None:
                self.select(n, False)
                if drill and drill[0] == "item" and drill[1] == token[0]:
                    self.show_positions(result.positions(rid), self.w.items[rid].name, drill, True)
                    self.select(n, False)
                elif drill and drill[0] == "tile" and drill[1:] == (hits[n].at.u, hits[n].at.v):
                    self.place_list(True)
                    self.select(n, False)
        self.canvas.update()

    def snapshot(self):
        s = self.canvas.scene
        return dict(
            world=self.w.uid,
            actor=self.actor.currentText(),
            anchor=self.w.anchor,
            drill=self.drill,
            view=(s.cx, s.cy, s.scale),
            values=[
                combo.currentData()
                for combo in (
                    self.kind,
                    self.rank,
                    self.floor,
                    self.radius,
                    self.source,
                    self.mod,
                    self.order,
                )
            ],
            selected=stamp(self.w, self.model.rows[self.index]) if self.index >= 0 else None,
        )

    def restore(self, d):
        self.filling = True
        for c, val in zip(
            (self.kind, self.rank, self.floor, self.radius, self.source, self.mod, self.order),
            d["values"],
        ):
            c.setCurrentIndex(max(0, c.findData(val)))
        if d["anchor"]:
            self.w.anchor = d["anchor"]
            if not self.w.players:
                self.actor.clear()
            self.actor.addItem(d["anchor"][0])
            self.actor.setEnabled(True)
            self.radius.setEnabled(True)
        self.actor.setCurrentIndex(max(0, self.actor.findText(d["actor"])))
        self.w.center(self.actor.currentIndex())
        s = self.canvas.scene
        s.cx, s.cy, s.scale = d["view"]
        self.restore_key = d["selected"]
        self.drill = d.get("drill")
        self.only_added.setChecked(False)
        self.filling = False
        self.filter()

    def closeEvent(self, event):
        self.closing = True
        self.auto_cancel()
        self.timer.stop()
        active = [task for task in (self.worker, self.art_job, self.search_job, self.auto_job) if task]
        if active:
            for task in active:
                task.requestInterruption()
            event.ignore()
            QTimer.singleShot(120, self.close)
        else:
            if not self.offline and self.w and not self.side.isHidden():
                self.prefs["sidebar"] = self.side.width()
                self.remember()
            event.accept()

    def select(self, n, focus):
        if not 0 <= n < len(self.model.rows):
            return
        self.index = n
        h = self.model.rows[n]
        i = self.w.items[h.rid]
        b = h.at
        self.filling = True
        try:
            visible = self.model.display_index(n)
        except ValueError:
            self.drill = None
            self.pathbar.hide()
            self.model.replace(
                self.w, self.result, self.prefs.get("favorites", []), self.group_btn.isChecked()
            )
            visible = self.model.display_index(n)
        idx = self.model.index(visible)
        self.results.setCurrentIndex(idx)
        self.results.scrollTo(idx)
        self.filling = False
        self.canvas.target(n, focus)
        self.details.show()
        shorten(
            self.itemname,
            f"{GRADES[i.rank]}   {i.name}  ×{h.count}",
            min(288, max(160, self.canvas.width() - 265)),
        )
        self.itemname.setStyleSheet(f"color:{grade_color(i.rank, self.model.dark)}")
        self.grade.setCurrentIndex(self.prefs.get("ratings", {}).get(i.code, -1) + 1)
        self.grade.setToolTip(f"当前评级 {GRADES[i.rank]}，内置评级 {GRADES[i.base]}。可手动指定。")
        star = i.code in self.prefs.get("favorites", [])
        self.follow.setText("已关注" if star else "关注")
        self.follow.setIcon(
            icon("star", "#b67c19" if star else ("#c1ddd3" if self.model.dark else "#42605f"))
        )
        txtloc = f"{b.coords}{b.entrance}   ·   {b.room} / {b.kind}"
        if distance(b):
            txtloc += "   ·   " + heading(self.w, b) + " " + distance(b)
        shorten(self.loc, txtloc, min(424, self.canvas.width() - 118))
        shorten(
            self.identifier,
            f"{level_name(b.z)} · {b.status}   ·   {i.code}    /    {i.mod}    /    {b.source}   +{h.off}",
            min(424, self.canvas.width() - 118),
        )
        self.house_b.setEnabled(bool(b.building))
        self.house_b.setToolTip("查看这栋建筑的全部物资" if b.building else "该位置未能归属到唯一建筑")
        self.mark.setText(
            "撤销标记" if b.key in self.prefs.get("checked", {}).get(self.w.uid, []) else "标已搜刮"
        )
        self.copy.setEnabled(b.x is not None)
        self.tele.setEnabled(b.z is not None)
        self.copy.setText("复制坐标" if b.z is not None else "复制 XY")
        s = self.canvas.scene
        if not hasattr(s, "same_tile") or s.same_tile[0] != (b.u, b.v):
            s.same_tile = (
                (b.u, b.v),
                sorted(
                    k
                    for place, _ in s.by_cell.get((int(b.u // 256), int(b.v // 256)), [])
                    if (place.u, place.v) == (b.u, b.v)
                    for k in s.marker_rows[place]
                ),
            )
        self.near = s.same_tile[1]
        self.which.setText(f"{self.near.index(n) + 1} / {len(self.near)}")
        self.which.setToolTip("同一平面位置的所有匹配项，可能来自不同容器或楼层。")
        for c in [self.prev, self.next, self.which]:
            c.setVisible(len(self.near) > 1)

        self.at_here.setVisible(len(self.near) > 1)
        self.canvas.position_card()
        if focus:
            self.viewport_changed()

    def clear_selection(self):
        if not self.w:
            return
        self.index = -1
        self.details.hide()
        self.results.clearSelection()
        self.results.setCurrentIndex(self.model.index(-1))
        self.canvas.target(-1, False)

    def cycle(self, k):
        if self.index in self.near:
            self.select(self.near[(self.near.index(self.index) + k) % len(self.near)], False)

    def rate(self, n):
        if self.index < 0:
            return
        hit = self.model.rows[self.index]
        i = self.w.items[hit.rid]
        rules = self.prefs.setdefault("ratings", {})
        if n:
            rules[i.code] = n - 1
        else:
            rules.pop(i.code, None)
        i.apply(self.prefs)
        for b in self.w.atlas.town.houses.values():
            if hit.rid in b.counts:
                b.score(self.w.items)
        self.remember()
        self.filter()

    def follow_id(self):
        if self.index < 0:
            return
        h = self.model.rows[self.index]
        code = self.w.items[h.rid].code
        fav = self.prefs.setdefault("favorites", [])
        if code in fav:
            fav.remove(code)
        else:
            fav.append(code)
        self.remember()
        self.model.stars = set(fav)
        self.results.viewport().update()
        if self.starred.isChecked():
            self.filter()
        else:
            self.select(self.index, False)

    def mark_place(self):
        if self.index < 0:
            return
        k = self.model.rows[self.index].at.key
        checked = self.prefs.setdefault("checked", {}).setdefault(self.w.uid, [])
        self.planner.invalidate()
        self.last_mark = (k, k in checked)
        self.undo_b.show()
        if k in checked:
            checked.remove(k)
            self.toast("已撤销本机搜刮标记")
        else:
            checked.append(k)
            self.toast("已标记此处，可按 Ctrl+Z 撤销")
        self.remember()
        if self.hidden.isChecked():
            self.filter()
        else:
            self.select(self.index, False)

    def toast(self, s):
        from PySide6.QtWidgets import QToolTip

        QToolTip.showText(self.canvas.mapToGlobal(self.canvas.rect().center()), s, self.canvas)

    def copy_pos(self, command):
        if self.index < 0:
            return
        p = self.model.rows[self.index].at
        if p.x is None or (command and p.z is None):
            return
        v = f"{p.x},{p.y}" + (f",{p.z}" if p.z is not None else "")
        QApplication.clipboard().setText(("/teleportto " if command else "") + v)
        self.toast("已复制  " + v)

    def csv(self):
        if not self.w:
            return
        p, _ = QFileDialog.getSaveFileName(
            self, "保存当前筛选结果", "物资雷达-筛选结果.csv", "CSV (*.csv)"
        )
        if not p:
            return
        try:
            export_csv(p, self.w, self.model.rows)
            self.toast(f"已导出 {len(self.model.rows):,} 条记录")
        except OSError as e:
            QMessageBox.warning(self, "导出失败", str(e))

    def png(self):
        if not self.w:
            return
        p, _ = QFileDialog.getSaveFileName(self, "导出当前地图", "物资雷达-当前视野.png", "PNG (*.png)")
        if not p:
            return
        v = self.canvas.scene
        img = v.image(v.width * 2, v.height * 2)
        self.canvas.update()
        if img.save(p, "PNG"):
            self.toast("已导出当前视野")
        else:
            QMessageBox.warning(self, "导出失败", "无法写入图片，请检查路径与剩余空间。")
