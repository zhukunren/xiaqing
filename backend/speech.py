"""Duplex audio bridge between the local seat and Alibaba Cloud Qwen-ASR-Realtime."""

import asyncio
import base64
import json
import logging
import os
import re
import uuid
import wave
from array import array
from contextlib import AsyncExitStack
from urllib.parse import urlencode, urlparse

from fastapi import WebSocket, WebSocketDisconnect
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from . import database as db

RATE = 16000
MODEL = "qwen3-asr-flash-realtime"
LAYOUTS = {"mixed": ["mixed"], "customer": ["customer"], "agent": ["agent"],
           "customer-left": ["customer", "agent"], "customer-right": ["agent", "customer"]}
LOG = logging.getLogger("uvicorn.error")
ACTIVE = {}


def api_key():
    return (os.environ.get("DASHSCOPE_API_KEY") or os.environ.get("QWEN_API_KEY") or "").strip()


def available():
    return bool(api_key())


def endpoint():
    region = os.environ.get("DASHSCOPE_REGION", "cn-beijing").strip()
    legacy = {"cn-beijing": "dashscope.aliyuncs.com", "ap-southeast-1": "dashscope-intl.aliyuncs.com"}
    if region not in legacy:
        raise SpeechError("请设置与百炼密钥匹配的北京或新加坡地域。")
    workspace = os.environ.get("DASHSCOPE_WORKSPACE_ID", "").strip()
    if workspace and not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", workspace):
        raise SpeechError("请检查百炼业务空间 ID。")
    host = f"{workspace}.{region}.maas.aliyuncs.com" if workspace else legacy[region]
    return f"wss://{host}/api-ws/v1/realtime?" + urlencode({"model": MODEL})


class SpeechError(Exception):
    pass


def provider_error(event):
    info = event.get("error") or {}
    code = re.sub(r"[^A-Za-z0-9_.-]", "", str(info.get("code", "")))[:64]
    return SpeechError("百炼未能完成转写，请核对密钥地域、模型权限和额度。" + (f"（{code}）" if code else ""))


async def send_event(channel, kind, **data):
    await channel.send(json.dumps({"event_id": "event_" + uuid.uuid4().hex, "type": kind, **data}))


async def open_channel(stack):
    headers = {"Authorization": "Bearer " + api_key(), "OpenAI-Beta": "realtime=v1"}
    try:
        channel = await stack.enter_async_context(connect(endpoint(), additional_headers=headers,
                                                          open_timeout=12, close_timeout=3, max_size=2**20))
    except InvalidStatus as exc:
        raise SpeechError(f"百炼连接被拒绝（HTTP {exc.response.status_code}），请核对密钥、地域和模型权限。") from None
    await send_event(channel, "session.update", session={
        "modalities": ["text"], "input_audio_format": "pcm", "sample_rate": RATE,
        "input_audio_transcription": {"language": "zh"},
        "turn_detection": {"type": "server_vad", "threshold": 0.2, "silence_duration_ms": 500},
    })
    async with asyncio.timeout(15):
        while True:
            event = json.loads(await channel.recv())
            if event["type"] == "session.updated":
                return channel
            if event["type"] == "error":
                raise provider_error(event)


