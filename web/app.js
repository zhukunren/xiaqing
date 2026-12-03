import {prepareAudio, openSpeech, localRecording} from "./audio.js";
import {ROLES, FOLLOWUP, PAGES, esc, icon, elapsed, when, empty, button, pageTitle, nav, desk, ruleCard,
        callRow, exchangeFilters, followupFilters, searchBox, modalHeader, profileFacts} from "./ui.js";

const $ = selector => document.querySelector(selector);
const main = $("#main"), dialog = $("#dialog"), player = $("#player");
const state = {page:"desk", status:null, call:null, calls:[], live:null, selected:"", related:null, q:"", exchange:"", followup:""};
let ruleRequest = 0, detailRequest = 0, searchTimer, toastTimer, stream, checkingGateway = false;
const enc = encodeURIComponent;

async function api(path, method="GET", body) {
  const json = body!==undefined && !(body instanceof FormData);
  const response = await fetch("/api/"+path, {method, headers:json ? {"Content-Type":"application/json"} : {},
                                            body:json ? JSON.stringify(body) : body});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail==="string" ? data.detail : "请检查输入后重试。");
  return data;
}
function toast(message) {
  const node = $("#toast");
  node.textContent=message; node.hidden=false;
  clearTimeout(toastTimer); toastTimer=setTimeout(()=>{node.hidden=true;},4400);
}
function show(html) {
  $("#dialog-body").innerHTML=html;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop=0;
}
function close() { if (dialog.open) dialog.close(); }
function menu(open) { $(".sidebar").classList.toggle("open",open); $("#nav-scrim").hidden=!open; }

function refreshChrome() {
  $("#navigation").innerHTML=nav(state.page,state.status);
  $("#crumb-page").textContent=PAGES[state.page];
  document.title=PAGES[state.page]+" · 东吴证券";
  $("#engine-state").innerHTML=state.status.speech ? '<i class="status-dot"></i>百炼 API 已配置' : '<i class="status-dot" style="background:#af883c"></i>等待配置 API Key';
}
function paintWave() {
  const canvas=$("#wave");
  if (!canvas || !state.call) return;
  const w=canvas.clientWidth, h=canvas.clientHeight;
  if (!w || !h) return;
  const scale=Math.min(window.devicePixelRatio||1,2);
  canvas.width=Math.round(w*scale); canvas.height=Math.round(h*scale);
  const ctx=canvas.getContext("2d"); ctx.scale(scale,scale);
  const live=state.live?.id===state.call.id ? state.live : state.call.monitor;
  const peaks=live?.peaks || state.call.peaks || [];
  const count=Math.max(20,Math.min(148,Math.floor(w/4)));
  const y=h/2, step=w/count;
  ctx.fillStyle="#a9d6f04d"; ctx.fillRect(0,y-.5,w,1);
  const progress = player.dataset.call===state.call.id && player.duration ? player.currentTime/player.duration : 0;
  for(let i=0;i<count;i++){
    const level=peaks[Math.min(peaks.length-1,Math.floor(i/count*peaks.length))]||0;
    const height=Math.max(2,level*(h-6));
    ctx.fillStyle=progress>i/count ? "#fff" : `rgba(${Math.round(125+level*76)},${Math.round(205+level*42)},255,${.55+level*.45})`;
    ctx.beginPath(); ctx.roundRect(i*step,y-height/2,Math.max(1.5,step*.54),height,1.1); ctx.fill();
  }
}
function playbackState() {
  if (state.page!=="desk"||!state.call?.audio||state.live?.id===state.call.id||!$("#hero-action")) return;
  const playing=!player.paused, current=player.currentTime*1000, positioned=playing || current>0;
  const action=playing?"暂停回放":player.ended?"重新回放":current>0?"继续回放":"回放录音";
  const control=$("#hero-action button");
  if(control && control.textContent!==action){
    control.innerHTML=icon(playing?"pause":"play")+action;
  }
  $("#duration-label").textContent=positioned?"回放进度":"通话时长";
  $("#duration").textContent=elapsed(positioned?current:state.call.duration_ms);
  const seek=$("#seek");
  if(seek) {
    seek.value=player.currentTime;
    seek.style.setProperty("--played",Math.min(100,current/Math.max(1,state.call.duration_ms)*100)+"%");
    seek.setAttribute("aria-valuetext",elapsed(current)+"，共 "+elapsed(state.call.duration_ms));
  }
  const rows=[...main.querySelectorAll(".utterance")];
  const active=positioned ? rows.filter(r=>Number(r.dataset.offset)<=current+1).at(-1) : null;
  rows.forEach(row=>row.classList.toggle("playing",row===active));
  paintWave();
}
function renderDesk(scrollEnd=false) {
  if (state.page!=="desk"||!state.call) return;
  if(state.call.audio && player.dataset.call!==state.call.id) {
    player.dataset.call=state.call.id;
    player.src="/api/calls/"+enc(state.call.id)+"/audio";
  }
  const previous=$("#messages")?.scrollTop||0;
  main.innerHTML=desk(state.call,state,!player.paused,player.currentTime*1000);
  const messages=$("#messages");
  messages.scrollTop=scrollEnd?messages.scrollHeight:previous;
  updateLive(); paintWave(); playbackState();
}
function updateLive() {
  const live=state.live?.id===state.call?.id ? state.live : state.call?.monitor;
  if (!live||state.page!=="desk"||!$("#partial")) return;
  $("#call-status").textContent=live.label;
  $("#partial").textContent=Object.entries(live.partial).filter(([,v])=>v).map(([k,v])=>ROLES[k]+" · "+v).join("　");
  $("#duration").textContent=elapsed(live.ms);
  $("#wave-end").textContent=elapsed(live.total||live.ms); $("#wave-mid").textContent=elapsed((live.total||live.ms)/2);
  paintWave();
}
async function loadDetail(id, scrollEnd=false) {
  const sequence=++detailRequest;
  const call=await api("calls/"+enc(id));
  if(sequence!==detailRequest) return;
  state.call=call; renderDesk(scrollEnd);
}
function setDeskUrl() {
  if(location.hash!=="#desk") history.pushState(null,"","#desk");
  state.page="desk"; menu(false); refreshChrome();
}
async function visitCall(id) {
  if(state.live && state.live.id!==id) {
    toast("请先结束正在转写的通话，再切换记录。"); return;
  }
  close(); player.pause(); delete player.dataset.call; player.removeAttribute("src"); player.load();
  state.selected=""; state.related=null; setDeskUrl();
  await loadDetail(id);
  sessionStorage.setItem("seat-call",id);
  window.scrollTo(0,0);
}

