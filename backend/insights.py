"""Chinese securities terminology, local retrieval and utterance-backed call profiles."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TERMS = {
    "科创板": ["科创", "科创版"], "创业板": ["创业版"], "主板": ["主板股票"],
    "权限开通": ["开通", "开权限", "交易权限", "准入", "开户条件", "门槛要求"],
    "资产门槛": ["资金门槛", "资产要求", "账户资产", "日均资产", "要多少钱", "多少资金", "五十万", "十万元"],
    "交易经验": ["交易年限", "炒股", "证券交易经验", "交易经历", "两年经验"],
    "涨跌幅": ["涨停", "跌停", "涨幅", "跌幅", "涨跌限制"],
    "新股上市": ["刚上市", "上市首日", "上市初期", "前五个交易日"],
    "投资者适当性": ["适当性", "适当性管理"], "风险揭示": ["风险揭示书", "风险提示书", "签署"],
    "风险评估": ["风险测评", "风险承受能力"], "申报数量": ["多少股", "最少买", "一手", "买几股"],
    "市价委托": ["市价申报", "市价单"], "限价委托": ["限价申报", "限价单"],
    "交易时间": ["几点", "何时开盘", "开盘时间", "收盘时间", "什么时候交易", "开市时间"],
    "集合竞价": ["集合竟价"], "连续竞价": [], "撤单": ["撤销委托", "撤销申报", "撤掉委托"],
    "盘后交易": ["盘后固定价格", "收盘定价", "盘后定价", "盘后"], "收盘价": [],
    "ETF": ["交易型开放式基金", "交易型基金"], "当日回转": ["回转交易", "当天卖", "当天买卖", "日内回转", "t+0", "t+1"],
    "成交顺序": ["时间优先", "价格优先", "撮合顺序"], "新股申购": ["申购新股", "打新", "网上申购"],
    "申购市值": ["持有市值", "市值要求"], "申购额度": ["能申购多少", "申购单位"],
    "重复申购": ["多次申购", "多个账户", "重复打新"], "融资融券": ["两融", "融资买入", "融资交易"],
    "融资保证金": ["保证金", "融资比例"],
    "港股通": ["沪港通", "深港通", "港股交易"],
    "股票期权": ["期权", "衍生品合约账户", "期权限购"],
    "逆回购": ["国债逆回购", "通用回购逆回购", "债券通用质押式回购逆回购"],
    "北交所": ["北证", "北京证券交易所"],
    "退市整理": ["退市整理期", "最后交易日", "摘牌"],
    "风险警示": ["风险警示股票"],
    "账户查询": ["客户号", "账户信息", "对账单", "电子协议", "股东账户"],
    "资料更新": ["身份证", "证件更新", "个人信息", "修改资料"],
    "软件下载": ["下载", "安装", "客户端", "同花顺", "交易终端"],
    "替代交易": ["登录不了", "无法登录", "登录失败", "打不开", "系统故障", "电话委托", "95330", "客服热线"],
    "账户安全": ["代客理财", "账户外借", "账号外借", "保本高收益", "账户密码"],
}


def compact(text):
    return re.sub(r"\s+", "", text).lower()


def keywords(text):
    value = compact(text)
    return [term for term, aliases in TERMS.items()
            if any(compact(word) in value for word in [term, *aliases])]


def read_index():
    data = json.loads((ROOT / "knowledge/index.json").read_text("utf-8"))
    sources = {s["id"]: s for s in data["sources"]}
    entries = {}
    for item in data["entries"]:
        source = sources[item["source"]]
        entries[item["id"]] = {**item, "doc": source, "exchange": source["exchange"],
                               "fetched_at": source.get("fetched_at", data["fetched_at"])}
    return data, entries


def rank(entries, query, exchange=None):
    simple = compact(query)
    matched = set(keywords(query))
    market_words = {"上交所": ("上交所", "沪市", "上海证券交易所"), "深交所": ("深交所", "深市", "深圳证券交易所")}
    markets = {market for market, variants in market_words.items() if any(t in query for t in variants)}
    only_market = bool(markets) and any(simple == word for variants in market_words.values() for word in variants)
    boards = matched & {"科创板", "创业板", "主板"}
    board_exchanges = set()
    if boards & {"科创板", "主板"}:
        board_exchanges.add("上交所")
    if boards & {"创业板", "主板"}:
        board_exchanges.add("深交所")
    other_terms = matched - boards
    # Chinese bigrams also find out-of-dictionary phrases in the original clauses.
    pairs = {word[i:i+2] for word in re.findall(r"[\u3400-\u9fff]+", simple)
             for i in range(len(word) - 1)} - {"可以", "什么", "怎么", "是否", "如何", "请问", "一下", "我想", "了解"}
    scored = []
    for entry in entries.values():
        if exchange and entry["exchange"] != exchange:
            continue
        if markets and entry["exchange"] not in markets and (entry["exchange"] not in {"东吴证券", "其他"} or only_market):
            continue
        tags = set(entry["tags"])
        overlap = matched & tags
        if boards and not boards.intersection(tags) and (
            entry["exchange"] not in board_exchanges or tags & {"创业板", "科创板", "主板"}
            or not other_terms.intersection(tags)
        ):
            continue
        if boards and other_terms and not other_terms.intersection(tags):
            continue
        title = compact(entry["title"])
        body = compact(" ".join(p["text"] for p in entry["clauses"]))
        score = sum(8 + (3 if compact(t) in title else 0) for t in overlap)
        exact = bool(simple and (simple in title or simple in body or simple in compact(entry["doc"]["title"])))
        pair_hits = sum(p in title or p in body for p in pairs)
        if simple and not (overlap or exact or only_market or (pair_hits >= max(2, len(pairs) * .55))):
            continue
        score += 18 * exact + 1.5 * sum(p in title for p in pairs) + min(6, pair_hits * .45)
        scored.append((score, entry))
    return [entry for _, entry in sorted(scored, key=lambda v: -v[0])]


def evidence(segment):
    return {key: segment[key] for key in ("id", "offset_ms", "text")}


YEARS = r"([两一二三四五六七八九十百零\d]+(?:个半|半|多)?(?:个?月|年)(?:半|多)?)"
EXPERIENCE = [
    re.compile(r"(?:我(?:自己)?(?:已经|大概|有|做过|从事)?|本人)?(?:炒股|参与证券交易|做股票交易|做股票|投资股票|做交易|股票交易|证券交易|交易)(?:已经|有|了|大概|近|满|差不多|将近|大约)*" + YEARS),
    re.compile(r"(?:我|本人)(?:已经|大概|有|做了|有了|已有)*" + YEARS + r"(?:的)?(?:炒股|交易|股票投资|投资)(?:经历|经验)"),
]
ASSETS = re.compile(r"(?:我(?:的)?(?:证券|股票|资金)?(?:账户|帐户)(?:里|中)?|我(?:的)?(?:账户)?日均资产|我(?:的)?资产)"
                    r"(?:目前|现在|大约|大概|大致|一共|合计|有|是|约|为|还有|余额)*"
                    r"([零一二两三四五六七八九十百千万亿\d.,点]+(?:万|亿)?(?:多|左右)?(?:块钱|元|块)?)")


def profile(segments):
    customer = [s for s in segments if s["role"] == "customer"]
    interests, purposes, proofs = [], [], []
    experience = assets = None
    for s in customer:
        text = compact(s["text"])
        for sentence in re.split(r"[。！？!?；;，,]", text):
            if not sentence or re.search(r"不(?:想|考虑|关心|关注|开通)|没(?:有)?兴趣|替.{0,6}(?:问|咨询)", sentence):
                continue
            terms = keywords(sentence)
            for term in terms:
                if term in ("科创板", "创业板", "主板", "ETF", "融资融券", "新股申购", "港股通", "股票期权", "逆回购", "北交所") and term not in interests:
                    interests.append(term)
                    proofs.append({"field": "关注业务", **evidence(s)})
            for term in ("权限开通", "资产门槛", "涨跌幅", "盘后交易", "撤单", "交易时间", "新股申购", "融资保证金", "风险揭示", "申报数量", "当日回转"):
                if term in terms and term not in purposes:
                    purposes.append(term)
                    proofs.append({"field": term, **evidence(s)})
            if re.search(r"如果|假如|需要|要求|是不是|必须|至少|别人|朋友|家人|还没|不到|不满|没有|假设", sentence):
                continue
            if re.search(r"(吗|么|是否|是不是|够不够|能不能)", sentence):
                continue
            stated = ASSETS.search(sentence)
            if stated and re.search(r"[万亿元块]", stated[1]):
                assets = stated[1]
                proofs = [p for p in proofs if p["field"] != "资产自述"]
                proofs.append({"field": "资产自述", **evidence(s)})
            for pattern in EXPERIENCE:
                match = pattern.search(sentence)
                if match:
                    experience = match[1]
                    proofs = [p for p in proofs if p["field"] != "投资经验"]
                    proofs.append({"field": "投资经验", **evidence(s)})
                    break
    return dict(markets=interests, intents=purposes, experience=experience, assets=assets, evidence=proofs,
                customer_segments=len(customer))
