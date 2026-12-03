"""Reviewed official pages and exact section locators; bodies are fetched from the site."""

SOURCES = {
    "dw-brokerage": {
        "title": "东吴证券官网 · 证券经纪线上业务办理",
        "url": "https://www.dwzq.com.cn/main/services/wealth/securitiesEconom/index.html",
        "selector": "div.section", "expected": "东吴秀财为您提供便捷、高效的业务办理体验",
        "kind": "官网业务指南",
    },
    "dw-margin": {
        "title": "东吴证券官网 · 融资融券开户流程",
        "url": "https://www.dwzq.com.cn/main/services/wealth/securitiesFinan/margin/index.html",
        "selector": "div.section", "expected": "检测开通条件", "kind": "官网业务指南",
    },
    "dw-hk-stock": {
        "title": "东吴证券官网 · 港股通开通方式与参与条件",
        "url": "https://www.dwzq.com.cn/main/services/wealth/securitiesEconom/HKStock/index.html",
        "selector": "div.section", "expected": "申请港股通交易权限需先开通", "kind": "官网业务指南",
    },
    "dw-options-access": {
        "title": "东吴证券官网 · 股票期权准入条件",
        "url": "https://www.dwzq.com.cn/main/services/wealth/securitiesEconom/shareOption/soGuide/soentry/index.html",
        "selector": "div.section", "expected": "个人投资者准入条件", "kind": "官网业务指南",
    },
    "dw-options-risk": {
        "title": "东吴证券官网 · 股票期权风险参数公示",
        "url": "https://www.dwzq.com.cn/main/services/wealth/securitiesEconom/shareOption/index.html",
        "selector": "div.section", "expected": "风险参数公示", "kind": "业务参数公示",
        "note": "本条为官网采集时点的业务参数，实际办理时请核对官网最新公示。",
    },
    "dw-alternatives": {
        "title": "东吴证券官网 · 投资者可采取的替代交易方式公示",
        "url": "https://www.dwzq.com.cn/main/online/disclosure/alternativeTradeMethods/index.html",
        "selector": "div.section", "expected": "关于投资者可采取的替代交易方式公示", "kind": "官网服务公示",
    },
    "dw-download": {
        "title": "东吴证券官网 · 下载中心",
        "url": "https://www.dwzq.com.cn/main/online/download/index.html",
        "selector": "div.section", "expected": "SM3摘要计算工具", "kind": "官网业务指南",
        "note": "软件名称和版本为采集时点快照，请通过官网原文获取最新版本。",
    },
    "dw-repo-info": {
        "title": "知识速递 | “国债逆回购”更名为“通用回购逆回购”，投资者需要知道的事（中）",
        "url": "https://edu.dwzq.com.cn/zq/article/12082",
        "selector": ".detailBox .detail", "expected": "通用回购逆回购有哪些期限品种和代码",
        "kind": "投资者教育", "published": "2026-05-27",
    },
    "dw-repo-risk": {
        "title": "知识速递 | “国债逆回购”更名为“通用回购逆回购”，投资者需要知道的事（下）",
        "url": "https://edu.dwzq.com.cn/zq/article/12083",
        "selector": ".detailBox .detail", "expected": "投资者需要注意哪些风险",
        "kind": "投资者教育", "published": "2026-05-27",
    },
    "dw-bse-risk": {
        "title": "北交所风险警示与退市整理股票交易规定解读 | 第七期：新规要点之风险揭示与适当性匹配须落实",
        "url": "https://edu.dwzq.com.cn/rdzj/article/12853",
        "selector": ".detailBox .detail", "expected": "参与北交所风险警示股票及退市整理股票交易的投资者",
        "kind": "投资者教育", "published": "2026-11-12",
    },
    "dw-bse-delisting": {
        "title": "北交所风险警示与退市整理股票交易规定解读 | 第六期：新规要点之退市整理期倒计时须紧盯",
        "url": "https://edu.dwzq.com.cn/rdzj/article/12852",
        "selector": ".detailBox .detail", "expected": "退市整理股票在摘牌前的每一个交易日",
        "kind": "投资者教育", "published": "2026-11-12",
    },
    "dw-manager-risk": {
        "title": "12386服务平台投资者保护案例 | 第七期：警惕券商客户经理代客理财违规行为",
        "url": "https://edu.dwzq.com.cn/fxjs1/article/12209",
        "selector": ".detailBox .detail", "expected": "秀财提醒",
        "kind": "投资者教育", "published": "2026-06-09",
    },
}


def topic(key, source, title, tags, ref, start, end=None, selector=None):
    return dict(id=key, source=source, title=title, tags=tags.split(), ref=ref,
                start=start, end=end, selector=selector)


