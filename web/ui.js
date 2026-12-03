export const ROLES = {customer: "客户", agent: "客服坐席", mixed: "待分角色"};
export const FOLLOWUP = {none:"无需跟进", pending:"待跟进", done:"已跟进"};
export const PAGES = {desk: "坐席工作台", calls: "通话记录", customers: "客户档案", library: "知识库", saved: "我的收藏"};
export const esc = input => String(input ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
export const icon = name => `<svg class="ui" viewBox="0 0 24 24" aria-hidden="true"><use href="/assets/icons.svg#${name}"></use></svg>`;
export const elapsed = ms => {
  const sec = Math.floor(Math.max(0, ms || 0) / 1000);
  return [Math.floor(sec / 60), sec % 60].map(n => String(n).padStart(2,"0")).join(":");
};
export const when = value => value.slice(0, 16).replace("T", " ");
export const empty = (text, symbol="inbox") => `<div class="empty">${icon(symbol)}<span>${esc(text)}</span></div>`;
export const button = (action, text, symbol, cls="btn", value="") => `<button type="button" class="${cls}" data-action="${action}" data-value="${esc(value)}">${symbol ? icon(symbol) : ""}${esc(text)}</button>`;
const heading = (title, symbol, tone="") => `<div class="card-heading"><span class="card-icon ${tone}">${icon(symbol)}</span><h2>${title}</h2></div>`;
export const pageTitle = (title, description, actions="") => `<div class="page-title"><div><h1>${esc(title)}</h1><p>${esc(description)}</p></div>${actions ? `<div class="actions">${actions}</div>` : ""}</div>`;

export function nav(page, status) {
  const groups = [["服务工作区", [["desk","layout-dashboard"],["calls","history"],["customers","users-round"]]],
                  ["知识中心", [["library","library-big",status.entries],["saved","bookmark",status.favorites.length || ""]]]];
  return groups.map(([name, pages]) => `<div class="nav-group"><div class="nav-label">${name}</div>${pages.map(([p,symbol,count]) =>
    `<a href="#${p}" class="nav-link ${p===page ? "active":""}" ${p===page?'aria-current="page"':""}>${icon(symbol)}${PAGES[p]}${count ? `<span class="nav-num">${count}</span>` : ""}</a>`).join("")}</div>`).join("");
}

function highlight(text, words) {
  const sorted = words.filter(w => text.includes(w)).sort((a,b)=>b.length-a.length);
  if (!sorted.length) return esc(text);
  const pattern = new RegExp("(" + sorted.map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")).join("|") + ")", "g");
  return text.split(pattern).map((part,i)=>i%2 ? `<mark>${esc(part)}</mark>` : esc(part)).join("");
}

export function segmentRow(s, words, editable, audio) {
  const symbol = s.role === "agent" ? "headset" : s.role === "customer" ? "user-round" : "mic";
  const time = elapsed(s.offset_ms);
  const timestamp = audio ? `<button class="timecode seek-time" data-action="locate" data-value="${esc(s.id)}" aria-label="从 ${time} 回听">${icon("play")}${time}</button>` : `<span class="timecode">${time}</span>`;
  return `<div class="utterance" tabindex="-1" data-segment="${esc(s.id)}" data-offset="${s.offset_ms}">
    <span class="speaker ${s.role}">${icon(symbol)}</span><div class="utterance-body"><div class="utterance-meta">
    <b>${ROLES[s.role]}</b>${timestamp}
    ${editable ? `<button type="button" data-action="edit" data-value="${esc(s.id)}" class="edit-line" aria-label="校对 ${elapsed(s.offset_ms)} 的片段">${icon("pencil-line")} 校对</button>` : ""}</div>
    <p>${highlight(s.text,words)}</p></div></div>`;
}

export function chip(keyword, selected=false) {
  return `<button type="button" data-action="keyword" data-value="${esc(keyword)}" class="chip ${selected ? "selected":""}" aria-pressed="${selected}"><span>#</span>${esc(keyword)}</button>`;
}

export function fact(label, value, missing="待了解") {
  return `<div class="fact"><dt>${label}</dt><dd class="${value ? "" : "unknown"}">${esc(value || missing)}</dd></div>`;
}

export function profileFacts(profile) {
  return fact("关注业务",profile.markets.join("、")) + fact("咨询意向",profile.intents.join("、"));
}

export function customerInfo(record, contact) {
  const name=record?.name || contact.name;
  const hasAssets=record?.assets_yuan!==null && record?.assets_yuan!==undefined;
  const assets=hasAssets ? new Intl.NumberFormat("zh-CN",{maximumFractionDigits:2}).format(record.assets_yuan/10000) : "—";
  const permissions=record?.permissions || [];
  return `<div class="customer-data">
    <div class="customer-identity"><span class="monogram">${esc(Array.from(name)[0])}</span><div><strong>${esc(name)}</strong><span>${esc(contact.phone||"未登记号码")}</span></div></div>
    <div class="customer-number"><span>客户号</span><strong class="num">${esc(record?.customer_number || "未关联客户号")}</strong></div>
    <dl class="customer-facts">${fact("所属营业部",record?.branch,"未提供")}${fact("客户经理",record?.account_manager,"未提供")}</dl>
    <div class="account-metrics"><div><span>投资经验</span><strong>${esc(record?.investment_experience||"未提供")}</strong><small>客户档案记录</small></div>
      <div><span>总资产</span><strong class="asset-value num">${assets}${hasAssets?"<small>万元</small>":""}</strong><small>${record?.assets_as_of?"截至 "+esc(record.assets_as_of):"未提供资产数据"}</small></div></div>
    <section class="customer-permissions" aria-label="交易权限"><div class="customer-section-label"><h3>交易权限</h3><span>${record?"已开通 "+permissions.filter(p=>p.enabled).length+" 项":"未提供权限资料"}</span></div>
      ${record?`<ul class="permission-grid">${permissions.map(p=>`<li class="permission ${p.enabled?"enabled":"inactive"}"><span>${p.enabled?icon("check"):'<span class="permission-dash" aria-hidden="true">—</span>'}${esc(p.name)}</span><small>${p.enabled?"已开通":"未开通"}</small></li>`).join("")}</ul>`:'<p class="customer-unlinked">关联客户档案后查看已开通权限。</p>'}</section>
  </div>`;
}

export function phoneRecord(call, activeId="") {
  const current=call.id===activeId;
  return `<button type="button" class="phone-record ${current?"current":""}" data-action="open-call" data-value="${esc(call.id)}" ${current?'aria-current="true"':""}>
    <span class="phone-record-heading"><time datetime="${esc(call.started)}">${when(call.started)}</time><span class="num">${elapsed(call.duration_ms)}</span></span>
    <span class="phone-record-note">${esc(call.note || (current?"当前会话 · 查看转写与服务小结":"查看通话转写与服务小结"))}</span>
    <span class="phone-record-footer"><span>${current?"当前会话":statusLabel(call)} · ${call.audio?"含录音":"文字记录"}</span>${icon("arrow-up-right")}</span></button>`;
}

export function statusLabel(call) {
  if (call.mode === "sample") return "示例通话";
  return {active: "进行中",recording: "转写中",complete: "已归档",interrupted: "已中断"}[call.status] || "";
}

export function hero(call, live, playing, playback) {
  const demo = call.mode === "sample";
  const length = live?.ms ?? call.duration_ms;
  const label = live?.label || statusLabel(call);
  let control = `<span class="hero-badge">文本记录</span>`;
  if (live?.remote) control = '<span class="hero-badge">电话系统接入</span>';
  else if (live) control = button("stop",live.ending ? "整理转写中" : "结束录音","square","hero-btn");
  else if (call.audio) control = button("play",playing?"暂停回放":"回放录音",playing?"pause":"play","hero-btn");
  else if (call.status==="active" && call.mode==="manual") control = button("finish","结束通话","check","hero-btn");
  const durationLabel = playing ? "回放进度" : live && live.total ? "导入进度" : "通话时长";
  return `<section class="hero" aria-label="会话与音频">
    <div class="session-info"><div class="hero-kicker">${icon("phone-incoming")} 当前会话 <span class="hero-badge" id="call-status">${esc(label)}</span></div>
      <div class="caller-name">${esc(call.name)}</div><div class="hero-data">${icon("phone-call")}<span class="num">${esc(call.phone || "未登记号码")}</span></div>
      <div class="hero-small">${when(call.started).slice(5)}<span> · </span>${demo ? "示例录音" : ({mic:"实时音频",file:"导入录音",local:"本地导入",manual:"手动记录",gateway:"话务来电"}[call.mode] || "来电咨询")}</div></div>
    <div class="wave-panel"><div class="wave-caption"><span>${icon("audio-lines")} 音频波形</span><span>${call.mode==="manual" ? "无音频" : call.audio && !live ? "拖动进度条，回听原话" : "跟随通话实时更新"}</span></div>
      <canvas id="wave" aria-label="通话音量波形"></canvas>${call.audio && !live ? `<input id="seek" type="range" aria-label="录音回放位置" min="0" max="${length/1000}" step="0.1" value="${playback/1000}">` : ""}
      <div class="wave-axis"><span>00:00</span><span id="wave-mid">${elapsed((live?.total || length)/2)}</span><span id="wave-end">${elapsed(live?.total || length)}</span></div></div>
    <div class="hero-controls"><small id="duration-label">${durationLabel}</small><strong id="duration">${elapsed(playing?playback:length)}</strong><span id="hero-action">${control}</span></div></section>`;
}

export function ruleCard(r) {
  const company=r.exchange==="东吴证券";
  const other=r.exchange==="其他";
  return `<button type="button" class="rule-item" data-action="rule" data-value="${esc(r.id)}">
    <div class="rule-meta"><span class="exchange ${other?"other":company?"dw":r.exchange==="深交所"?"sz":""}">${icon(other?"book-open-text":"landmark")} ${esc(r.exchange)}</span><span class="rule-ref">${company||other?esc(r.kind):esc(r.refs)+" 条款"}</span></div>
    <h3>${esc(r.title)}</h3><p>${esc(r.excerpt)}</p><span class="rule-footer">${other?"查看知识详情":company?"查看业务资料":"查看完整条款"} ${icon("arrow-up-right")}</span></button>`;
}

export function desk(call, state, playing, playback) {
  const live = state.live?.id === call.id ? state.live : call.monitor;
  const actions = button("new-file","导入录音","upload") + button("new-mic","新建通话","plus","btn primary");
  const edit = call.mode!=="sample";
  const matched = state.related ?? call.recommendations;
  return pageTitle("坐席工作台","实时跟进客户来电，联查交易所规则与业务知识。", actions) + '<div id="incoming"></div>' + hero(call,live,playing,playback) +
    `<div class="desk-grid"><section class="card transcript"><div class="card-bar"><div class="panel-title">${heading(["local","manual"].includes(call.mode)?"通话片段":"实时转写","audio-lines")}<span class="count-text">${call.segments.length} 段发言</span></div>
      <div class="inline">${edit?button("add","补录","plus","ghost"):""}${button("copy","复制","copy","ghost")}</div></div>
      <div class="messages" id="messages">${call.segments.map(s=>segmentRow(s,call.keywords,edit,call.audio)).join("") || empty(live?"正在等待语音…":call.audio?"回放到客户发言的位置，点击补录即可记下原话。":"尚无通话片段，可点击补录。","mic")}</div>
      <div class="partial" id="partial" aria-live="polite"></div>
      <div class="keywords"><div class="keyword-head">${icon("tags")}识别关键词<small>点击检索相关规则</small></div>
      <div class="pills">${call.keywords.map(t=>chip(t,t===state.selected)).join("") || '<span class="small-note">随转写内容提取</span>'}</div></div>
      <section class="call-context" aria-label="本次咨询"><div class="customer-section-label"><h3>本次咨询</h3>${button("evidence","查看原话","text-quote","link-btn")}</div><dl>${profileFacts(call.profile)}</dl></section>
    </section>
    <aside class="desk-rail" aria-label="客户信息与通话交接"><section class="card customer-profile"><div class="card-bar">${heading("客户资料","contact")}<span class="badge ${call.customer?.is_demo?"warm":""}">${call.customer?.is_demo?"示例资料":"未关联资料"}</span></div>
      ${customerInfo(call.customer,call)}<div class="customer-card-foot">${call.customer?.is_demo?"示例客户档案，仅用于功能演示":"客户资料尚未关联"}</div></section>
    <section class="card wrapup" aria-label="通话交接"><div class="card-bar">${heading("服务小结","list-checks")}<span class="badge ${call.followup==="pending"?"warm":call.followup==="done"?"teal":""}">${call.revision?FOLLOWUP[call.followup]:"未标记"}</span></div>
      <p class="wrap-note ${call.note?"":"small-note"}">${esc(call.note || (edit?"记录本次处理结果和下一步安排，方便后续跟进。":"示例通话可导出交接记录。"))}</p>
      <div class="wrap-actions">${edit?button("review",call.revision?"编辑小结":"填写小结","pencil-line","btn"):""}<a class="link-btn" href="/api/calls/${encodeURIComponent(call.id)}/export" download>${icon("download")}导出记录</a></div></section>
    <section class="card customer-phone-records"><div class="card-bar">${heading("电话记录","history")}<span class="count-text">${(call.phone_records||[]).length} 次</span></div>
      <div class="phone-records">${(call.phone_records||[]).slice(0,3).map(c=>phoneRecord(c,call.id)).join("")}</div>
      <div class="customer-card-foot">${button("customer","查看完整客户档案","arrow-right","link-btn",call.customer_key)}</div></section></aside>
    <section class="card related" id="related"><div class="card-bar"><div class="panel-title">${heading("关联知识","book-open-text")}<span class="count-text">${state.selected ? "关键词 · "+esc(state.selected) : "通话匹配"}</span></div>
      <a class="link-btn" href="#library">进入知识库 ${icon("arrow-right")}</a></div><div class="rule-grid">${matched.slice(0,4).map(ruleCard).join("")}</div>
      ${!matched.length?empty("当前暂无匹配条款，可进入知识库搜索。","book-open"):""}</section></div>`;
}

export function callRow(c) {
  return `<button class="list-row" data-action="open-call" data-value="${esc(c.id)}"><span class="monogram">${esc(Array.from(c.name)[0])}</span>
    <span class="grow"><strong>${esc(c.name)}${c.customer?`<span class="row-customer-number num">${esc(c.customer.customer_number)}</span>`:""}</strong><small>${esc(c.phone||"未登记号码")} · ${when(c.started)}</small>${c.note?`<small class="call-note">${esc(c.note)}</small>`:""}</span>
    ${c.followup && c.followup!=="none"?`<span class="badge ${c.followup==="pending"?"warm":"teal"}">${FOLLOWUP[c.followup]}</span>`:""}<span class="badge ${c.mode==="sample"?"warm":""}">${statusLabel(c)}</span><span class="num small-note">${elapsed(c.duration_ms)}</span>${icon("chevron-right")}</button>`;
}

export function followupFilters(value) {
  return `<div class="filter-row" aria-label="跟进状态筛选">${[["","全部通话"],["pending","待跟进"],["done","已跟进"]].map(([key,label])=>
    `<button class="filter ${key===value?"on":""}" data-action="filter-followup" data-value="${key}" aria-pressed="${key===value}">${label}</button>`).join("")}</div>`;
}

export function exchangeFilters(value) {
  return `<div class="filter-row" aria-label="资料来源筛选">${["","东吴证券","上交所","深交所","其他"].map(x=>
    `<button class="filter ${x===value?"on":""}" data-action="exchange" data-value="${x}" aria-pressed="${x===value}">${x||"全部来源"}</button>`).join("")}</div>`;
}

export function libraryInfo(status) {
  return `<span>${icon("library-big")}<b>${status.sources}</b> 份来源资料</span><span><b>${status.entries}</b> 个业务主题</span><span>${icon("clock-3")} 最近更新 ${status.fetched_at.slice(0,10)}</span>`;
}

export function importPanel(visible) {
  return `<div id="knowledge-other" ${visible?"":"hidden"}>
    <section class="knowledge-upload" aria-labelledby="knowledge-upload-title"><div class="upload-intro"><div><h3 id="knowledge-upload-title">添加你的知识资料</h3><p>提交网址、文档或图片，解析完成后自动入库，可与其他资料一起检索。</p></div><span class="badge">自动解析</span></div>
      <div class="upload-options">${[["url","external-link","添加网址","读取公开网页或在线文档"],["document","upload","上传文档","PDF、Word、PPT、文本"],["image","plus","上传图片","截图、照片或扫描件"]].map(([kind,symbol,title,note])=>`<button type="button" class="upload-option" data-action="import-knowledge" data-value="${kind}"><span class="upload-symbol">${icon(symbol)}</span><span><strong>${title}</strong><small>${note}</small></span>${icon("arrow-up-right")}</button>`).join("")}</div>
      <p class="upload-hint">每个文件最大 20 MB，单次可上传 5 个文件。解析期间可继续使用工作台。</p></section>
    <section class="import-history" aria-label="最近导入"><div class="import-history-heading"><h3>最近导入</h3><span class="small-note">解析成功后自动更新下方知识</span></div><div id="knowledge-import-jobs" aria-live="polite"><p class="small-note">正在读取导入记录…</p></div></section></div>`;
}

export function importJobs(jobs) {
  if(!jobs.length) return '<p class="import-empty">还没有导入记录，从上方添加第一份资料。</p>';
  return jobs.slice(0,8).map(job=>`<div class="import-job ${job.status}"><span class="import-state-icon">${icon(job.status==="ready"?"check":job.status==="failed"?"circle-alert":"clock-3")}</span><div class="import-job-info"><strong>${esc(job.title)}</strong><span>${job.status==="ready"?"已入库 · "+job.topics+" 个主题":esc(job.phase)}</span>${job.error?`<p role="alert">${esc(job.error)}</p>`:""}</div><time datetime="${esc(job.created_at)}">${when(job.created_at).slice(5)}</time>${job.status==="failed"?button("retry-import","重试","","ghost",job.id):job.status==="ready"?button("rule","查看知识","arrow-right","link-btn",job.first_entry_id):'<span class="import-pending-label">处理中</span>'}</div>`).join("");
}

export const searchBox = (hint,value="") => `<label class="searchbox">${icon("search")}<input id="search" type="search" maxlength="150" placeholder="${esc(hint)}" value="${esc(value)}" aria-label="${esc(hint)}"></label>`;
export const modalHeader = title => `<div class="dialog-head"><h2 id="dialog-title">${esc(title)}</h2><button class="icon" data-action="close" aria-label="关闭">${icon("x")}</button></div>`;
