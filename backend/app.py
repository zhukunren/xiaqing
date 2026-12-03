from contextlib import asynccontextmanager
from typing import Literal
from urllib.parse import quote, urlparse

from fastapi import FastAPI, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import database as db
from . import insights, local_audio, speech


@asynccontextmanager
async def startup(app):
    db.initialize()
    app.state.catalog, app.state.rules = insights.read_index()
    yield


app = FastAPI(title="东吴证券 · 客户服务工作台", lifespan=startup)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"])


@app.middleware("http")
async def same_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin and urlparse(origin).netloc != request.headers.get("host"):
        return JSONResponse({"detail": "请在本地工作台操作"}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


Role = Literal["customer", "agent", "mixed"]


class NewCall(BaseModel):
    name: str = Field("", max_length=40)
    phone: str = Field("", max_length=32)
    mode: Literal["mic", "file", "manual", "gateway"] = "mic"


class Segment(BaseModel):
    role: Role
    text: str = Field(min_length=1, max_length=3000)


class ManualSegment(Segment):
    offset_ms: int = Field(0, ge=0, le=86400000)


class CorrectedSegment(Segment):
    offset_ms: int | None = Field(None, ge=0, le=86400000)


class Review(BaseModel):
    note: str = Field("", max_length=2000)
    followup: Literal["none", "pending", "done"]
    revision: int = Field(ge=0)


FOLLOWUP = {"none": "无需跟进", "pending": "待跟进", "done": "已跟进"}
ROLES = {"customer": "客户", "agent": "客服坐席", "mixed": "待分角色"}


class Favorite(BaseModel):
    saved: bool


def get_call(call_id):
    try:
        return db.call_row(call_id)
    except KeyError:
        raise HTTPException(404, "未找到这次通话")


def editable(call_id):
    call = get_call(call_id)
    if call["mode"] == "sample":
        raise HTTPException(409, "示例通话为只读，请新建通话以记录业务")
    return call


def rule_summary(rule):
    parts = rule["clauses"]
    return dict(id=rule["id"], title=rule["title"], tags=rule["tags"], exchange=rule["exchange"],
                refs="、".join(p["ref"].rstrip("、") for p in parts),
                excerpt=" ".join(p["text"].replace("\n", "") for p in parts)[:160], published=rule["doc"]["published"])


@app.get("/api/status")
def status():
    with db.connect() as conn:
        fav = [r[0] for r in conn.execute("SELECT rule_id FROM favorites ORDER BY rowid DESC")]
    index = app.state.catalog
    return dict(speech=speech.available(), speech_model=speech.MODEL, entries=len(index["entries"]), sources=len(index["sources"]),
                fetched_at=index["fetched_at"], favorites=fav,
                promo_available=(db.ROOT / "web/media/soochow-workbench.mp4").is_file())


@app.get("/api/rules")
def rules(q: str = Query("", max_length=300), exchange: Literal["上交所", "深交所"] | None = None):
    return [rule_summary(r) for r in insights.rank(app.state.rules, q, exchange)]


@app.get("/api/rules/{rule_id}")
def rule_details(rule_id: str):
    if rule_id not in app.state.rules:
        raise HTTPException(404, "未找到该知识条目")
    return app.state.rules[rule_id]


@app.get("/api/sources/{source_id}/original")
def original(source_id: str):
    source = next((s for s in app.state.catalog["sources"] if s["id"] == source_id), None)
    if not source:
        raise HTTPException(404, "未找到原件")
    path = db.ROOT / "knowledge/originals" / source["original"]
    return FileResponse(path, filename=source["title"] + path.suffix, media_type="application/octet-stream")


@app.put("/api/favorites/{rule_id}")
def favorite(rule_id: str, item: Favorite):
    rule_details(rule_id)
    with db.connect() as conn:
        if item.saved:
            conn.execute("INSERT OR IGNORE INTO favorites VALUES (?)", (rule_id,))
        else:
            conn.execute("DELETE FROM favorites WHERE rule_id=?", (rule_id,))
    return {"saved": item.saved}


@app.get("/api/calls")
def calls():
    return db.summaries()


@app.post("/api/calls", status_code=201)
def create_call(item: NewCall):
    try:
        call_id = db.new_call(item.name, item.phone, item.mode)
        return {"id": call_id, "desk_url": f"/?call={call_id}#desk", "stream_path": f"/api/calls/{call_id}/stream"}
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/api/recordings", status_code=201)
def import_audio(audio: UploadFile, name: str = Form("", max_length=40), phone: str = Form("", max_length=32)):
    try:
        call_id = local_audio.import_recording(audio.file, name, phone)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return {"id": call_id, "desk_url": f"/?call={call_id}#desk"}


@app.get("/api/calls/{call_id}")
def details(call_id: str):
    call = get_call(call_id)
    segments = db.segments_for(call_id)
    topics = insights.keywords(" ".join(s["text"] for s in segments))
    recommended = insights.rank(app.state.rules, " ".join(topics))[:4] if topics else []
    return {**call, "monitor": speech.monitor(call_id), "segments": segments, "keywords": topics, "profile": insights.profile(segments),
            "recommendations": [rule_summary(r) for r in recommended]}


@app.get("/api/incoming")
def incoming():
    with db.connect() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT id,name,phone FROM calls WHERE mode='gateway' AND status='recording' ORDER BY started DESC")]


@app.post("/api/calls/{call_id}/segments", status_code=201)
def add_segment(call_id: str, item: ManualSegment):
    call = editable(call_id)
    if call["audio"] and item.offset_ms > call["duration_ms"]:
        raise HTTPException(422, "片段时间超过了录音时长")
    if not item.text.strip():
        raise HTTPException(422, "请输入通话内容")
    segment_id = db.append_segment(call_id, item.offset_ms, item.role, item.text.strip(), "manual")
    return {"id": segment_id}


@app.put("/api/calls/{call_id}/segments/{segment_id}")
def correct(call_id: str, segment_id: str, item: CorrectedSegment):
    call = editable(call_id)
    if item.offset_ms is not None and (not call["audio"] or item.offset_ms > call["duration_ms"]):
        raise HTTPException(422, "请选择录音范围内的时间")
    if not item.text.strip():
        raise HTTPException(422, "请输入通话内容")
    with db.connect() as conn:
        found = conn.execute("""UPDATE segments SET text=?,role=?,origin='corrected',offset_ms=COALESCE(?,offset_ms)
                                WHERE id=? AND call_id=?""",
                             (item.text.strip(), item.role, item.offset_ms, segment_id, call_id)).rowcount
    if not found:
        raise HTTPException(404, "未找到该片段")
    return {"id": segment_id}


@app.put("/api/calls/{call_id}/review")
def review(call_id: str, item: Review):
    editable(call_id)
    if not db.save_review(call_id, item.note.strip(), item.followup, item.revision):
        raise HTTPException(409, "这个小结已在其他窗口更新。请复制当前草稿，重新打开后核对。")
    return {"revision": item.revision + 1}


def timecode(ms):
    minutes, seconds = divmod(ms // 1000, 60)
    return f"{minutes:02}:{seconds:02}"


@app.get("/api/calls/{call_id}/export")
def export_record(call_id: str):
    call = get_call(call_id)
    parts = db.segments_for(call_id)
    profile = insights.profile(parts)
    stamp = call["started"][:16].replace("T", " ")
    lines = ["东吴证券客户服务工作台 · 通话交接记录", "", f"客户称呼　{call['name']}",
             f"来电号码　{call['phone'] or '未登记'}", f"通话时间　{stamp}", f"通话时长　{timecode(call['duration_ms'])}",
             "", "【服务小结】", call["note"] or "暂无小结", "跟进状态　" + (FOLLOWUP[call["followup"]] if call["revision"] else "未标记"),
             "", "【客户自述与咨询】", "关注业务　" + ("、".join(profile["markets"]) or "待了解"),
             "投资经验　" + (profile["experience"] or "待了解"), "资产自述　" + (profile["assets"] or "待了解"),
             "咨询意向　" + ("、".join(profile["intents"]) or "待了解"), "", "【逐句记录】"]
    lines.extend([f"{timecode(s['offset_ms'])}　{ROLES[s['role']]}　{s['text']}" for s in parts] or ["暂无片段"])
    filename = f"通话交接记录_{stamp.replace(':', '').replace(' ', '_')}_{call_id[:8]}.txt"
    return PlainTextResponse("\ufeff" + "\r\n".join(lines) + "\r\n", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename)
    })


