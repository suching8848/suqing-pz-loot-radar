"""Display labels and user-overridable, heuristic value rules."""

from dataclasses import dataclass
import re

GRADES = ("普通", "B", "A", "S", "SS", "SSS")
PALETTE = ("#768389", "#28885e", "#3575b6", "#8854c8", "#b16a07", "#cf4947")
PINS = ("#78868b", "#159269", "#257ed1", "#9050d7", "#eea123", "#e54549")
KINDS = ("传奇系列", "书籍配方", "工具设备", "背包装备", "医疗用品", "维修材料", "收藏品", "其他")
GUIDES = {
    "LB.LBMagLegendary": "传奇背包制作指南",
    "LC.LCMagLegendary": "传奇棒球帽制作指南",
    "LS.LSMagLegendary": "传奇挎包制作指南",
    "LF.LFMagLegendary": "传奇腰包制作指南",
    "LD.LDMagLegendary": "传奇行李袋制作指南",
    "LUL.LegendaryUtilityToolsMag": "传奇实用工具制作指南",
    "Base.ElectronicsMag4": "发电机使用指南",
    "LC.LC_HeadLight": "传奇棒球帽头灯",
}
ROOMS = dict(
    livingroom="客厅",
    bedroom="卧室",
    storage="储藏室",
    garage="车库",
    garagestorage="独立车库",
    bathroom="卫生间",
    closet="衣帽间",
    shed="工具棚",
    hall="走廊",
    generalstore="杂货店",
    storageunit="仓储间",
    electronicsstore="电子商店",
    gym="健身房",
    kidsbedroom="儿童卧室",
    tailorworkshop="裁缝工坊",
    kitchen="厨房",
    leatherclothesstore="皮衣店",
    changeroom="更衣室",
    brewery="酿酒厂",
    laundry="洗衣间",
    office="办公室",
    diningroom="餐厅",
    library="图书馆",
    bookstore="书店",
    classroom="教室",
    bathroomlarge="公共卫生间",
    factory="工厂",
    warehouse="仓库",
    medical="医疗室",
    pharmacy="药房",
    hospitalroom="病房",
    mechanic="汽修厂",
    mechanicgarage="修理车间",
    grocerystore="食品店",
    motelroom="旅馆客房",
    gasstore="加油站商店",
    conveniencestore="便利店",
    basement="地下室",
    hallway="过道",
    lobby="大厅",
    livingroom2="客厅",
    toolstore="五金店",
    restaurantkitchen="餐厅后厨",
    firestorage="消防储藏室",
    armystorage="军用仓库",
    laundrystore="洗衣店",
    armysurplus="军品店",
    armory="军械库",
    policestorage="警局库房",
    janitor="清洁间",
    schoolstorage="学校储藏室",
    daycare="托儿所",
    bank="银行",
    giftstore="礼品店",
    clothingstore="服装店",
)
CONTAINERS = dict(
    cardboardbox="纸箱",
    counter="橱柜",
    crate="木箱",
    dishescabinet="餐具柜",
    dresser="抽屉柜",
    metal_shelves="金属货架",
    postbox="邮箱",
    shelves="置物架",
    sidetable="边桌",
    toolcabinet="工具柜",
    wardrobe="衣柜",
    freezer="冷冻室",
    fridge="冰箱",
    stove="炉灶",
    clothingrack="衣架",
    bin="垃圾桶",
    locker="储物柜",
    medicine="药柜",
    smallbox="小盒子",
    doghouse="狗屋",
    logs="木料堆",
    microwave="微波炉",
    clothingwasher="洗衣机",
    barbecue="烧烤架",
    barbecuepropane="燃气烧烤架",
    clothingdryer="烘干机",
    woodstove="柴炉",
    desk="书桌",
    dmsfootlocker="储物箱",
    filingcabinet="文件柜",
    dumpster="大垃圾箱",
    militarycrate="军用箱",
    overhead="吊柜",
    shelvesmag="杂志架",
    cashregister="收银机",
    militarylocker="军用柜",
    grocerstand="果蔬摊",
    displaycase="展示柜",
    displaycasebakery="面包展示柜",
    restaurantdisplay="餐厅展示柜",
    smallcrate="小木箱",
    composter="堆肥箱",
    vendingpop="饮料机",
    vendingsnack="零食机",
    dishwasher="洗碗机",
    glovebox="手套箱",
    truckbed="后备箱",
    seatfrontleft="左前座",
    seatfrontright="右前座",
    seatrearleft="左后座",
    seatrearright="右后座",
    trunk="后备箱",
    truckbedopen="货斗",
    trailertrunk="拖车储物箱",
)