function groups() {
  const result=new Map();
  for(const c of state.calls) {
    if(!result.has(c.customer_key)) result.set(c.customer_key,[]);
    result.get(c.customer_key).push(c);
  }
  return [...result.values()];
}
function listPeople() {
  const needle=state.q.trim().toLowerCase();
  const match=c=>(c.name+c.phone+c.started).toLowerCase().includes(needle);
  const rows=state.page==="calls" ? state.calls.filter(c=>match(c) && (!state.followup || c.followup===state.followup)).map(callRow) : groups().filter(g=>g.some(match)).map(g=>{
    const c=g[0];
    return `<button class="list-row" data-action="customer" data-value="${esc(c.customer_key)}"><span class="monogram">${esc(Array.from(c.name)[0])}</span><span class="grow"><strong>${esc(c.name)}</strong><small>${esc(c.phone||"未登记号码")} · 最近咨询 ${when(c.started)}</small></span><span class="badge">${c.mode==="sample"?"示例客户":g.length+" 次咨询"}</span>${icon("chevron-right")}</button>`;
  });
  if($("#list-results")) $("#list-results").innerHTML=rows.join("") || empty("没有符合条件的记录。");
  if($("#people-count")) $("#people-count").textContent=rows.length+(state.page==="calls"?" 次通话":" 位客户");
}
async function loadRules() {
  const seq=++ruleRequest, page=state.page;
  const search=new URLSearchParams({q:state.q});
  if(state.exchange) search.set("exchange",state.exchange);
  const rules=await api("rules?"+search);
  if(seq!==ruleRequest || state.page!==page) return;
  const visible=page==="saved" ? rules.filter(r=>state.status.favorites.includes(r.id)) : rules;
  const dest=$("#list-results");
  if(!dest) return;
  dest.innerHTML=visible.length ? `<div class="rule-grid">${visible.map(ruleCard).join("")}</div>` :
    empty(page==="saved" && !state.status.favorites.length ? "在条款详情中点击收藏，即可在此查阅。" : "没有匹配的条款，请更换关键词或交易所。","book-open");
  $("#result-count").textContent=visible.length+" 条";
}
async function route() {
  const name=location.hash.slice(1);
  state.page=Object.hasOwn(PAGES,name)?name:"desk";
  const page=state.page;
  menu(false); close(); state.q=""; state.exchange=""; state.followup="";
  if(page!=="desk") player.pause();
  refreshChrome(); window.scrollTo(0,0);
  if(page==="desk") {
    if(state.call) { renderDesk(); await loadDetail(state.call.id); }
    else {
      const url=new URL(location.href);
      const explicit=url.searchParams.get("call");
      const stored=explicit || sessionStorage.getItem("seat-call");
      try { await loadDetail(stored||"sample"); }
      catch(e) { if(!stored) throw e; sessionStorage.removeItem("seat-call"); await loadDetail("sample"); }
      if(explicit){
        url.searchParams.delete("call");history.replaceState(null,"",url);
        if(state.call) sessionStorage.setItem("seat-call",state.call.id);
      }
    }
    return;
  }
  if(page==="library" || page==="saved") {
    const details=page==="library"?"检索上海证券交易所、深圳证券交易所正式发布的业务条款。":"集中查阅已收藏的交易所规则。";
    main.innerHTML=pageTitle(PAGES[page],details) +
      `<div class="library-info"><span>${icon("library-big")}<b>${state.status.sources}</b> 份官方文件</span><span><b>${state.status.entries}</b> 个业务主题</span><span>${icon("clock-3")} 采集于 ${state.status.fetched_at.slice(0,10)}</span></div>
      <section class="card list-card"><div class="card-bar"><h2 class="section-title">${page==="saved"?"收藏条款":"业务条款"}</h2><span id="result-count" class="count-text"></span></div>
      <div class="toolbar">${searchBox("输入关键词、业务问题或条款内容")}<div id="filters">${exchangeFilters("")}</div></div><div id="list-results"></div></section>`;
    await loadRules(); return;
  }
  const calls=await api("calls");
  if(page!==state.page) return;
  state.calls=calls;
  main.innerHTML=pageTitle(PAGES[page], page==="calls"?"回放录音，查阅或校对历史通话。":"按来电号码归集咨询记录，查看客户自述与历次关注事项。")+
    `<section class="card list-card"><div class="card-bar"><h2 class="section-title">${page==="calls"?"通话列表":"客户列表"}</h2><span class="count-text" id="people-count"></span></div>
    <div class="toolbar">${searchBox("搜索客户称呼、日期或号码尾号")}${page==="calls"?'<div id="followup-filters">'+followupFilters("")+'</div>':""}</div><div id="list-results"></div></section>`;
  listPeople();
}