# Locators are full lines (or an unambiguous line prefix) within the page body.
TOPICS = [
    topic("dw-online-permissions", "dw-brokerage", "东吴秀财可在线办理哪些交易权限", "权限开通 科创板 创业板 北交所 港股通 可转债 新三板 公募REITs",
          "线上业务／权限开通", "· 北交所权限开通", "权限开通"),
    topic("dw-account-query", "dw-brokerage", "账户信息、股东账户、对账单及电子协议查询", "账户查询 对账单 电子协议 股东账户",
          "线上业务／账户管理", "· 账户信息查询", "账户管理"),
    topic("dw-personal-data", "dw-brokerage", "找回客户号、更新身份证、风险测评及三方存管", "账户查询 资料更新 风险评估 三方存管 客户号",
          "线上业务／个人信息", "· 风险测评", "个人信息"),
    topic("dw-margin-appointment", "dw-margin", "融资融券开通条件检测与手机预约", "融资融券 权限开通 预约开户 东吴秀财",
          "开户流程／条件检测及预约", "01", "03"),
    topic("dw-margin-counter", "dw-margin", "融资融券营业部临柜办理时间和材料", "融资融券 开户 临柜 办理时间 身份证",
          "开户流程／营业部临柜办理", "营业部临柜办理", "信息公示"),
    topic("dw-hk-opening", "dw-hk-stock", "沪港通、深港通开通渠道与需临柜办理的人群", "港股通 权限开通 营业部 老年客户 机构客户",
          "开通方式", "开通方式", "参与条件"),
    topic("dw-hk-personal", "dw-hk-stock", "港股通个人投资者资产、测评及知识测试要求", "港股通 权限开通 资产门槛 风险评估 投资者适当性 知识测试",
          "参与条件／个人投资者", "个人投资者", "机构投资者"),
    topic("dw-hk-institution", "dw-hk-stock", "港股通机构投资者申请材料与适当性要求", "港股通 权限开通 机构客户 投资者适当性 开户材料",
          "参与条件／机构投资者", "机构投资者", "交易所专栏"),
    topic("dw-options-personal", "dw-options-access", "股票期权个人投资者准入条件", "股票期权 权限开通 资产门槛 交易经验 风险评估 投资者适当性",
          "个人投资者准入条件", "个人投资者准入条件", "普通机构投资者准入条件"),
    topic("dw-options-institution", "dw-options-access", "股票期权普通机构及专业机构准入标准", "股票期权 机构客户 资产门槛 投资者适当性",
          "普通机构与专业机构准入条件", "普通机构投资者准入条件"),
    topic("dw-options-margin", "dw-options-risk", "股票期权保证金、追保及强平预警参数", "股票期权 保证金 追保 强制平仓 风险参数",
          "风险参数公示／保证金及风险值", "保证金收取标准", "违约金利率"),
    topic("dw-options-withdrawal", "dw-options-risk", "股票期权违约金及大额出金预约公示", "股票期权 出金 资金转出 违约金 预约",
          "风险参数公示／违约金及出金", "违约金利率", "交易所专栏"),
    topic("dw-backup-trading", "dw-alternatives", "交易系统异常时可使用的替代交易及电话委托", "替代交易 电话委托 系统故障 无法登录 95330",
          "一、信息技术突发事件；二、支持的交易方式", "一、可能出现的信息技术突发事件", "三、安全提示"),
    topic("dw-service-contact", "dw-alternatives", "交易故障应对、账户安全与东吴证券客服联系方式", "替代交易 账户安全 客服热线 联系方式 系统故障",
          "三、安全提示及公司联系方式", "三、安全提示"),
    topic("dw-trading-download", "dw-download", "东吴秀财、同花顺及PC交易终端官网下载", "软件下载 东吴秀财 同花顺 交易终端 安装",
          "下载中心／证券交易软件", "东吴秀财 - Android端", "更多下载", "#downloadModule_1"),
    topic("dw-software-check", "dw-download", "如何校验官网交易客户端的完整性", "软件下载 账户安全 SM3 校验 客户端",
          "下载中心／SM3摘要计算工具", "SM3摘要计算工具（安全工具）"),
    topic("dw-repo-renaming", "dw-repo-info", "国债逆回购更名后交易方式与收益计算是否变化", "逆回购 通用回购 计息 更名",
          "更名、交易方式及收益说明", "根据沪深交易所", "通用回购逆回购有哪些期限品种和代码"),
    topic("dw-repo-codes", "dw-repo-info", "通用回购逆回购期限品种与沪深代码", "逆回购 通用回购 证券代码 期限品种 204001 131810",
          "通用回购逆回购的期限品种和代码", "通用回购逆回购有哪些期限品种和代码"),
    topic("dw-repo-liquidity", "dw-repo-risk", "逆回购资金可用可取时间与交易风险", "逆回购 资金转出 可用可取 流动性风险 利率波动",
          "投资者需要注意哪些风险", "投资者需要注意哪些风险"),
    topic("dw-bse-appropriateness", "dw-bse-risk", "北交所风险警示及退市整理股票的权限与风险匹配", "北交所 风险警示 退市整理 风险评估 投资者适当性 权限开通",
          "风险揭示与适当性匹配", "参与北交所风险警示股票"),
    topic("dw-bse-last-day", "dw-bse-delisting", "北交所退市整理股票剩余交易日提醒", "北交所 退市整理 交易时间 最后交易日 风险警示",
          "退市整理期倒计时", "退市整理股票在摘牌前"),
    topic("dw-manager-account-safety", "dw-manager-risk", "客户经理能否代客理财与个人证券账户外借风险", "账户安全 客户经理 代客理财 账户外借 投资者保护",
          "秀财提醒", "秀财提醒"),
]
