# 蘇清 · 僵毁物资雷达

[简体中文](#简体中文) · [English](#english)

## 简体中文

在《僵尸毁灭工程》存档里搜索物资、定位到具体容器、筛选疑似幸存者屋，再按购物清单安排一次搜刮。适用于 **Project Zomboid B42.22.2**，界面为简体中文。只读本机文件，无需启动游戏或安装服务器模组。

**[下载 v0.3.0 Windows x64 便携包](https://github.com/suching8848/suqing-pz-loot-radar/releases/download/v0.3.0/SuQingLootRadar-v0.3.0-Windows-x64.zip)** · [发布说明与校验文件](https://github.com/suching8848/suqing-pz-loot-radar/releases/tag/v0.3.0)

解压后双击 `SuQingLootRadar-v0.3.0.exe`，把单人世界目录或自己有权读取的服务器备份拖入窗口。便携包已带运行环境。地图和物品图标取自本机游戏与模组，底图缺失时可在设置里指定含 `media` 的游戏目录。

本版通过了 25 项自动化测试，并完成实际存档的离线扫描。窗口交互和候选房屋的现场核对仍待玩家验证。反馈问题时请隐去角色名、坐标和本机路径，避免公开上传存档、数据库、全量导出或缓存。

### 先选你要做的事

| 目标 | 入口 |
|---|---|
| 找到一种物资 | 选“物资”，按 Ctrl+F 搜索。默认只看 S 及以上，普通物资先选“全部评级”。 |
| 看一栋楼有什么 | 点击地图上的房间，或从物品详情点“查看整栋”。点中物品标记时，右键也可查看建筑。 |
| 找疑似幸存者屋 | 选“建筑”，点“幸存者屋”，再点“定位建筑”。也可以直接点地图上带字的圆标。 |
| 安排一次搜刮 | 在“清单”里搜索物品并设置数量。点“规划路线”，选一站再点“本站明细”。 |
| 标注基地或车辆 | 右键地图点“在此添加地标”。在“地标”页可设为参照点或勾选为途经点。 |

### 建筑和幸存者屋

“建筑”默认列出有物资且未整栋标记的建筑。可按距离、价值或数量排序，也能按建筑名称、代表坐标或物品名搜索。切换为“所有建筑”可查看没有可识别物资的建筑。点进一栋楼可以按房间、容器或物品继续找，点击记录会定位到相应格子。

- **范围**。建筑由本机地图的房间归属确定。建筑列表独立于物资页的筛选条件，整栋统计包含已标记的容器。车辆、室外及归属不清的位置保留在物资页。楼层未知时只归入平面位置唯一匹配的建筑。动态地下室只在入口能关联到唯一房屋时并入。地图缺失、模组版本差异、存档仅覆盖部分区块、改建房屋等都会影响归属。建筑代表点来自主房间，实际物品要看逐条坐标。
- **价值**。先比较整栋的最高物品评级，再按价值分排序。普通、B、A、S、SS、SSS 每件分别计 1、3、9、30、90、270 分，每个物品 ID 最多计 5 件。总件数与 S 及以上件数仍按实际可识别记录汇总。变更单品评级和关键词规则会影响排序。
- **整栋标记**。在建筑详情点“整栋已搜”，物资页默认隐藏已标记的内容，规划时也会跳过这栋楼。可用 Ctrl+Z 撤销最近的标记，或在“建筑 → 已搜刮”中选中建筑再点“撤销整栋”。此前手动标记的单个容器会保留。
- **导出**。顶栏“导出”可以保存全部建筑或幸存者屋候选 CSV，包含坐标、到参照点的距离、封板数、评级、数量、覆盖状态与判断依据。两份建筑 CSV 都包含已标记建筑，独立于物资页的筛选。候选表包含手动确认，省略手动排除。

| 地图标记 | 含义 |
|---|---|
| 橙色“幸” | 高度疑似。符合住宅条件，已读到到访和全部房间探索标记，至少三个不同位置有一楼外墙木板，未计入金属封板。|
| 棕色“疑” | 可能。符合住宅条件，至少两个不同位置有一楼外墙木板，到访记录未明确为否，但缺少其他佐证或有混合封板。|
| 绿色“幸” | 玩家在建筑详情手动确认。误报可选“排除误报”，之后仍可在“手动排除”中恢复“自动判断”。|

自动判断要求卧室、卫生间、厨房或客厅的住宅组合，房间数不超过 20，排除带 empty 或 derelict 房间的建筑。门窗外侧或边缘同一平面位置重复封板只算一次，相邻两栋归属不清的位置不计。地图缺少 map_meta.bin 时只能给出“可能”。到访与探索标记也可能由游戏事件设置，无法证明玩家去过。玩家基地、其他事件和模组建筑可能误报，拆过板的幸存者屋也可能漏报。这里没有可靠的事件来源标识，也不能保证还有稀有物资。自动候选数量和手动修订后的数量可能不同。

### 购物清单、路线与地标

1. 可从物资详情、建筑详情或“清单”搜索添加物品。填写本次需要的总件数。按物品 ID 区分不同款式。点左侧勾选符号或选中后按空格暂停某一项，点行后可以修改数量或移除。
2. 路线从当前参照点出发。无角色和自定参照时，从当前地图中心出发。地标可命名为基地、车辆、目标或备注。设为参照点用于指定起点，勾选途经用于指定中途要去的位置。
3. 规划使用当前存档中可定位且未标记的记录，独立于物资页的评级、范围与文字筛选。尽量合并同一栋的目标物品，室外和车辆单独成站。仅定位到区块的物资不会用于凑数。查不到足量物品时会显示未安排件数。
4. 规划会权衡路程和可满足的需求，再调整站点顺序。大范围搜索会优先保留附近和储量高的地点。每轮最多 60 站，建议把大清单分次规划。虚线是平面直线估算，不考虑河流、路网、门窗、楼层或安全状况，也不保证数学最短路线。
5. 点击地图上的序号或清单中的站点，点“本站明细”定位每个容器。清单内的“导出”可保存带数量的路线文本。顶栏“导出 → 当前地图”可保存带图层的 PNG。清单、站点选择、标记或起点变更后可重新规划。F5 刷新当前世界时会重新计算已有路线。
6. 清单、地标、手动判断、搜刮记录按世界保存在本机。关闭应用后，重新打开存档可从保留的清单再次规划。重新开档、世界标识缺失、字典或地图资源变化可能导致原标记不再匹配。地标独立于游戏内地图。

### 界面与快捷键

默认使用深色面板和浅色地图，点右上角太阳或月亮切换主题。齿轮里的界面字号有 13、15、16、18 四档。拖动列表与地图之间的分隔线调整宽度，Ctrl+B 收起或展开列表。主题、字号、合并方式和侧栏宽度保存在本机。

| 操作 | 用法 |
|---|---|
| 搜索 | Ctrl+F 聚焦搜索框。可用中文、英文、物品 ID、模组 ID、拼音首字母或连续拼音。输入 `cqbb` 可查“传奇背包”。拼音依赖当前中文显示名和本机翻译，多音字可能有偏差。|
| 组合搜索 | `传奇 背包` 要求两个词同时命中。`传奇背包，发电机` 匹配任一组。按回车或选中结果收录常用词，搜索框右侧时钟可回看和清空历史。|
| 展开位置 | “合并”打开时，同一物品显示总件数、容器数和最近距离。点击多条记录的物品按距离查看位置。关闭“合并”会逐条显示。Esc 返回或收起详情。|
| 地图范围 | 开启“视野内”后，平移或缩放会重新筛选。右键地图可设临时参照点、查看 100 格内的结果或复制坐标。参照点只保留到本次查看结束。|
| 楼层 | 在地图上方选择楼层，也可用右侧上下箭头或 Alt+↑、Alt+↓。同一平面格有多个匹配项时可打开同格清单，楼层以每条记录的 Z 值为准。|
| 刷新 | 按 F5 重新读取当前来源，保留搜索、筛选、视野和参照点。选中项仍匹配时尽量恢复详情。结束旧档对比。|

### 首次使用

1. 双击 `SuQingLootRadar-v0.3.0.exe`。也可以把一份存档直接拖到 EXE 图标上。主页列出最近打开、本机可发现的存档和桌面上的服务器面板备份。
2. 将世界文件夹、`map` 目录、`.tar.gz`、`.tgz`、`.tar` 或 `.zip` 拖到窗口。多世界包会让你选择一个世界。优先使用停服或退出游戏后保存的快照。
3. 单独导入地图时，可将 `map` 和同一世界的 `WorldDictionary.bin` 或 `WorldDictionaryReadable.lua` 一起拖入。目录旁存在字典会自动读取。跨世界借用字典可能把物品全部识别错。
4. 初始显示 S、SS、SSS。搜索、清空搜索框和切换关注都会保留评级。普通物品可先选“全部评级”。没有结果时可点“放宽筛选，保留搜索词”，这会同时显示已标记容器。点“重置”恢复默认筛选。
5. 单击列表定位，双击放大。拖动平移，滚轮缩放。点地图上的名称或圆点查看详情。数字标记表示聚合的容器数，名称后面的加号表示其他匹配记录数。点击多处聚合点会放大。
6. 点“参照”切换存活角色。蓝色箭头代表参照角色，距离按水平直线计算。选择“定位结果”可同时看到筛选结果与参照角色。右侧十字回到角色，四角按钮适应全部已保存区块。
7. “图层”可显示车辆、地下室入口、封板线索和热力图。热力图按当前匹配物资的评级与记录密度计算。开启覆盖图层后，深色区域没有可用的区块数据。

### 关注、评级与导出

- 在详情里关注某个物品 ID，或为它指定单独评级。右上角设置支持关键词规则，例如 `传奇 = SS`。规则从上到下取第一条命中，单品手动评级优先。评级是一套可调整的搜刮偏好。
- “标已搜刮”只记录到本机。点底栏“撤销”或按 Ctrl+Z 可撤销最近一次标记变化。取消“隐藏已搜刮”后可在详情中撤销。标记按世界及容器保存。容器被搬动、同格容器顺序发生改变、字典变化或缺失世界标识时，旧标记可能需要重设。
- “导出”保存当前结果 CSV 或当前视野 PNG。即使合并结果或展开某一组，CSV 仍导出全部符合当前筛选的记录。CSV 包含角色名、物品 ID、坐标、来源和字节偏移，请按需要决定分享范围。
- “复制坐标”与“复制指令”只写入剪贴板。Z=0 是一楼，Z=1 是二楼，负数是地下。楼层不明时禁用传送指令。推算坐标可能是不可站立的家具或车辆所在格，传送前请先判断周边环境。

### 比较两个时刻

先打开新档，在顶栏“对比”菜单选择“对比旧存档压缩包”或“对比旧存档文件夹”。两份世界标识须一致。优先以存档世界生成数据识别，缺少时采用世界名与字典的组合。请自行确认是同一次开档的不同快照。

- 窗口分别报告同范围物品增减、新覆盖区块和这次没有数据的区块。可导出差额 CSV。勾选“仅看增加和新覆盖”会显示相关位置当前的匹配物资，数量是现有件数。
- 一般按物品 ID 和容器比较。遇到楼层不确定时，该区块的对应物品改为按区块汇总。车辆库缺失时跳过车内对比。容器移动、刷新、模组变化都可能造成差异，无法由此推断谁拿走了某件物品。
- 刷新或打开别的存档后结束当次对比。对比旧档时会在内存中同时保留两份数据，大型世界请预留内存。

### 范围和兼容性

- 支持 B42 常规区块格式 249、250、251。实际大档验证覆盖 249 和 251。区块完整性按文件长度和 CRC 检查。其余版本、调试格式或损坏区块会提示。仅有客户端空缓存、地图素材或缩略图时无法得出物品清单。
- 从世界字典和具名容器结构识别物品。从区块内的高度位掩码、格子顺序及楼层边界推算位置。它并未完整反序列化游戏的每一种对象，可能漏检或误判。问号表示位置存在歧义，只有区块信息时标在 8×8 范围中点。
- 车辆使用数据库里的车辆保存位置，车内物资与地图容器分别统计。未覆盖散落物、尸体、角色背包及包内的嵌套物资。存档里没有生成的物品无法预测。封板仅是线索，无法证明属于幸存者屋。
- 优先读取存档地图顺序，缺失时参考本机同名联机预设。底图用本机游戏和工坊的 worldmap XML、lotheader 与存档地下室数据绘制，仅加载已保存区块周边。模组地图重叠、用户建造及资源版本差异可能造成偏差。缺少资源时可在设置中指定含 media 的游戏目录，刷新后生效。
- 物品图标按需读取本机游戏和相关模组资源，后台加载期间先显示等级，找不到时使用通用分类图标。一个 ID 有多种贴图时取代表图，实际颜色以游戏内为准。工具不附带游戏贴图。
- 名称来自本机中英文翻译及少量常用别名。翻译缺失时保留英文或物品 ID。定位以源文件为依据，名称与房间可用实际游戏核实。
- F5 刷新。目录以区块修改时间和字节数快速筛选，发生变化时再比对内容摘要。压缩包按区块内容摘要复用。怀疑缓存不一致时点“强制重扫”。默认将偏好、最近路径、标记和解析缓存保存在 `%LOCALAPPDATA%\SuQingLootRadar`，不写回存档。没有联网、自动更新或上传功能。

### 开发与验证

使用 Python 3.13、PySide6 Essentials 和 Qt 原生绘图。依赖与源码入口见[第三方组件说明](THIRD_PARTY_NOTICES.md)。Windows PowerShell 下在源码目录运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe build.py
```

离线校验命令为 `SuQingLootRadar-v0.3.0.exe --check "存档路径" "尚不存在的输出目录"`。成功时输出 summary.txt、ok.json、map.png、loot.csv、buildings.csv、survivors.csv 和私有校验缓存。此入口运行离线数据与组件测试。实际窗口交互和游戏内位置由使用者验收。

## English

**[Download v0.3.0 for Windows x64](https://github.com/suching8848/suqing-pz-loot-radar/releases/download/v0.3.0/SuQingLootRadar-v0.3.0-Windows-x64.zip)** · [Release notes and checksums](https://github.com/suching8848/suqing-pz-loot-radar/releases/tag/v0.3.0)

**SuQing PZ Loot Radar v0.3.0** is a local Windows x64 reader for Project Zomboid B42.22.2. Open the portable EXE and drop a world directory, a map directory, ZIP, TAR, TGZ or TAR.GZ archive. Standalone maps require the matching world dictionary. No game process, server mod or online service is required.

The Chinese interface provides an offline vector map, Chinese/English/ID search, graded filters, player-relative distances, vehicle contents, saved basement and barricade clues, a heat map, local favorites and loot marks. Use the Compare button to compare an older snapshot of the same world. Search by pinyin initials, combine words with spaces, or separate alternatives with commas. Filters remain active while searching. Toggle grouping for individual records, or click a group for its nearest locations. Ctrl+B toggles the sidebar. F5 restores the map and selection where possible. Ctrl+Z undoes the latest loot mark. The app uses local game art when available, with generic symbols as a fallback. CSV and PNG exports reflect the active filters and map view. Local preferences and caches are in `%LOCALAPPDATA%\SuQingLootRadar`.

**Building and trip planning.** Select a room or the Buildings tab to browse all assigned containers, rank a building by its best grade and weighted quantities, or mark the building searched. Orange and brown badges flag possible survivor houses using residential room layout, distinct ground-floor barricades and saved exploration flags. Green indicates manual confirmation. Other events and player-built bases can look similar. Missing evidence can hide actual sites. Confirm or dismiss a candidate from its details. Separate CSV exports cover all buildings and the candidate list.

Add item quantities to the shopping list and choose any personal waypoints. The planner combines pickups in one building, skips marked locations and reports unmet quantities. It uses estimated straight-line distances from the selected reference or map center, with up to 60 stops per trip. It does not check roads, obstacles or access. Review pickup details for each container and export the itinerary as text. Pins, reviews and lists are saved locally per world.

The parser targets ordinary chunk formats 249–251. Formats 249 and 251 were checked on actual saves. Only identifiable saved containers are counted. The reader estimates tile and floor boundaries and may miss or misplace records. Question marks indicate uncertain positions. Vehicle coordinates refer to the vehicle. Loose items, nested bags, player and corpse inventories are outside this release. Missing coverage is reported separately from quantity decreases. The map uses local game and Workshop resources, which may differ from the server.

All 25 automated tests passed and the packaged reader completed an offline scan of a real save. Desktop interactions and survivor house predictions still need in-game or hands-on confirmation. Only open backups you have permission to read. Remove names, coordinates and local paths from issue reports. Keep raw saves, databases, caches and full exports private.

Build with Python 3.13 and the commands above. `--check INPUT NEW_DIRECTORY` runs a headless scan, exports a map and report, and creates a private test cache. The package does not include game assets or saves. See [third-party components and source links](THIRD_PARTY_NOTICES.md).