async function ruleDialog(id) {
  const r=await api("rules/"+enc(id)), d=r.doc;
  const saved=state.status.favorites.includes(id);
  show(modalHeader("条款详情")+`<span class="exchange ${d.exchange==="深交所"?"sz":""}">${icon("landmark")} ${d.exchange}</span><h3 class="details-title">${esc(r.title)}</h3>
    <div class="source-title">${esc(d.title)}</div>${r.clauses.map(c=>`<div class="provision"><strong>${esc(c.ref)}</strong><p>${esc(c.text)}</p></div>`).join("")}
    <dl class="source-meta"><dt>发布日期</dt><dd>${d.published}</dd><dt>生效日期</dt><dd>${d.effective}</dd><dt>采集时间</dt><dd>${when(r.fetched_at)}（北京时间）</dd></dl>
    <div class="dialog-actions">${button("favorite",saved?"取消收藏":"收藏条款","bookmark","btn",id)}
    <a class="btn" href="/api/sources/${enc(d.id)}/original" download>${icon("download")}下载原件</a>
    <a class="btn primary" href="${esc(d.url)}" target="_blank" rel="noopener noreferrer">${icon("external-link")}交易所原文</a></div>`);
}
async function favorite(id) {
  const saved=!state.status.favorites.includes(id);
  await api("favorites/"+enc(id),"PUT",{saved});
  state.status=await api("status"); refreshChrome();
  if(state.page==="saved") await loadRules();
  await ruleDialog(id); toast(saved?"已加入我的收藏":"已取消收藏");
}
async function keyword(term) {
  if(state.selected===term){state.selected="";state.related=null;renderDesk();return;}
  state.selected=term;
  const id=state.call.id;
  const matches=await api("rules?"+new URLSearchParams({q:term}));
  if(id!==state.call?.id || term!==state.selected) return;
  state.related=matches;
  renderDesk();
  $("#related")?.scrollIntoView({behavior:"smooth",block:"nearest"});
}
function evidence() {
  const records=state.call.profile.evidence;
  const unique=new Map();
  for(const r of records) {
    if(!unique.has(r.id)) unique.set(r.id,{...r,fields:[]});
    unique.get(r.id).fields.push(r.field);
  }
  show(modalHeader("客户画像依据")+'<p class="dialog-note">以下信息取自本次通话中已标记为客户的发言。</p>'+
    ([...unique.values()].map(r=>`<div class="provision"><strong>${elapsed(r.offset_ms)} · ${esc(r.fields.join("、"))}</strong><p>${esc(r.text)}</p>${button("locate",state.call.audio?"回听原话":"定位原话",state.call.audio?"play":"text-quote","link-btn",r.id)}</div>`).join("")||
     empty("尚无可归属的客户发言。混合录音可先校对片段角色。","text-quote")));
}
async function locateSegment(id) {
  const segment=state.call.segments.find(s=>s.id===id);
  if(!segment) return;
  close();
  const row=main.querySelector(`[data-segment="${CSS.escape(id)}"]`);
  row?.focus({preventScroll:true});
  row?.scrollIntoView({block:"nearest"});
  if(state.call.audio){
    player.currentTime=segment.offset_ms/1000;
    await player.play();
  }
}
function reviewDialog() {
  const call=state.call;
  show(modalHeader("编辑服务小结")+`<form id="review-form" data-call="${esc(call.id)}" data-revision="${call.revision}">
    <label class="field">处理结果与下一步<textarea name="note" maxlength="2000" placeholder="记录已核对的事项，以及下一位坐席需要接手的工作。">${esc(call.note)}</textarea></label>
    <label class="field">跟进状态<select name="followup">${Object.entries(FOLLOWUP).map(([key,val])=>`<option value="${key}" ${call.followup===key?"selected":""}>${val}</option>`).join("")}</select></label>
    <p id="review-error" class="notice" role="alert"></p><div class="dialog-actions">${button("close","取消","","btn")}<button class="btn primary" type="submit">保存小结</button></div></form>`);
}
async function customer(id) {
  const data=await api("customers/"+enc(id));
  const c=data.calls[0];
  show(modalHeader(c.name+" · 客户档案")+`<p class="dialog-note">${esc(c.phone||"未登记号码")} · 共 ${data.calls.length} 次咨询</p>
    <dl class="facts">${profileFacts(data.profile)}</dl><h3 class="section-title" style="margin:19px 0 8px">历史通话</h3>${data.calls.map(callRow).join("")}`);
}
function editSegment(id) {
  const row=state.call.segments.find(s=>s.id===id);
  if(state.call.audio) player.pause();
  const position=row?.offset_ms ?? Math.round(player.currentTime*1000);
  show(modalHeader(row?"校对转写":"补录通话片段")+`<form id="edit-form" data-id="${esc(id||"")}"><label class="field">说话人<select name="role">${Object.entries(ROLES).map(([k,v])=>`<option value="${k}" ${(row?.role||"customer")===k?"selected":""}>${v}</option>`).join("")}</select></label>
    ${state.call.audio?`<label class="field">片段起点（秒）<input type="number" name="offset" min="0" max="${state.call.duration_ms/1000}" step="0.001" value="${Math.min(position,state.call.duration_ms)/1000}" required></label>`:""}
    <label class="field">发言内容<textarea name="text" maxlength="3000" required placeholder="输入客户或坐席的原话">${esc(row?.text||"")}</textarea></label>
    <p class="dialog-note">保存后将重新提取关键词并更新客户画像。</p><div class="dialog-actions">${button("close","取消","","btn")}<button class="btn primary" type="submit">保存片段</button></div></form>`);
}

