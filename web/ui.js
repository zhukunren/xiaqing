export const ROLES = {customer: "客户", agent: "客服坐席", mixed: "待分角色"};
export const FOLLOWUP = {none:"无需跟进", pending:"待跟进", done:"已跟进"};
export const PAGES = {desk: "坐席工作台", calls: "通话记录", customers: "客户档案", library: "规则知识库", saved: "我的收藏"};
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

export function fact(label, value) {
  return `<div class="fact"><dt>${label}</dt><dd class="${value ? "" : "unknown"}">${esc(value || "待了解")}</dd></div>`;
}

export function profileFacts(profile) {
  return fact("关注业务",profile.markets.join("、")) + fact("投资经验",profile.experience ? profile.experience+"（客户自述）":"") +
         fact("资产自述",profile.assets) +
         fact("咨询意向",profile.intents.join("、"));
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
    <div><div class="hero-kicker">${icon("phone-incoming")} 当前会话 <span class="hero-badge" id="call-status">${esc(label)}</span></div>
      <div class="caller-name">${esc(call.name)}</div><div class="hero-data">${icon("phone-call")}<span class="num">${esc(call.phone || "未登记号码")}</span></div>
      <div class="hero-small">${when(call.started).slice(5)}<span> · </span>${demo ? "示例录音" : ({mic:"实时音频",file:"导入录音",local:"本地导入",manual:"手动记录",gateway:"话务来电"}[call.mode] || "来电咨询")}</div></div>
    <div class="wave-panel"><div class="wave-caption"><span>${icon("audio-lines")} 音频波形</span><span>${call.mode==="manual" ? "无音频" : "PCM / 16 kHz"}</span></div>
      <canvas id="wave" aria-label="通话音量波形"></canvas>${call.audio && !live ? `<input id="seek" type="range" aria-label="录音回放位置" min="0" max="${length/1000}" step="0.1" value="${playback/1000}">` : ""}
      <div class="wave-axis"><span>00:00</span><span id="wave-mid">${elapsed((live?.total || length)/2)}</span><span id="wave-end">${elapsed(live?.total || length)}</span></div></div>
    <div class="hero-controls"><small id="duration-label">${durationLabel}</small><strong id="duration">${elapsed(playing?playback:length)}</strong><span id="hero-action">${control}</span></div></section>`;
}

export function ruleCard(r) {
  return `<button type="button" class="rule-item" data-action="rule" data-value="${esc(r.id)}">
    <div class="rule-meta"><span class="exchange ${r.exchange==="深交所"?"sz":""}">${icon("landmark")} ${esc(r.exchange)}</span><span>${esc(r.refs)} 条款</span>${icon("arrow-up-right")}</div>
    <h3>${esc(r.title)}</h3><p>${esc(r.excerpt)}</p></button>`;
}

export function desk(call, state, playing, playback) {
  const live = state.live?.id === call.id ? state.live : call.monitor;
  const actions = button("new-file","导入录音","upload") + button("new-mic","新建通话","plus","btn primary");
  const edit = call.mode!=="sample";
  const profile = call.profile;
  const matched = state.related ?? call.recommendations;
  return pageTitle("坐席工作台","实时跟进客户来电，联查交易所规则与业务知识。", actions) + '<div id="incoming"></div>' + hero(call,live,playing,playback) +
    `<div class="desk-grid"><section class="card transcript"><div class="card-bar">${heading(["local","manual"].includes(call.mode)?"通话片段":"实时转写","audio-lines")}
      <div class="inline">${edit?button("add","补录","plus","ghost"):""}${button("copy","复制","copy","ghost")}</div></div>
      <div class="messages" id="messages">${call.segments.map(s=>segmentRow(s,call.keywords,edit,call.audio)).join("") || empty(live?"正在等待语音…":call.audio?"回放到客户发言的位置，点击补录即可记下原话。":"尚无通话片段，可点击补录。","mic")}</div>
      <div class="partial" id="partial" aria-live="polite"></div>
      <div class="keywords"><div class="keyword-head">${icon("tags")}识别关键词<small>点击检索相关规则</small></div>
      <div class="pills">${call.keywords.map(t=>chip(t,t===state.selected)).join("") || '<span class="small-note">随转写内容提取</span>'}</div></div>
    </section><section class="card profile"><div class="card-bar">${heading("客户画像","contact","gold")}<span class="small-note">本次通话</span></div>
      <div class="profile-content"><div class="identity"><span class="monogram">${esc(Array.from(call.name)[0])}</span><div><strong>${esc(call.name)}</strong><small>${esc(call.phone||"未登记号码")}</small></div></div>
      <dl class="facts">${profileFacts(profile)}</dl></div><div class="profile-foot"><span>基于客户发言</span>${button("evidence","查看依据","text-quote","link-btn")}</div></section></div>
    <section class="card wrapup" aria-label="通话交接"><div class="card-bar"><div class="card-heading">${heading("服务小结","list-checks")}<span class="badge ${call.followup==="pending"?"warm":call.followup==="done"?"teal":""}">${call.revision?FOLLOWUP[call.followup]:"未标记"}</span></div>
      <div class="inline">${edit?button("review",call.revision?"编辑小结":"填写小结","pencil-line","link-btn"):""}<a class="link-btn" href="/api/calls/${encodeURIComponent(call.id)}/export" download>${icon("download")}导出记录</a></div></div>
      <p class="wrap-note ${call.note?"":"small-note"}">${esc(call.note || (edit?"记录本次处理结果和下一步安排。":"示例通话可导出交接记录。"))}</p></section>
    <section class="card related" id="related"><div class="card-bar"><div class="card-heading">${heading("关联知识","book-open-text")}<span class="count-text">${state.selected ? "关键词 · "+esc(state.selected) : "通话匹配"}</span></div>
      <a class="link-btn" href="#library">进入知识库 ${icon("arrow-right")}</a></div><div class="rule-grid">${matched.slice(0,4).map(ruleCard).join("")}</div>
      ${!matched.length?empty("当前暂无匹配条款，可进入知识库搜索。","book-open"):""}</section>`;
}

export function callRow(c) {
  return `<button class="list-row" data-action="open-call" data-value="${esc(c.id)}"><span class="monogram">${esc(Array.from(c.name)[0])}</span>
    <span class="grow"><strong>${esc(c.name)}</strong><small>${esc(c.phone||"未登记号码")} · ${when(c.started)}</small></span>
    ${c.followup && c.followup!=="none"?`<span class="badge ${c.followup==="pending"?"warm":"teal"}">${FOLLOWUP[c.followup]}</span>`:""}<span class="badge ${c.mode==="sample"?"warm":""}">${statusLabel(c)}</span><span class="num small-note">${elapsed(c.duration_ms)}</span>${icon("chevron-right")}</button>`;
}

export function followupFilters(value) {
  return `<div class="filter-row" aria-label="跟进状态筛选">${[["","全部通话"],["pending","待跟进"],["done","已跟进"]].map(([key,label])=>
    `<button class="filter ${key===value?"on":""}" data-action="filter-followup" data-value="${key}" aria-pressed="${key===value}">${label}</button>`).join("")}</div>`;
}

export function exchangeFilters(value) {
  return `<div class="filter-row" aria-label="交易所筛选">${["","上交所","深交所"].map(x=>
    `<button class="filter ${x===value?"on":""}" data-action="exchange" data-value="${x}" aria-pressed="${x===value}">${x||"全部交易所"}</button>`).join("")}</div>`;
}

export const searchBox = (hint,value="") => `<label class="searchbox">${icon("search")}<input id="search" type="search" maxlength="150" placeholder="${esc(hint)}" value="${esc(value)}" aria-label="${esc(hint)}"></label>`;
export const modalHeader = title => `<div class="dialog-head"><h2 id="dialog-title">${esc(title)}</h2><button class="icon" data-action="close" aria-label="关闭">${icon("x")}</button></div>`;
