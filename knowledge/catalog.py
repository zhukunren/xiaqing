"""Exchange document titles and search terms; DWZQ pages are in dwzq_catalog.py."""

SOURCES = {
    "sse-trading": {
        "exchange": "上交所", "title": "上海证券交易所交易规则（2026年修订）",
        "url": "https://www.sse.com.cn/lawandrules/sselawsrules2025/stocks/exchange/c/c_20260424_10816482.shtml",
        "attachment": "上海证券交易所交易规则（2026年修订）", "format": "docx",
        "published": "2026-04-24", "effective": "2026-07-06",
    },
    "szse-trading": {
        "exchange": "深交所", "title": "深圳证券交易所交易规则（2026年修订）",
        "url": "https://www.szse.cn/lawrules/rule/trade/current/t20260424_620190.html",
        "attachment": "深圳证券交易所交易规则（2026年修订）", "format": "pdf",
        "published": "2026-04-24", "effective": "2026-07-06",
    },
    "szse-access": {
        "exchange": "深交所", "title": "深圳证券交易所创业板投资者适当性管理实施办法（2020年修订）",
        "url": "https://www.szse.cn/lawrules/rule/allrules/bussiness/t20200427_576495.html",
        "attachment": "深圳证券交易所创业板投资者适当性管理实施办法（2020年修订）", "format": "docx",
        "published": "2020-04-27", "effective": "2020-04-28",
    },
    "sse-ipo": {
        "exchange": "上交所", "title": "上海市场首次公开发行股票网上发行实施细则（2025年3月修订）",
        "url": "https://www.sse.com.cn/lawandrules/sselawsrules2025/stocks/issue/c/c_20250515_10778982.shtml",
        "attachment": "上海市场首次公开发行股票网上发行实施细则", "format": "docx",
        "published": "2025-03-28", "effective": "2025-03-28",
    },
    "sse-margin": {
        "exchange": "上交所", "title": "关于调整融资保证金比例等相关安排的通知",
        "url": "https://www.sse.com.cn/lawandrules/sselawsrules2025/trade/specific/margin/c/c_20261122_10838633.shtml",
        "format": "html", "published": "2026-11-22", "effective": "2026-11-30",
    },
    "szse-margin": {
        "exchange": "深交所", "title": "关于调整融资保证金比例等相关安排的通知",
        "url": "https://www.szse.cn/disclosure/notice/t20261122_623985.html",
        "format": "html", "published": "2026-11-22", "effective": "2026-11-30",
    },
}

# Stable id, source id, exact clause identifiers, display title, searchable tags.
TOPICS = [
    ("star-access", "sse-trading", "6.2", "科创板交易权限开通条件", "科创板 权限开通 资产门槛 交易经验 投资者适当性"),
    ("star-risk", "sse-trading", "6.3", "首次买入科创板股票的风险揭示要求", "科创板 风险揭示 权限开通"),
    ("star-limit", "sse-trading", "6.6", "科创板股票涨跌幅与上市初期例外", "科创板 涨跌幅 新股上市"),
    ("gem-access", "szse-access", "第五条", "创业板新申请个人投资者的开通条件", "创业板 权限开通 资产门槛 交易经验 投资者适当性"),
    ("gem-risk", "szse-access", "第七条", "首次参与创业板交易的风险揭示书", "创业板 风险揭示 权限开通"),
    ("gem-review", "szse-access", "第六条 第十条", "创业板投资者的适当性核查与后续评估", "创业板 交易经验 风险评估 投资者适当性"),
    ("sz-limit", "szse-trading", "3.3.13 3.3.15", "深市主板、创业板涨跌幅及例外", "主板 创业板 涨跌幅 新股上市 ETF"),
    ("star-size", "sse-trading", "6.7", "科创板限价与市价申报数量", "科创板 申报数量 市价委托 限价委托"),
    ("sh-time", "sse-trading", "2.4.1 2.4.2", "沪市交易日与竞价交易时间", "交易时间 集合竞价 连续竞价"),
    ("sz-time", "szse-trading", "2.3.1 2.3.2", "深市交易日与竞价交易时间", "交易时间 集合竞价 连续竞价"),
    ("sh-cancel", "sse-trading", "3.3.1", "沪市竞价申报与撤单时间", "撤单 交易时间 集合竞价"),
    ("sz-cancel", "szse-trading", "3.3.1", "深市竞价申报与撤单时间", "撤单 交易时间 集合竞价"),
    ("sh-after", "sse-trading", "3.7.1 3.7.2 3.7.3", "沪市盘后固定价格交易与申报时间", "盘后交易 交易时间 ETF 收盘价"),
    ("sz-after", "szse-trading", "3.6.1 3.6.2 3.6.3", "深市盘后固定价格交易与申报时间", "盘后交易 交易时间 ETF 收盘价"),
    ("sz-after-size", "szse-trading", "3.6.6 3.6.7", "深市盘后交易的限价与申报数量", "盘后交易 申报数量 限价委托"),
    ("sh-turn", "sse-trading", "3.1.4 3.1.5", "沪市当日回转交易适用品种", "当日回转 ETF T+0 T+1"),
    ("sh-match", "sse-trading", "3.5.1", "沪市竞价交易的成交优先顺序", "集合竞价 连续竞价 成交顺序"),
    ("ipo-access", "sse-ipo", "第三条 第四条", "沪市新股申购的持有市值要求", "新股申购 申购市值 资产门槛"),
    ("ipo-size", "sse-ipo", "第十条 第十一条", "沪市新股网上申购额度与时间", "新股申购 申购额度 交易时间"),
    ("ipo-repeat", "sse-ipo", "第十三条", "同一新股多账户或多次申购的处理", "新股申购 重复申购"),
    ("sh-margin", "sse-margin", "一、 四、", "沪市融资买入的最低保证金比例", "融资融券 融资保证金"),
    ("sz-margin", "szse-margin", "一、 四、", "深市融资买入的最低保证金比例", "融资融券 融资保证金"),
]