def room_name(s):
    return ROOMS.get(s.lower(), s) if s else "未匹配房间"


def box_name(s):
    return CONTAINERS.get(s.lower(), s)


def level_name(z):
    if z is None:
        return "楼层待定"
    return ("地下 " + str(-z) if z < 0 else str(z + 1)) + " 层"


def grade_of(code, name=""):
    # A display name can vary by installation. Only canonical identifiers and built-in aliases set the default.
    name = GUIDES.get(code, "")
    key = code.split(".", 1)[-1].lower()
    text = key + " " + name.lower()
    book = bool(
        re.search(
            r"(^book|mag\d|magazine|manual|schematic|recipe|读本|指南|配方|杂志|教程|教科书|如何|技能书)",
            text,
        )
    )
    legend = (
        "legendary" in key
        or "传奇" in name
        or code.startswith(("LB.LBMag", "LC.LCMag", "LD.LDMag", "LF.LFMag", "LS.LSMag", "LTW.LTWMag"))
    )
    if legend:
        return (4 if book or "mag" in key else 5), 0, book or "mag" in key
    if key == "electronicsmag4":
        return 3, 1, True
    if book:
        rank = (
            2
            if re.match(r"book.+[45]$", key) or "mag" in key and re.search(r"\d$", key)
            else 1
            if key.startswith("book")
            else 0
        )
        return rank, 1, True
    if key in {
        "crowbar",
        "sledgehammer",
        "sledgehammer2",
        "generator",
        "generator_yellow",
        "generator_blue",
        "carbatterycharger",
        "boltcutters",
        "weldingmask",
        "blowtorch",
        "barbell",
        "prybar",
    }:
        return 3, 2, False
    if re.search(
        "toolbox|jack$|tirepump|pipewrench|lugwrench|petrolcan|sewingkit|gardensaw|smallsaw|^saw$|weldingkit|tarp$|handtorch|锯子|扳手|千斤顶|工具箱|喷灯|发电机",
        text,
    ):
        return 2, 2, False
    if "vaccine" in key or "疫苗" in name:
        return 3, 4, False
    if re.search(
        "firstaidkit|pills|antibiotics|suture|bandage|disinfectant|tweezers|alcoholwipes|药片|医用|绷带|急救包|抗生素",
        text,
    ):
        return 1, 4, False
    if re.search(
        "screwsbox|nailsbox|weldingrods|wire$|ducttape|electronicsscrap|woodglue|glue$|metalpipe|钉盒|胶带|电子元件",
        text,
    ):
        return 1, 5, False
    if re.search("bag_|backpack|fannypack|背包|腰包|挎包|行李袋", text) or code.startswith("SHD."):
        return (
            (3 if re.search("big|alice|military|large|hiking", key) or code.startswith("SHD.") else 1),
            3,
            False,
        )
    if re.search("figure|figurine|^collectible|手办|收藏卡", text):
        return 2, 6, False
    return 0, 7, False


@dataclass(slots=True)
class Item:
    code: str
    mod: str
    name: str
    en: str
    text: str
    base: int
    kind: int
    book: bool
    rank: int

    def apply(self, prefs):
        self.rank = self.base
        for pattern, grade in prefs.get("keywords", []):
            if pattern.casefold() in self.text:
                self.rank = grade
                break
        self.rank = prefs.get("ratings", {}).get(self.code, self.rank)


def catalog(ids, tr, prefs):
    result = {}
    for rid, (code, mod) in ids.items():
        cn = tr["CN"].get(code, "")
        en = tr["EN"].get(code, "")
        if not en:
            en = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", code.partition(".")[2].replace("_", " "))
        name = GUIDES.get(code) or cn or en or code
        base, kind, book = grade_of(code, name)
        txt = " ".join((code, mod, name, cn, en)).casefold()
        item = Item(code, mod, name, en, txt, base, kind, book, base)
        item.apply(prefs)
        result[rid] = item
    return result
