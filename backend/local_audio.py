import tempfile
import wave
from array import array
from pathlib import Path

from . import database as db
from .speech import RATE, wave_peaks


def import_recording(source, name, phone):
    """Accept the browser's normalized PCM and publish the call only after the WAV is complete."""
    with tempfile.NamedTemporaryFile(dir=db.AUDIO, suffix=".part", delete=False) as temp:
        path = Path(temp.name)
    try:
        try:
            with wave.open(source, "rb") as reader:
                channels, width, rate, frames = reader.getparams()[:4]
                if (channels not in (1, 2) or width != 2 or rate != RATE or
                        reader.getcomptype() != "NONE" or not 0 < frames <= 3600 * RATE):
                    raise ValueError("请选择一小时以内的录音，由工作台转换为 16 kHz PCM。")
                with wave.open(str(path), "wb") as writer:
                    writer.setparams((channels, width, rate, 0, "NONE", ""))
                    levels, remaining = [], frames
                    while remaining:
                        count = min(RATE // 10, remaining)
                        chunk = reader.readframes(count)
                        if len(chunk) != count * channels * width:
                            raise ValueError("录音文件不完整，请重新选择原文件。")
                        writer.writeframesraw(chunk)
                        window = array("h", chunk)[::8]
                        levels.append((sum(x * x for x in window) / len(window)) ** .5)
                        remaining -= count
        except (wave.Error, EOFError) as error:
            raise ValueError("无法读取这段录音，请重新选择音频文件。") from error
        return db.new_call(name, phone, "local", (path, max(1, round(frames * 1000 / rate)), wave_peaks(levels)))
    finally:
        path.unlink(missing_ok=True)