function layoutOptions(mode) {
  const items=[["customer","客户侧音源"],["mixed","混合通话，逐句标注"],["agent","坐席侧音源"]];
  if(mode==="file") items.push(["customer-left","双声道 · 左客户 / 右坐席"],["customer-right","双声道 · 左坐席 / 右客户"]);
  return items.map(([key,name])=>`<option value="${key}" ${mode==="file"&&key==="mixed"?"selected":""}>${name}</option>`).join("");
}
function inputFields(mode) {
  if(mode==="manual") return '<p class="dialog-note">建立通话后，可补录对话并检索相关规则。</p>';
  const fileField='<label class="field file-box">通话录音<input type="file" name="audio" accept="audio/*,.wav,.mp3,.m4a,.ogg,.webm" required></label>';
  if(mode==="local") return fileField+'<p class="dialog-note">录音保存在本机。导入一小时以内的音频后，可回听并按时间补录客户或坐席发言。</p>';
  return (mode==="file" ? fileField :
    '<label class="field">音频设备<select name="device"><option value="">系统默认输入设备</option></select></label>')+
    `<label class="field">音频声道<select name="layout">${layoutOptions(mode)}</select><small>仅客户侧发言进入画像。混合声道可在转写后逐句确认角色。</small></label>
    <p class="dialog-note ${state.status.speech?"":"warn"}">${state.status.speech?"音频将由 Python 后端发送至阿里云百炼千问实时语音识别服务。":"请在服务端设置 DASHSCOPE_API_KEY 后重启，以启用千问转写。"}</p>`;
}
const submitLabel = mode => mode==="manual"?"创建记录":mode==="local"?"导入录音":"开始转写";
function fillDevices() {
  const target=$('[name="device"]');
  if(!target || !navigator.mediaDevices?.enumerateDevices) return;
  navigator.mediaDevices.enumerateDevices().then(devices=>{
    if(!target.isConnected) return;
    for(const d of devices.filter(d=>d.kind==="audioinput"&&d.deviceId && d.deviceId!=="default")) {
      target.add(new Option(d.label||"音频输入设备 "+target.options.length,d.deviceId));
    }
  }).catch(()=>{});
}
function newDialog(mode) {
  if(state.live){toast("请先结束当前录音。");return;}
  const importing=mode==="file";
  if(importing && !state.status.speech) mode="local";
  show(modalHeader(importing?"导入通话录音":"新建通话")+`<form id="call-form"><div class="form-row"><label class="field">客户称呼<input name="name" maxlength="40" placeholder="如 陈女士" autocomplete="off"></label>
    <label class="field">来电号码（选填）<input name="phone" maxlength="25" type="tel" placeholder="用于关联历史咨询" autocomplete="off"></label></div>
    <label class="field">记录方式<select name="mode"><option value="mic" ${mode==="mic"?"selected":""}>实时语音转写</option><option value="file" ${mode==="file"?"selected":""}>导入录音 · 千问转写</option><option value="local" ${mode==="local"?"selected":""}>导入录音 · 本地补录</option><option value="manual">手动记录</option></select></label>
    <div id="input-fields">${inputFields(mode)}</div><p id="form-error" class="notice" role="alert"></p>
    <div class="dialog-actions">${button("close","取消","","btn")}<button class="btn primary" id="start-call" type="submit">${icon(importing?"upload":"mic")}<span>${submitLabel(mode)}</span></button></div></form>`);
  fillDevices();
}