def wave_peaks(levels):
    if not levels or not max(levels):
        return []
    step = max(1, (len(levels) + 143) // 144)
    condensed = [max(levels[i:i+step]) for i in range(0, len(levels), step)]
    top = max(condensed)
    return [round((value / top) ** .8, 3) for value in condensed]


class Session:
    def __init__(self, ws, call_id, roles):
        self.ws, self.call_id, self.roles = ws, call_id, roles
        self.frames = 0
        self.levels = []
        self.connected = True
        self.ending = False
        self.send_lock = asyncio.Lock()
        self.partial = {}

    async def notify(self, event):
        if event.get("type") == "partial":
            self.partial[event["role"]] = event["text"]
        async with self.send_lock:
            if self.connected:
                try:
                    await self.ws.send_json(event)
                except (WebSocketDisconnect, RuntimeError, OSError):
                    self.connected = False

    async def listen(self, channel, role):
        starts, finished_ids = {}, set()
        async for message in channel:
            event = json.loads(message)
            kind, item = event["type"], event.get("item_id", "")
            if kind == "input_audio_buffer.speech_started":
                starts[item] = max(0, int(event.get("audio_start_ms", 0)))
            elif kind == "conversation.item.input_audio_transcription.text":
                await self.notify({"type": "partial", "role": role, "text": event.get("text", "") + event.get("stash", "")})
            elif kind == "conversation.item.input_audio_transcription.completed":
                text = (event.get("transcript") or "").strip()
                if text and item not in finished_ids:
                    offset = starts.pop(item, max(0, self.frames * 1000 // RATE - 500))
                    segment = db.append_segment(self.call_id, offset, role, text, "qwen")
                    finished_ids.add(item)
                    await self.notify(dict(type="segment", id=segment, offset_ms=offset, text=text, role=role))
                await self.notify({"type": "partial", "role": role, "text": ""})
            elif kind == "session.finished" and self.ending:
                return
            elif kind == "error" or kind.endswith("transcription.failed"):
                raise provider_error(event)
        raise SpeechError("百炼连接意外关闭，已接收的录音和转写已保留。")

    async def pump(self, channels, writer):
        while self.connected:
            message = await self.ws.receive()
            if message["type"] == "websocket.disconnect":
                self.connected = False
                break
            if message.get("text") is not None:
                if json.loads(message["text"]).get("type") != "end":
                    raise SpeechError("无法识别音频指令。")
                break
            pcm = message.get("bytes") or b""
            size = 2 * len(self.roles)
            if not pcm or len(pcm) % size or len(pcm) > RATE * size:
                raise SpeechError("请使用 16 kHz、16 位 PCM 音频，每块不超过一秒。")
            writer.writeframes(pcm)
            samples = array("h", pcm)
            self.frames += len(pcm) // size
            window = samples[::8]
            self.levels.append((sum(v * v for v in window) / max(1, len(window))) ** .5)
            for index, channel in enumerate(channels):
                block = samples[index::2].tobytes() if len(channels) == 2 else pcm
                await send_event(channel, "input_audio_buffer.append", audio=base64.b64encode(block).decode("ascii"))
            await self.notify({"type": "ack", "ms": self.frames * 1000 // RATE})
        self.ending = True
        await asyncio.gather(*(send_event(c, "session.finish") for c in channels))

    async def run(self):
        async with AsyncExitStack() as stack:
            channels = [await open_channel(stack) for _ in self.roles]
            writer = stack.enter_context(wave.open(str(db.AUDIO / f"{self.call_id}.wav"), "wb"))
            writer.setparams((len(channels), 2, RATE, 0, "NONE", "not compressed"))
            await self.notify({"type": "ready", "sample_rate": RATE, "channels": len(channels), "model": MODEL})
            readers = [asyncio.create_task(self.listen(c, r)) for c, r in zip(channels, self.roles)]
            sender = asyncio.create_task(self.pump(channels, writer))
            tasks = [sender, *readers]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
                if not self.ending:
                    raise SpeechError("百炼会话提前结束。")
                await asyncio.wait_for(asyncio.gather(*tasks), timeout=40)
            finally:
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)


async def stream(ws: WebSocket, call_id: str):
    origin = ws.headers.get("origin")
    if origin and urlparse(origin).netloc != ws.headers.get("host"):
        await ws.close(code=1008)
        return
    await ws.accept()
    roles = LAYOUTS.get(ws.query_params.get("layout", "mixed"))
    message = None
    if not roles:
        message = "请选择有效的音频声道。"
    elif not available():
        message = "请在 Python 服务端配置 DASHSCOPE_API_KEY 后重启工作台。"
    else:
        with db.connect() as conn:
            claimed = conn.execute("""UPDATE calls SET status='recording' WHERE id=?
                AND mode IN ('mic','file','gateway') AND status IN ('active','interrupted') AND audio=0""", (call_id,)).rowcount
        if not claimed:
            message = "此通话正在其他窗口录音，或已有录音。"
    if message:
        await ws.send_json({"type": "error", "message": message})
        await ws.close(code=1008)
        return

    session = Session(ws, call_id, roles)
    ACTIVE[call_id] = session
    try:
        await session.run()
    except SpeechError as exc:
        message = str(exc)
    except Exception as exc:
        LOG.info("Speech bridge interrupted: %s", type(exc).__name__)
        message = "连接百炼实时语音服务时中断，请检查网络后重试。已接收的内容会保留。"
    finally:
        ACTIVE.pop(call_id, None)
        complete = session.ending and session.connected and not message
        with db.connect() as conn:
            conn.execute("UPDATE calls SET status=?,duration_ms=MAX(duration_ms,?),audio=?,peaks=? WHERE id=?",
                         ("complete" if complete else "interrupted", session.frames * 1000 // RATE,
                          int(session.frames > 0), json.dumps(wave_peaks(session.levels)), call_id))
    await session.notify({"type": "error", "message": message} if message else {"type": "done"})
    if session.connected:
        await ws.close()


def monitor(call_id):
    session = ACTIVE.get(call_id)
    if session is None:
        return None
    return {"ms": session.frames * 1000 // RATE, "peaks": wave_peaks(session.levels[-120:]),
            "partial": session.partial.copy(), "label": "话务转写中", "remote": True}
