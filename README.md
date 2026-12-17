# 蘇清 · 僵毁物资雷达

[简体中文](#简体中文) · [English](#english)

## 简体中文

在《僵尸毁灭工程》存档里搜索物资和已放置设备，定位到容器或散落物，筛选疑似幸存者屋，再按购物清单安排一次搜刮。适用于 **Project Zomboid B42.23.0 和 B42.22.2**，界面为简体中文。只读本机文件，无需启动游戏或安装服务器模组。

**v0.5.2 · Windows x64 · 单文件运行**  ·  [项目与发布记录](https://github.com/suching8848/suqing-pz-loot-radar/releases)

双击 `SuQingLootRadar-v0.5.2.exe`，把单人世界目录或自己有权读取的服务器备份拖入窗口。EXE 自带运行环境，无需安装 Python。地图和物品图标取自本机游戏与模组，底图缺失时可在设置里指定含 `media` 的游戏目录。

### v0.5.2 更新

**升级过的世界可以直接打开。** 雷达能在同一份存档中读取格式 249、250、251 和 253 的区块，恢复新版区块内的物资和设备、车内物资、建筑探索记录及地下室入口。无需重新存档或手动删除缓存。首次打开会建立独立的新版缓存，保留已有的收藏、标记、清单和偏好。

**模组按存档匹配。** 如果已解析区块、地图顺序、建筑、世界生成或地下室文件的文件头中出现格式 253，雷达按 B42.23.0 匹配本机资源。仅含旧格式时沿用 B42.22.2 的规则。底栏“扫描详情”显示本次匹配分支和各格式区块数量。这个分支用于筛选资源，无法证明存档所用的精确游戏补丁版本。

若提示“暂不支持格式”，请核对雷达支持的版本。重新选择同一目录不能解决格式不兼容。文件确实缺失、损坏或数据库仍在写入时，仍会提示相应限制。

### 使用要点

**幸存者屋识别**　只要符合住宅条件且一楼外墙有至少 2 处木板封挡，雷达就会将其列入候选。即使服务器备份里的到访或探索标记为否、缺失或尚未跟上区块的变化，也能看到棕色“疑”。打开“建筑 → 幸存者屋”可直接查看每栋房屋的木板位置数。重新打开存档即可按新规则判断，已有搜刮标记和手动判断会保留。

| 想做的事 | 操作 |
| --- | --- |
| 换电脑、换存档或找不到模组 | 点底栏“模组兼容”，核对名单来源，按需点“关联服务器 INI”或“资源设置”。 |
| 找模组设备 | 进入“设备 → 模组设备”。可在“模组兼容”中切换到“设备规则”查看可识别的实体。 |
| 找发电机、熔炉、织布机 | 打开“设备”，选择类别或输入关键词。点列表跳到设备，点“定位设备”查看所有筛选结果。 |
| 忽略地图顺序提醒 | 若提示“地图顺序来自本机同名预设”，核对后可点黄条右侧的“忽略”。底栏“扫描详情”里可恢复。 |
| 查看数据缺项 | 看到顶部“数据不全”时，点“查看缺项与补齐方法”。可以直接打开完整存档目录。 |
| 只找散落物 | 在“物资”页打开“筛选”，把“全部来源”改成“地面散落”。查普通物品时把评级改为“全部评级”。 |
| 找地下的物资 | 将楼层改为“仅地下室”，也能单选具体的负数楼层。选中物品后查看定位卡上的入口线索。 |
| 跟踪存档变化 | 勾选窗口底栏的“自动刷新”。开关保存在本机，默认关闭。要立即重读可按 F5。 |

### 不同存档使用不同模组

打开底栏 **模组兼容**，也可以从“扫描详情”进入。默认按名单顺序列出来源，支持按名称、Mod ID、工坊编号搜索。切换筛选可看需处理的项目、重复来源、历史残留及设备规则。选中一行可核对本机路径和采用的分支。“导出 CSV”保存当前筛选的四列，省略本机路径。

- **名单来源**　优先读取世界的 `mods.txt`。没有可用名单时，会尝试当前世界手动关联的 INI、压缩包里 `Server/<世界名>.ini` 或本机同名预设。找不到可用配置时显示“世界字典推断”，仅能推断仍有物品定义的来源，可能缺少地图、翻译、纯功能模组及实际加载顺序。个人主菜单启用名单不参与匹配。
- **换电脑或使用服务器备份**　需要时点“关联服务器 INI”，选择与该存档配套的文件。只解析 `Mods`、`WorkshopItems`、`Map` 三项。关联路径按世界保存在本机。不要公开分享服务器 INI。点“自动识别”可撤销手动关联，“停用预设”会跳过服务器配置。配置与物品来源明显冲突时雷达会提示并跳过该配置。名单吻合仍无法证明云服和本机的模组文件完全一样。
- **资源匹配**　自动发现 Steam 库和用户目录下的 `Zomboid/mods`。在设置中可指定游戏目录，以及额外的 Steam 库或 `steamapps/workshop/content/108600`。按启用顺序加载资源，同一模组先读 common，再读适用的版本目录。服务器提供工坊清单时仅采用清单中的来源，按清单顺序和库优先级选取。其余情况优先本地副本。重复来源可点选核对，版本不符表示找不到适合当前存档的分支或超出声明的游戏版本范围。不会订阅、安装、启停或执行模组脚本。
- **同一世界，资源不同**　默认评级和分类依据物品 ID 与内置别名。手动评级和关键词仍优先，针对显示名的自定义关键词会受翻译影响。缺本机模组时，已识别的物品保留 ID、数量、坐标与导出，名称或图标可能简化，房间与建筑也可能缺失。请切到“全部评级”后按 ID 搜索。“本机资源待核对”可先检查设置和对应模组，无需立即重新下载存档。
- **历史残留**　只有世界字典明确标为已移除的物品才按历史记录处理。面板显示每个旧 ID 与读取到的件数，物资、路线和导出排除这些记录。两次扫描中任一字典标为已移除的 ID 均跳过差额计算。
- **刷新**　通过面板或设置更改路径后会重读当前存档。改动外部 INI、工坊资源或设备规则文件本身后，按 F5 重新读取。设备规则变化时会重新解析区块，首次读取大档可能需要几分钟。

### 模组设备与自定义规则

“设备 → 模组设备”可查找已保存的设备，地图用“机”标记。底栏“模组兼容 → 设备规则”列出当前世界适用的规则。内置 21 条规则覆盖 5 个模组中的部分设备。

| Mod ID | 识别对象 |
| --- | --- |
| `Waterpipes` | 洒水器、水泵 |
| `Chinesecuisine4213` | 肠粉蒸板机、啤酒和果酒酿造桶、白酒酿造缸、榨汁机、碾米机、过滤器 |
| `TerziMasasi` | 普通与高级裁缝台 |
| `SuQingFreshnessFridge` | 返鲜冰箱 |
| `LULB42` | 九种传奇冰箱 |

可在设置的“设备”栏选择 UTF-8 JSON 数组文件，清空路径恢复内置规则。以下示例对应虚构的双格压机，便于测试扩展格式。

```json
[
  {
    "mod": "DemoCraft",
    "entity": "DemoCraft.LinenPress",
    "name": "亚麻压机",
    "tiledef": 6111,
    "sheet": 1,
    "layouts": [[[0, 1]], [[3], [2]]]
  }
]
```

`mod` 是 Mod ID，`entity` 是完整实体 ID，`name` 是显示名。`tiledef` 取模组声明的编号（1–16381），`sheet` 从 1 开始（最大 512）。`layouts` 依次列出每个朝向的矩形占地，按行从上到下、按列从左到右，每格写图块编号（0–511）。示例表示横排两格或竖排两格。文件上限 1 MiB、128 条，每种设备最多 16 个朝向，每个朝向最多 8×8 格。

只有当前名单或可推断来源中包含对应模组，且区块中图块和实体标记都匹配时才识别。仅支持这种 B42 存储方式。冲突或无效的扩展规则会有提示，内置规则仍生效。模组改版、特殊脚本、自定义存储或不完整区块可能导致漏检。多格设备只识别部分格子时会标为待核实。

### 已放置的设备

“设备”页列出已保存区块里的四种原版发电机、原始熔炉、熔炉、高炉、织布机和简易织布机。地图圆标分别用“电”“炉”“织”表示。按 Ctrl+F 输入名称、英文 ID、房间或坐标，按回车定位第一条。选好角色或自设参照点后，按水平距离排序。可复制坐标、设为地标，或点“导出列表”保存本次筛选的设备 CSV。

设备与物资分别统计。要找装在容器或车辆里的发电机，请在“物资”页切换到“全部评级”。设备搜索不推测未保存区域的刷新点，也无法判断设备状态、能否搬走或是否可用。模组设备仅覆盖已启用规则。

多格设备按占地、朝向和楼层合并。只识别到部分格子时标为“待核实”，坐标指向实际读到的一格。楼层不能确定时只提供 XY，只有区块信息时用问号标记区块中心。不同设备若标记重合，可从左侧逐条定位。

### 服务器存档的地图顺序

服务器备份可能没有 `map_ver.bin`。当雷达从本机 `Zomboid/Server` 中的同名 `.ini` 读到 `Map=`，相应地图也都能加载时，顶部会注明地图顺序来自本机同名预设。点“查看详情”可核对实际加载的顺序。

确认与服务器一致后，可点黄条右侧的**忽略**。这个选择只保存在本机，按世界标识、世界名和地图顺序匹配。刷新、重启或导入同一世界的新备份后仍然有效。要重新显示黄条，点底栏“扫描详情”中的“恢复地图顺序提醒”。

地图顺序改变后会重新提醒。缺失车辆库、地图资源不全、区块损坏、地图顺序文件无法解析或自动刷新失败时，相应提示仍然可见，不能通过这个按钮隐藏。

### 出现“数据不全”时

优先选择完整的世界目录。直接选原位置的 `map` 时，工具也会在上一级查找配套文件。单独拷走的 `map` 至少需要同一世界的 `WorldDictionary.bin` 或 `WorldDictionaryReadable.lua`，否则导入会暂停并提示选择字典。只提供字典仍可能缺少下列数据。

| 配套文件 | 未能读取时的影响 |
| --- | --- |
| `vehicles.db` | 无法完整列出车辆和车内物资。对比时跳过车内差额。 |
| `players.db` | 缺少角色参照点。可用地图右键设置临时参照点。 |
| `map_basements.bin` | 动态地下室房间和入口线索受限，区块内已识别的负数楼层仍可查。 |
| `map_meta.bin` | 缺少探索状态，影响幸存者屋的判断。 |
| `map_ver.bin` | 若也找不到可用的服务器配置，地图顺序不确定，可能影响模组建筑和房间匹配。 |
| `map_worldgen.bin` | 改用世界名和字典识别世界，可能影响个人标记或新旧档对比。 |

缺失提示表示对应结果有局限。部分存档本身就不含某些文件。工具不能判断从未保存过的区域是否有设备，也无法在首次导入时发现所有被删去的区块。

若出现提示，可改开退出游戏或停服后取得的完整快照。同一快照的配套文件须与 `map` 文件夹同级。目录补齐后按 F5，压缩包可重新打包并打开。自动刷新遇到新增缺项或可用区块减少时会保留上次结果并提示。新建世界和旧世界的文件不能混用。

### 物资与刷新

**地面和摆放物**　读取独立保存在格子里的物品，包含桌面等位置的摆放物。每个有效对象计一件，包只计外层。选择单件可以标记已搜，也能加入购物清单。地图容器、地面散落和车辆分开计数。物资 CSV 包含来源和可用的入口坐标，建筑 CSV 另列散落件数。

**楼层和地下室**　按每格实际保存的高度、地面环境数据和楼层边界推算，支持跳层。Z 为 0 表示一楼，Z 为 -2 表示地下二层。只在地下房间与地面入口线索能唯一匹配时附上入口坐标，取物坐标仍在地下。入口是搜索线索，可通行性和实际楼梯位置需要进档确认。边界冲突时保留问号。旧版中定位不完整的容器在本版可能获得新坐标，原有单容器标记可能需要重设。

**自动刷新**　每次后台检查结束约 15 秒后再查。目录按区块、字典和相关文件的修改时间与大小检查，压缩包按原路径、文件时间与大小检查，同时跟踪手动指定的字典。检测到变化时，约 3 秒后复查，读取后再核对。压缩包要刷新同一路径的文件，新文件名需手动打开。写入变化、数据库有待合并日志或新结果有坏区块时保留原结果。世界标识改变会暂停，按 F5 手动确认。对比期间暂停，按 F5 结束对比。后台刷新保留当前筛选、视野和清单并重算已有路线，选中项仍匹配时尽量恢复。

大型存档首次使用本版会重建解析缓存。建议使用退出游戏或停服后取得的完整快照。自动检查依赖文件元数据，若文件内容变了但时间和大小均未变化，请点“强制重扫”。自动刷新仅更新当前存档的显示，不会下载程序更新。

本版已通过 79 项自动化测试，并完成实际存档的离线扫描。窗口交互和游戏内位置仍待玩家验证。反馈问题时请隐去角色名、坐标和本机路径，避免公开上传存档、数据库、全量导出或缓存。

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
| 棕色“疑” | 可能。符合住宅条件且一楼外墙有至少 2 处独立木板封挡，但未达到高度疑似条件。即使到访标记为否，也保留候选。|
| 绿色“幸” | 玩家在建筑详情手动确认。误报可选“排除误报”，之后仍可在“手动排除”中恢复“自动判断”。|

自动判断要求卧室、卫生间、厨房或客厅的住宅组合，房间数不超过 20，排除带 empty 或 derelict 房间的建筑。门窗外侧或边缘同一平面位置重复封板只算一次，相邻两栋归属不清的位置不计。服务器备份中的 `map_meta.bin` 和区块可能在不同时间保存。到访与探索标记仅用于提高置信度，缺少这些数据时最高标为“可能”。这些标记也可能由游戏事件设置，无法证明玩家去过。玩家基地、其他事件和模组建筑可能误报，拆过板的幸存者屋也可能漏报。这里没有可靠的事件来源标识，也不能保证还有稀有物资。自动候选数量和手动修订后的数量可能不同。

### 购物清单、路线与地标

1. 可从物资详情、建筑详情或“清单”搜索添加物品。填写本次需要的总件数。按物品 ID 区分不同款式。点左侧勾选符号或选中后按空格暂停某一项，点行后可以修改数量或移除。
2. 路线从当前参照点出发。无角色和自定参照时，从当前地图中心出发。地标可命名为基地、车辆、目标或备注。设为参照点用于指定起点，勾选途经用于指定中途要去的位置。
3. 规划使用当前存档中可定位且未标记的记录，独立于物资页的评级、范围与文字筛选。尽量合并同一栋的目标物品，室外和车辆单独成站。仅定位到区块的物资不会用于凑数。查不到足量物品时会显示未安排件数。
4. 规划会权衡路程和可满足的需求，再调整站点顺序。大范围搜索会优先保留附近和储量高的地点。每轮最多 60 站，建议把大清单分次规划。虚线是平面直线估算，不考虑河流、路网、门窗、楼层或安全状况，也不保证数学最短路线。
5. 点击地图上的序号或清单中的站点，点“本站明细”查看取物位置。清单内的“导出”可保存带数量的路线文本。顶栏“导出 → 当前地图”可保存带图层的 PNG。清单、站点选择、标记或起点变更后可重新规划。F5 刷新当前世界时会重新计算已有路线。
6. 清单、地标、手动判断、搜刮记录按世界保存在本机。关闭应用后，重新打开存档可从保留的清单再次规划。重新开档、世界标识缺失、字典或地图资源变化可能导致原标记不再匹配。地标独立于游戏内地图。

### 界面与快捷键

默认使用深色面板和浅色地图，点右上角太阳或月亮切换主题。齿轮里的界面字号有 13、15、16、18 四档。拖动列表与地图之间的分隔线调整宽度，Ctrl+B 收起或展开列表。主题、字号、合并方式和侧栏宽度保存在本机。

| 操作 | 用法 |
|---|---|
| 物资搜索 | Ctrl+F 聚焦搜索框。可用中文、英文、物品 ID、模组 ID、拼音首字母或连续拼音。输入 `cqbb` 可查“传奇背包”。拼音依赖当前中文显示名和本机翻译，多音字可能有偏差。|
| 组合搜索 | `传奇 背包` 要求两个词同时命中。`传奇背包，发电机` 匹配任一组。按回车或选中结果收录常用词，搜索框右侧时钟可回看和清空历史。|
| 展开位置 | “合并”打开时，同一物品显示总件数、物资点数和最近距离。点击多条记录的物品按距离查看位置。关闭“合并”会逐条显示。Esc 返回或收起详情。|
| 地图范围 | 开启“视野内”后，平移或缩放会重新筛选。右键地图可设临时参照点、查看 100 格内的结果或复制坐标。参照点只保留到本次查看结束。|
| 楼层 | 在地图上方选择楼层，也可用右侧上下箭头或 Alt+↑、Alt+↓。同一平面格有多个匹配项时可打开同格清单，楼层以每条记录的 Z 值为准。|
| 刷新 | 按 F5 重新读取当前来源，保留搜索、筛选、视野和参照点。选中项仍匹配时尽量恢复详情。结束旧档对比。|

### 首次使用

1. 双击 `SuQingLootRadar-v0.5.2.exe`。也可以把一份存档直接拖到 EXE 图标上。主页列出最近打开、本机可发现的存档和桌面上的服务器面板备份。
2. 将世界文件夹、`map` 目录、`.tar.gz`、`.tgz`、`.tar` 或 `.zip` 拖到窗口。多世界包会让你选择一个世界。优先使用停服或退出游戏后保存的快照。
3. 单独导入地图时，可将 `map` 和同一世界的 `WorldDictionary.bin` 或 `WorldDictionaryReadable.lua` 一起拖入。目录旁存在字典会自动读取。跨世界借用字典可能把物品全部识别错。
4. 初始显示 S、SS、SSS。搜索、清空搜索框和切换关注都会保留评级。普通物品可先选“全部评级”。没有结果时可点“放宽筛选，保留搜索词”，这会同时显示已标记容器。点“重置”恢复默认筛选。
5. 单击列表定位，双击放大。拖动平移，滚轮缩放。点地图上的名称或圆点查看详情。数字标记表示聚合的物资点数，名称后面的加号表示其他匹配记录数。点击多处聚合点会放大。
6. 点“参照”切换存活角色。蓝色箭头代表参照角色，距离按水平直线计算。选择“定位结果”可同时看到筛选结果与参照角色。右侧十字回到角色，四角按钮适应全部已保存区块。
7. “图层”可显示车辆、地下室入口、封板线索和热力图。热力图按当前匹配物资的评级与记录密度计算。开启覆盖图层后，深色区域没有可用的区块数据。

### 关注、评级与导出

- 在详情里关注某个物品 ID，或为它指定单独评级。右上角设置支持关键词规则，例如 `传奇 = SS`。规则从上到下取第一条命中，单品手动评级优先。评级是一套可调整的搜刮偏好。
- “标已搜刮”只记录到本机。点底栏“撤销”或按 Ctrl+Z 可撤销最近一次标记变化。取消“隐藏已搜刮”后可在详情中撤销。标记按世界及容器或散落物保存。容器被搬动、同格容器顺序发生改变、字典变化或缺失世界标识时，旧标记可能需要重设。
- “导出”保存当前结果 CSV 或当前视野 PNG。即使合并结果或展开某一组，CSV 仍导出全部符合当前筛选的记录。CSV 包含角色名、物品 ID、坐标、来源和字节偏移，请按需要决定分享范围。
- “复制坐标”与“复制指令”只写入剪贴板。Z=0 是一楼，Z=1 是二楼，负数是地下。楼层不明时禁用传送指令。推算坐标可能是不可站立的家具或车辆所在格，传送前请先判断周边环境。

### 比较两个时刻

先打开新档，在顶栏“对比”菜单选择“对比旧存档压缩包”或“对比旧存档文件夹”。两份世界标识须一致。优先以存档世界生成数据识别，缺少时采用世界名与字典的组合。请自行确认是同一次开档的不同快照。

- 窗口分别报告同范围物品增减、新覆盖区块和这次没有数据的区块。可导出差额 CSV。勾选“仅看增加和新覆盖”会显示相关位置当前的匹配物资，数量是现有件数。
- 一般按物品 ID 和容器或散落物标识比较。遇到楼层不确定时，该区块的对应物品改为按区块汇总。车辆库缺失时跳过车内对比。容器移动、刷新、模组变化都可能造成差异，无法由此推断谁拿走了某件物品。
- 刷新或打开别的存档后结束当次对比。对比旧档时会在内存中同时保留两份数据，大型世界请预留内存。

### 范围和兼容性

- 支持 B42 常规区块格式 249、250、251 和 253。实际大档验证覆盖 249、251 和 253。格式 252 尚未验证，暂不读取。区块完整性按文件长度和 CRC 检查。其余版本、调试格式或损坏区块会提示。仅有客户端空缓存、地图素材或缩略图时无法得出物品清单。
- 从世界字典、具名容器和独立摆放物结构识别物品。从区块内的高度位掩码、格子顺序及楼层边界推算位置。它并未完整反序列化游戏的每一种对象，可能漏检或误判。问号表示位置存在歧义，只有区块信息时标在 8×8 范围中点。
- 车辆使用数据库里的车辆保存位置，车内物资与地图容器、散落物分别统计。未覆盖尸体、角色背包及包内的嵌套物资。存档里没有生成的物品无法预测。封板仅是线索，无法证明属于幸存者屋。
- 优先读取存档地图顺序，缺失时参考已核对的服务器配置。底图用本机游戏和工坊的 worldmap XML、lotheader 与存档地下室数据绘制，仅加载已保存区块周边。模组地图重叠、用户建造及资源版本差异可能造成偏差。缺少资源时可在设置中指定含 media 的游戏目录，刷新后生效。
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

离线校验命令为 `SuQingLootRadar-v0.5.2.exe --check "存档路径" "尚不存在的输出目录"`。成功时输出 summary.txt、ok.json、map.png、loot.csv、mods.csv、machines.csv、buildings.csv、survivors.csv 和私有校验缓存。有设备时还会输出 machines.png。此入口运行离线数据与组件测试。实际窗口交互和游戏内位置由使用者验收。

## English

**SuQing PZ Loot Radar v0.5.2** is a local Windows x64 reader for Project Zomboid B42.23.0 and B42.22.2. Run `SuQingLootRadar-v0.5.2.exe` directly. Python and the GUI runtime are bundled. Drop a world directory, a map directory, ZIP, TAR, TGZ or TAR.GZ archive. Standalone maps require the matching world dictionary. No game process, server mod or online service is required. [Release history](https://github.com/suching8848/suqing-pz-loot-radar/releases)

### New in v0.5.2

- Open upgraded worlds directly. The reader now handles format 253 alongside older map chunks and reads saved vehicles, building exploration flags and basement entrances. The first scan creates a separate cache and keeps existing favorites, marks, plans and preferences.
- Each snapshot gets its own mod resource branch. Format 253 in decoded chunks or the headers for map order, building metadata, world generation or basements selects B42.23.0. Older worlds retain the B42.22.2 matching rules. Check 扫描详情 for the branch and chunk counts. This estimate cannot identify the exact game patch.
- An unsupported format requires a compatible reader. Reopening the same directory will not fix it. Warnings for missing files, damage and pending database writes remain active.

### Survivor houses in v0.5.1

- Eligible homes with wooden barricades at two or more distinct ground-floor exterior positions now qualify as possible survivor houses, even if the visit or exploration flags are false or missing. Server metadata can lag behind saved chunks. A high-confidence result still requires at least three wooden positions, no metal barricades and positive visit and exploration flags for the building and all rooms.
- Open 建筑 → 幸存者屋 to see the number of boarded positions. Reopening a save reuses the existing chunk cache. Manual confirmations and dismissals retain priority.

### Mod support introduced in v0.5.0

- Open 模组兼容 in the footer to check the current world's sources, search by Mod ID or Workshop ID and export the filtered rows. Click a row for the selected path and alternatives. The panel distinguishes missing files, incompatible game branches, duplicate providers and an unexpected Workshop source.
- The reader prefers the save's `mods.txt`. A server INI can be linked per world using 关联服务器 INI. Automatic discovery checks a matching `Server/<world>.ini` inside the archive or a local preset. Only `Mods`, `Map` and `WorkshopItems` are used. Keep the INI private. With no usable list, 世界字典推断 indicates a partial inference from item owners. Maps, utilities and load order can be missing. The reader never installs mods or runs their scripts.
- Settings support multiple Steam libraries, a manual game location, an additional Workshop folder and a data-only JSON file. Server Workshop lists restrict eligible providers. Local branch matching follows the selected snapshot and cannot verify the exact files on the live server. Press F5 after editing external files.
- Item IDs drive default grades and categories. Missing local resources can change labels, icons and building matches. Search by full ID with all grades selected. Personal rating overrides still apply. Items explicitly marked removed in the world dictionary appear under 历史残留 and are excluded from loot and comparison totals.
- 设备 → 模组设备 covers selected devices from five mods with 21 built-in rules. The JSON example above defines two orientations of a fictional two-tile press. Use the mod ID, full entity ID, display name, tile definition number, one-based sheet and row-major tile indices by orientation. Detection requires a matching mod, sprite and saved entity marker. Rules are limited to 128 entries and 1 MiB. A rule change can trigger a full rescan.

### Map order and reminders

- A server snapshot without `map_ver.bin` can use the map order in the local preset with the same name. Once all listed maps load, review the order with 查看详情. Press 忽略 to hide this notice for the same world and map order on this computer. Restore it from 扫描详情 → 恢复地图顺序提醒. Missing data, damaged files and failed refreshes still trigger warnings.

### Equipment and data coverage

- Open 设备 to locate placed vanilla generators, furnaces and looms. Filter by family, name, entity ID, room or coordinates. Press Enter for the first result. The list supports copy, pins and filtered CSV export. The map uses 电, 炉 and 织. Partially identified footprints carry a warning. Missing floors stay unknown. For portable generators in containers, use 物资 and select all grades. Equipment is excluded from loot totals. Unseen territory, unsupported machines and device condition remain outside this feature.
- Prefer a complete world snapshot. Selecting the original `map` directory also checks its parent. A detached `map` requires a dictionary from the same world. A 数据不全 banner explains missing vehicle inventories, player positions, basement entrances, exploration records, map order or world identity. Open 查看缺项与补齐方法 for details and recovery. A missing database cannot establish zero results. Restore matching files from the same snapshot and press F5. Automatic refresh keeps the previous result when new gaps appear.

### Other features

- In the loot tab choose 筛选 → 地面散落 to see loose and placed items, including objects on tables. Choose 全部评级 for all grades. Each saved world object counts once. Room totals, trips, comparison and exports include these items.
- The reader now handles more roof sprites, erosion data, skipped floors and basement boundaries. Select 仅地下室 or an individual floor. A uniquely matched surface entrance is shown separately from the item's coordinates. Confirm access in the game. Unknown floors remain marked with a question mark. Improved coordinates may change the identity of older location marks.
- Enable 自动刷新 in the footer to watch the current location. This preference is off by default. The background check uses file names, sizes and modification times about every 15 seconds. A change triggers a second check after 3 seconds and another check after scanning. Backups must be replaced at the same path. Pending writes, database journals or bad chunks keep the last result visible. A different world identity or snapshot comparison pauses automatic refresh. Press F5 to reload manually. Use 强制重扫 for changes with identical timestamps and sizes. An automatic refresh preserves filters and viewport and recalculates planned trips.

The Chinese interface provides an offline vector map, Chinese/English/ID search, graded filters, player-relative distances, vehicle contents, saved basement and barricade clues, a heat map, local favorites and loot marks. Use the Compare button to compare an older snapshot of the same world. Search by pinyin initials, combine words with spaces, or separate alternatives with commas. Filters remain active while searching. Toggle grouping for individual records, or click a group for its nearest locations. Ctrl+B toggles the sidebar. F5 restores the map and selection where possible. Ctrl+Z undoes the latest loot mark. The app uses local game art when available, with generic symbols as a fallback. CSV and PNG exports reflect the active filters and map view. Local preferences and caches are in `%LOCALAPPDATA%\SuQingLootRadar`.

**Building and trip planning.** Select a room or the Buildings tab to browse all assigned containers, rank a building by its best grade and weighted quantities, or mark the building searched. Orange and brown badges flag possible survivor houses using residential room layout, distinct ground-floor barricades and saved exploration flags. Green indicates manual confirmation. Other events and player-built bases can look similar. Missing evidence can hide actual sites. Confirm or dismiss a candidate from its details. Separate CSV exports cover all buildings and the candidate list.

Add item quantities to the shopping list and choose any personal waypoints. The planner combines pickups in one building, skips marked locations and reports unmet quantities. It uses estimated straight-line distances from the selected reference or map center, with up to 60 stops per trip. It does not check roads, obstacles or access. Review pickup details for each pickup and export the itinerary as text. Pins, reviews and lists are saved locally per world.

The parser supports ordinary chunk formats 249, 250, 251 and 253. Real saves covered 249, 251 and 253. Format 252 remains unverified and is skipped. Identifiable containers and world items are counted. The reader estimates tile and floor boundaries and may miss or misplace records. Question marks indicate uncertain positions. Vehicle coordinates refer to the vehicle. Contents of nested bags, player inventories and corpse inventories are outside this release. Missing coverage is reported separately from quantity decreases. The map uses local game and Workshop resources, which may differ from the server.

All 79 automated tests passed and the packaged reader completed an offline scan of a real save. Desktop interactions and survivor house predictions still need in-game or hands-on confirmation. Only open backups you have permission to read. Remove names, coordinates and local paths from issue reports. Keep raw saves, databases, caches and full exports private.

Build with Python 3.13 and the commands above. `--check INPUT NEW_DIRECTORY` runs a headless scan, exports a map and report, and creates a private test cache. The package does not include game assets or saves. See [third-party components and source links](THIRD_PARTY_NOTICES.md).