async function startCall(form) {
  const values=new FormData(form), mode=values.get("mode"), layout=values.get("layout")||"mixed";
  const start=$("#start-call"), error=$("#form-error");
  error.textContent=""; start.disabled=true;
  start.querySelector("span").textContent="正在准备…";
  let input, created;
  try {
    const number=values.get("phone").replace(/[\s()-]/g,"").replace(/^\+86/,"");
    if(number&&!/^\d{7,15}$/.test(number)) throw new Error("请输入 7 至 15 位来电号码，或留空。");
    if(mode==="local"){
      const audio=await localRecording(values.get("audio"));
      if(!form.isConnected||!dialog.open) return;
      const upload=new FormData();
      upload.set("name",values.get("name"));upload.set("phone",number);upload.set("audio",audio,"call.wav");
      start.querySelector("span").textContent="正在保存…";
      const call=await api("recordings","POST",upload);
      if(form.isConnected && dialog.open) await visitCall(call.id);
      toast("录音已保存到本机，可从回放位置补录原话。");
      return;
    }
    if(mode!=="manual"){
      if(!state.status.speech) throw new Error("请先在服务端配置百炼 API Key。");
      input=await prepareAudio(mode,values.get("audio"),layout,values.get("device"));
    }
    if(!form.isConnected||!dialog.open){input?.release();return;}
    created=await api("calls","POST",{name:values.get("name"),phone:number,mode});
    await visitCall(created.id);
    if(mode==="manual"){editSegment("");return;}
    const live={id:created.id,ms:0,total:input.duration,peaks:[],partial:{},label:"连接千问中",ending:false};
    state.live=live; renderDesk();
    stream=openSpeech(created.id,layout,input,{
      ready(){live.label="实时转写中";updateLive();},
      level(value){live.peaks.push(value);if(live.peaks.length>128)live.peaks.shift();},
      message(event){
        if(event.type==="ack") live.ms=event.ms;
        if(event.type==="partial") live.partial[event.role]=event.text;
        if(event.type==="segment") loadDetail(live.id,true).catch(e=>toast(e.message));
        updateLive();
      },
      finishing(){live.ending=true;live.label="等待最终转写";renderDesk(true);},
      async closed(message){
        state.live=null;stream=null;
        await loadDetail(live.id,true).catch(e=>toast(e.message));
        if(message) show(modalHeader("转写状态")+`<p class="dialog-note">${esc(message)}</p>`);
        else toast("通话已归档，可回放录音或校对转写。");
      }
    });
  } catch(e) {
    input?.release();
    const msg=e.name==="NotAllowedError" ? "麦克风权限未开启。请在浏览器中允许使用麦克风，或选择导入录音。" :
      e.name==="NotFoundError" ? "未检测到音频设备，可选择导入录音或手动记录。" : e.message;
    if(form.isConnected && dialog.open) error.textContent=msg; else toast(msg);
  } finally {
    if(start.isConnected){start.disabled=false;start.querySelector("span").textContent=submitLabel(mode);}
  }
}