@app.post("/api/calls/{call_id}/finish")
def finish(call_id: str):
    editable(call_id)
    with db.connect() as conn:
        if not conn.execute("UPDATE calls SET status='complete' WHERE id=? AND status IN ('active','complete')",
                            (call_id,)).rowcount:
            raise HTTPException(409, "请先在录音窗口结束音频输入")
    return {"status": "complete"}


@app.get("/api/calls/{call_id}/audio")
def recording(call_id: str):
    call = get_call(call_id)
    if not call["audio"]:
        raise HTTPException(404, "这次通话尚无可回放的录音")
    path = db.ROOT / "sample/consultation.wav" if call_id == "sample" else db.AUDIO / f"{call_id}.wav"
    if not path.is_file():
        raise HTTPException(404, "录音文件不存在")
    return FileResponse(path, media_type="audio/wav")


@app.get("/api/customers/{customer_key}")
def customer(customer_key: str):
    calls = [c for c in db.summaries() if c["customer_key"] == customer_key]
    if not calls:
        raise HTTPException(404, "未找到客户记录")
    conversations = [s for c in reversed(calls) for s in db.segments_for(c["id"])]
    return {"calls": calls, "profile": insights.profile(conversations)}


app.websocket("/api/calls/{call_id}/stream")(speech.stream)
app.mount("/", StaticFiles(directory=db.ROOT / "web", html=True), name="web")
