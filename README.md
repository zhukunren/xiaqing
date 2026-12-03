# 客服·营销AI赋能平台

坐席可在同一页面接收千问实时转写、查看客户自述、点击关键词检索交易所条款，并回听已归档的录音。前端使用原生 Web 和 Web Audio，Python 后端使用 FastAPI、WebSocket 与 SQLite。

把 3 分钟中文宣传片放到本地 `web/media/soochow-workbench.mp4` 后，可在侧栏点击“观看产品演示”播放或下载。宣传片使用模拟来电演示录音补录、回听原话、核对规则与通话交接。

## 在本机启动

双击 **启动工作台.cmd**，或在项目目录运行以下命令。工作台默认在本机 8000 端口提供服务。[打开工作台](http://127.0.0.1:8000/)

```powershell
.\.venv\Scripts\python.exe run.py --open
```

在新机器上使用 Python 3.11 及以上版本。启动脚本会在首次运行时创建虚拟环境并安装依赖。手动安装可执行以下命令。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 语音与坐席操作

1. 首页提供一段带有模拟来电信息的中文合成录音。点击“回放录音”可跟随时间轴试听。
2. 点击“新建通话”，选择麦克风或电话音频输入设备。若设备只输出客户声音，选择“客户侧音源”。混音通话选择“混合通话”，之后可逐句确认角色。已有音频通过“导入录音”打开，双声道文件可指定客户所在声道。
3. Python 将 16 kHz PCM 音频流提交至阿里云百炼官方的 **qwen3-asr-flash-realtime**。临时识别文字即时显示，最终句子写入时间轴。结束录音时，后端等待百炼返回最后一句及会话结束事件，再归档音频。双声道分配给两个独立的实时识别会话。[百炼实时语音识别协议](https://help.aliyun.com/zh/model-studio/qwen-asr-realtime-interaction-process)
4. 点击关键词即可查看关联规则。条款详情提供原文、条款定位、发布日期、生效日期、采集日期及下载入口。客服也可以在“知识库”输入问题，并按来源筛选。
5. “客户资料”展示客户号、所属营业部、客户经理、投资经验、资产及交易权限；“本次咨询”从客户发言中提取关注业务和咨询意向，点击“查看原话”可定位发言。投资经验、资产与权限使用客户档案数据，转写内容不会修改这些字段。按相同来电号码归集历史咨询，未填号码的通话各自建档。
6. 在“导入录音”中选择“导入录音 · 本地补录”，可将一小时以内的录音保存在本机，无需百炼密钥。拖动波形下方的进度条，在发言处点击“补录”，起点会自动带入，也可手动调整。点击片段时间或画像依据中的“回听原话”，即可从该句播放。
7. 在“服务小结”记录已处理事项和下一步，选择“待跟进”后即可在“通话记录”中筛出这次咨询。完成回访后可将其改为“已跟进”。“导出记录”会下载带脱敏号码、服务小结、客户自述和逐句时间的 UTF-8 文本。

### 示例客户资料

目前客户资料仅提供示例，尚未连接真实客户系统。`sample/customer.json` 配置陈女士的 12 位客户号 `012000012345`、石路营业部、示例客户经理王敏、投资经验 2 年 8 个月、总资产 532,000 元，以及 8 项交易权限的开通状态。页面明确显示“示例资料”，新增的真实通话不会自动套用示例客户资料。

该文件也提供两条只读的历史电话记录，启动时按固定 ID 写入，不会因重启重复创建。历史示例仅含文字记录，首页示例通话可以回放录音。客户档案按同一客户归集三次电话记录，点击记录可查看原话与服务小结；列表支持按客户号、营业部和客户经理搜索。交接记录导出包含示例客户资料，投资经验和资产来自客户档案。

### 百炼配置

后端读取服务器环境变量 `DASHSCOPE_API_KEY`，也兼容 `QWEN_API_KEY`。重启进程后读取新配置。浏览器可见配置状态，密钥仅用于服务端到阿里云的加密连接。[百炼 API Key 获取说明](https://help.aliyun.com/zh/model-studio/get-api-key)

默认使用北京地域。`DASHSCOPE_REGION` 可设为 `cn-beijing` 或 `ap-southeast-1`，须与密钥地域相符。设置 `DASHSCOPE_WORKSPACE_ID` 后使用该业务空间的官方专属域名。项目提供本机坐席工作站，录音、转写、收藏及号码的加盐关联标识保存在 `runtime`，界面显示脱敏号码。音频转写由百炼按账户实际用量计费。

### 对接电话系统

本机话务适配器可以从 PBX、软电话或录音设备获取音频，按下面的顺序接入。生产线路的厂商接口和凭据由实际话务系统提供。

1. 发送 `POST /api/calls`，JSON 正文为 `{"name":"客户称呼","phone":"","mode":"gateway"}`。返回值中的 `desk_url` 可直接在坐席浏览器打开。适配器开始推流后，已打开的工作台也会显示来电入口。
2. 连接 `ws://127.0.0.1:8000` 加上返回的 `stream_path`，并指定 `?layout=customer-left` 或 `customer-right`。单声道可选 `customer`、`agent` 或 `mixed`。
3. 后端返回 `{"type":"ready"}` 后，按实时节奏发送 16 kHz、有符号 16 位小端 PCM 二进制数据，建议每块 100 毫秒。双声道按左右声道交错排列。后端实时返回 `partial`、`segment` 和 `ack` 事件。
4. 挂断时发送文本帧 `{"type":"end"}`，等到 `done` 再断开。失败时服务返回 `error`，保留已接收的录音与最终文字。坐席端可回放、校对及查看历史。其他 HTTP 接口可在交互文档中查看。[本机接口文档](http://127.0.0.1:8000/docs)

## 知识库来源与更新

首批知识库采集于 **2026 年 12 月 2 日**，包含以下六份官方文件，拆分为 22 个业务主题。每个主题使用采集程序从原件提取的完整对应条款。

- 上交所交易规则，涵盖科创板权限、涨跌幅、沪市申报、撤单、盘后交易等。[交易规则（2026 年修订）](https://www.sse.com.cn/lawandrules/sselawsrules2025/stocks/exchange/c/c_20260424_10816482.shtml)
- 深交所交易规则，涵盖深市交易时段、涨跌幅、盘后申报等。[交易规则（2026 年修订）](https://www.szse.cn/lawrules/rule/trade/current/t20260424_620190.html)
- 深交所创业板投资者适当性管理办法，涵盖新申请个人投资者准入、风险揭示和后续评估。[创业板投资者适当性管理实施办法](https://www.szse.cn/lawrules/rule/allrules/bussiness/t20200427_576495.html)
- 沪市首次公开发行股票网上发行实施细则，涵盖持有市值、申购额度、申购时间及重复申购。[网上发行实施细则](https://www.sse.com.cn/lawandrules/sselawsrules2025/stocks/issue/c/c_20250515_10778982.shtml)
- 上交所和深交所分别发布的融资保证金比例调整通知。[上交所通知](https://www.sse.com.cn/lawandrules/sselawsrules2025/trade/specific/margin/c/c_20261122_10838633.shtml)、[深交所通知](https://www.szse.cn/disclosure/notice/t20261122_623985.html)

`knowledge/catalog.py` 登记来源、人工整理的主题标题、定位条款和检索词。`knowledge/originals` 保存原始发布页与附件，`knowledge/index.json` 保存提取结果、来源 URL、时间和 SHA-256。日常检索使用该快照。更新已登记文件时运行以下命令并重启服务。遇到交易所发布新版本，应先更新来源和条款定位。

```powershell
.\.venv\Scripts\python.exe scripts\sync_knowledge.py
```

### 东吴证券官网资料

2026 年 12 月 3 日新增东吴证券官网及其官方投教基地的 **12 份来源资料、22 个业务主题**，与原有交易所规则合并后共 **18 份来源、44 个主题**。页面可按“东吴证券”“上交所”“深交所”筛选，支持关键词检索、收藏、原文快照下载及官网原文跳转。

- [证券经纪线上业务办理](https://www.dwzq.com.cn/main/services/wealth/securitiesEconom/index.html)：权限开通、账户与对账单查询、找回客户号、身份证更新及风险测评。
- [融资融券](https://www.dwzq.com.cn/main/services/wealth/securitiesFinan/margin/index.html)：开通条件检测、手机预约与临柜办理。
- [港股通](https://www.dwzq.com.cn/main/services/wealth/securitiesEconom/HKStock/index.html)：办理渠道、个人参与条件和机构申请材料。
- [股票期权准入条件](https://www.dwzq.com.cn/main/services/wealth/securitiesEconom/shareOption/soGuide/soentry/index.html)、[期权风险参数公示](https://www.dwzq.com.cn/main/services/wealth/securitiesEconom/shareOption/index.html)：个人与机构准入、保证金及风险值、大额出金预约。
- [替代交易方式公示](https://www.dwzq.com.cn/main/online/disclosure/alternativeTradeMethods/index.html)、[下载中心](https://www.dwzq.com.cn/main/online/download/index.html)：交易故障应对、电话委托、官网软件下载与 SM3 完整性校验。
- 2026 年 5 月 27 日[逆回购业务名称与期限代码说明](https://edu.dwzq.com.cn/zq/article/12082)、[逆回购资金可用可取及风险说明](https://edu.dwzq.com.cn/zq/article/12083)。
- 2026 年 11 月 12 日[北交所风险警示与适当性匹配](https://edu.dwzq.com.cn/rdzj/article/12853)、[退市整理期剩余交易日提醒](https://edu.dwzq.com.cn/rdzj/article/12852)，以及 2026 年 6 月 9 日[客户经理代客理财风险案例](https://edu.dwzq.com.cn/fxjs1/article/12209)。

新条目按官网实际正文分段提取，原始 HTML 与 SHA-256 同步保存。未标注发布日期、生效日期的业务页面保持空值，页面显示“官网未标注”；有明确发布日期的投教文章保留原日期。各份来源单独记录采集时间，投教解读和动态业务参数在详情中注明资料类型及适用提示。

更新官网资料时运行以下命令并重启服务。两个采集脚本分别替换自己登记的来源，均会保留另一组资料。

```bash
.venv/bin/python scripts/sync_dwzq_knowledge.py
```

### “其他”知识与用户资料导入

知识库内选择“其他”，或访问 `/#library/other`，可添加公开网址、上传文档和图片。每个文件最大 20 MB，单次最多 5 个文件。文档支持 PDF、DOCX、PPTX、TXT、MD、CSV，图片支持 PNG、JPG、WEBP；PDF 最多 40 页，扫描页或文档内图片最多 12 张，正文最多 10 万字。加密或超出限制的资料需要另存、拆分后上传。

服务先读取网页或文档正文，将图片和扫描页作为图片输入，再通过本机官方 `@openai/codex-sdk` 调用已登录的 Codex 提取带标题、关键词、内容及原文定位的知识条目。解析在后台依次进行，页面自动更新状态和结果；失败可重试，服务重启后会恢复未完成的任务。相同文件重复提交会复用已有任务。

“其他”资料与官网快照分别存储：原件在 `runtime/knowledge`，任务及解析结果在 SQLite 的 `knowledge_imports` 表。成功解析后立即参与全库搜索、来源筛选、收藏和通话关联知识推荐，采集脚本更新官网资料时不会覆盖用户上传内容。详情显示用户导入来源、导入时间和原件下载；网址资料另外保留原始网址入口，不将上传内容标为交易所发布的规则。

首次部署需要 Python 依赖及 Node.js 18 以上环境，并执行：

```bash
.venv/bin/pip install -r requirements.txt
npm ci
codex login
```

服务运行账户需能使用本机 Codex 的现有配置和登录状态。默认调用 `/usr/bin/codex`，其他安装位置可设置 `XIAQING_CODEX_BIN`。SDK 使用只读模式，关闭命令执行、网页搜索、应用和 MCP 工具，上传内容仅作为待解析资料输入。公开网址每次连接和跳转均校验并固定到公网 IP，不读取内网及云元数据地址。

API：`POST /api/knowledge/imports` 接收 multipart 表单的 `url` 或 `file`（二选一），可带 `title`；`GET /api/knowledge/imports` 查看最近导入，`GET /api/knowledge/imports/{id}` 查看状态，`POST /api/knowledge/imports/{id}/retry` 重试失败任务。`GET /api/rules?exchange=其他` 查询已入库内容。

## 品牌素材

导航使用东吴证券官网彩色中英文组合标志。界面沿用官网深蓝 `#00337A`、亮蓝 `#0079C2` 和辅助金色 `#A28458`。字体与界面图标的开源许可保存在 `web/assets`。[官网标志](https://www.dwzq.com.cn/ws/images/f-logo.png)、[官网配色样式](https://www.dwzq.com.cn/ws/css/style.css)
# xiaqing