async function dispatch(action,value) {
  switch(action){
    case "menu": menu(true);break;
    case "close": close();break;
    case "promo":
      player.pause();
      show(modalHeader("客户服务工作台 · 产品演示")+`<video class="promo-video" controls playsinline preload="metadata" aria-label="三分钟中文产品宣传片" poster="/media/soochow-workbench-cover.jpg" src="/media/soochow-workbench.mp4"></video>
        <div class="dialog-actions"><a class="btn" href="/media/soochow-workbench.mp4" download="东吴证券客户服务工作台宣传片.mp4">${icon("download")}下载宣传片</a></div>`);
      break;
    case "new-mic": newDialog("mic");break;
    case "new-file": newDialog("file");break;
    case "rule": await ruleDialog(value);break;
    case "favorite": await favorite(value);break;
    case "evidence": evidence();break;
    case "locate": await locateSegment(value);break;
    case "review": reviewDialog();break;
    case "filter-followup": state.followup=value;$("#followup-filters").innerHTML=followupFilters(value);listPeople();break;
    case "customer": await customer(value);break;
    case "open-call": await visitCall(value);break;
    case "keyword": await keyword(value);break;
    case "exchange": state.exchange=value;$("#filters").innerHTML=exchangeFilters(value);await loadRules();break;
    case "add": editSegment("");break;
    case "edit": editSegment(value);break;
    case "copy": {
      const body=state.call.segments.map(s=>elapsed(s.offset_ms)+" "+ROLES[s.role]+"　"+s.text).join("\n");
      if(!body){toast("尚无可复制的转写片段。");break;}
      await navigator.clipboard.writeText(body);toast("已复制通话转写。");break;
    }
    case "stop": await stream?.finish();break;
    case "finish": await api("calls/"+enc(state.call.id)+"/finish","POST");await loadDetail(state.call.id);toast("通话已归档。");break;
    case "play":
      if(!player.paused){player.pause();break;}
      if(player.dataset.call!==state.call.id || !player.getAttribute("src")){
        player.dataset.call=state.call.id;player.src="/api/calls/"+enc(state.call.id)+"/audio";
      }
      await player.play();break;
  }
}
document.addEventListener("click",event=>{
  const target=event.target.closest("[data-action]");
  if(target) dispatch(target.dataset.action,target.dataset.value||"").catch(e=>toast(e.message));
});
document.addEventListener("submit",async event=>{
  const form=event.target;
  if(!["edit-form","call-form","review-form"].includes(form.id)) return;
  event.preventDefault();
  if(form.id==="call-form"){await startCall(form);return;}
  const submit=form.querySelector('[type="submit"]'); submit.disabled=true;
  try{
    const vals=new FormData(form), id=form.dataset.id;
    if(form.id==="review-form") {
      const callId=form.dataset.call;
      await api("calls/"+enc(callId)+"/review","PUT",{note:vals.get("note"),followup:vals.get("followup"),revision:Number(form.dataset.revision)});
      if(state.call?.id===callId) {close();await loadDetail(callId);}
      toast("服务小结已保存。");return;
    }
    const body={role:vals.get("role"),text:vals.get("text")};
    if(vals.has("offset")) body.offset_ms=Math.round(Number(vals.get("offset"))*1000);
    else if(!id) body.offset_ms=state.live?.ms ?? (state.call.mode==="manual" && state.call.status==="active"
        ? Math.max(state.call.duration_ms,Date.now()-new Date(state.call.started).getTime()) : state.call.duration_ms);
    const path="calls/"+enc(state.call.id)+"/segments"+(id?"/"+enc(id):"");
    await api(path,id?"PUT":"POST",body);close();await loadDetail(state.call.id,true);toast("片段已保存。");
  }catch(e){
    if(form.id==="review-form" && form.isConnected) {
      $("#review-error").textContent=e.message;
      if(state.call?.id===form.dataset.call) await loadDetail(form.dataset.call).catch(()=>{});
    } else toast(e.message);
  }finally{submit.disabled=false;}
});
document.addEventListener("input",event=>{
  if(event.target.id==="seek") {player.currentTime=Number(event.target.value);playbackState();return;}
  if(event.target.id!=="search") return;
  state.q=event.target.value;
  clearTimeout(searchTimer);
  if(state.page==="calls"||state.page==="customers") listPeople();
  else searchTimer=setTimeout(()=>loadRules().catch(e=>toast(e.message)),130);
});
document.addEventListener("change",event=>{
  if(event.target.name!=="mode") return;
  const mode=event.target.value;
  const files=$('[name="audio"]')?.files;
  $("#input-fields").innerHTML=inputFields(mode);$("#form-error").textContent="";
  const fileInput=$('[name="audio"]');
  if(fileInput && files?.length) fileInput.files=files;
  $("#start-call span").textContent=submitLabel(mode);fillDevices();
});
dialog.addEventListener("click",event=>{if(event.target===dialog)close();});
dialog.addEventListener("close",()=>dialog.querySelector("video")?.pause());
$("#nav-scrim").addEventListener("click",()=>menu(false));
window.addEventListener("hashchange",()=>route().catch(e=>toast(e.message)));
window.addEventListener("resize",paintWave);
for(const type of ["timeupdate","play","pause","ended","seeked","loadedmetadata"]) player.addEventListener(type,playbackState);
window.addEventListener("beforeunload",event=>{if(state.live){event.preventDefault();event.returnValue="";}});
async function checkGateway() {
  if(checkingGateway || state.live || state.page!=="desk" || !state.call || document.hidden) return;
  checkingGateway=true;
  try {
    const current=state.call;
    if(current.mode==="gateway" && ["active","recording"].includes(current.status)){
      await loadDetail(current.id,true);
    } else {
      const calls=await api("incoming");
      const panel=$("#incoming");
      if(!panel || current.id!==state.call?.id) return;
      panel.innerHTML=calls.map(c=>`<div class="incoming-banner"><span>${icon("phone-incoming")} 话务来电 · ${esc(c.name)}　${esc(c.phone)}</span>${button("open-call","查看通话","arrow-right","link-btn",c.id)}</div>`).join("");
    }
  } catch { /* The next poll restores the monitor when connectivity returns. */ }
  finally { checkingGateway=false; }
}
async function init() {
  document.querySelectorAll("[data-icon]").forEach(el=>{el.innerHTML=icon(el.dataset.icon);});
  const date=new Intl.DateTimeFormat("zh-CN",{year:"numeric",month:"long",day:"numeric",weekday:"short",timeZone:"Asia/Shanghai"}).format(new Date());
  $("#today").innerHTML=`<span class="date-group">${icon("calendar-days")}${esc(date)}</span>`;
  state.status=await api("status");
  $('[data-action="promo"]').hidden=!state.status.promo_available;
  await route();checkGateway();setInterval(checkGateway,1800);
}
init().catch(e=>{main.innerHTML=empty("加载失败："+e.message,"circle-alert");});
