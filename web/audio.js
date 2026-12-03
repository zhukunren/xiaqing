const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

async function decodeRecording(file) {
  if (!file?.size) throw new Error("请选择一段录音。");
  const decoder = new OfflineAudioContext(2, 1, 16000);
  try {
    return await decoder.decodeAudioData(await file.arrayBuffer());
  } catch {
    throw new Error("浏览器未能读取该音频，请选择 WAV、MP3 或浏览器支持的其他录音。");
  }
}

export async function localRecording(file) {
  const audio = await decodeRecording(file);
  if (audio.duration > 3600) throw new Error("本地导入支持一小时以内的录音。");
  const sources = Array.from({length: audio.numberOfChannels}, (_, i) => audio.getChannelData(i));
  const channels = sources.length === 2 ? 2 : 1;
  const dataSize = audio.length * channels * 2;
  const header = new DataView(new ArrayBuffer(44));
  const label = (offset, text) => [...text].forEach((c, i) => header.setUint8(offset + i, c.charCodeAt(0)));
  label(0, "RIFF"); header.setUint32(4, 36 + dataSize, true); label(8, "WAVE"); label(12, "fmt ");
  header.setUint32(16, 16, true); header.setUint16(20, 1, true); header.setUint16(22, channels, true);
  header.setUint32(24, audio.sampleRate, true); header.setUint32(28, audio.sampleRate * channels * 2, true);
  header.setUint16(32, channels * 2, true); header.setUint16(34, 16, true);
  label(36, "data"); header.setUint32(40, dataSize, true);
  const pcm = new Int16Array(audio.length * channels);
  for (let i = 0; i < audio.length; i++) {
    if (sources.length > 2) {
      let sum = 0;
      for (const source of sources) sum += source[i];
      pcm[i] = toInt16(sum / sources.length);
    } else {
      for (let c = 0; c < channels; c++) pcm[i * channels + c] = toInt16(sources[c][i]);
    }
  }
  return new Blob([header.buffer, pcm.buffer], {type: "audio/wav"});
}

export async function prepareAudio(mode, file, layout, deviceId) {
  if (mode === "file") {
    const audio = await decodeRecording(file);
    const stereo = layout.startsWith("customer-");
    if (stereo && audio.numberOfChannels < 2) throw new Error("这段录音只有一个声道，请选用单声道或混合通话。");
    const channels = Array.from({length: audio.numberOfChannels}, (_, i) => audio.getChannelData(i));
    let stopped = false;
    return {
      duration: audio.duration * 1000,
      async start(send, finish) {
        const start = performance.now();
        for (let pos = 0; pos < audio.length && !stopped; pos += 1600) {
          const frames = Math.min(1600, audio.length - pos);
          const block = new Int16Array(frames * (stereo ? 2 : 1));
          for (let i = 0; i < frames; i++) {
            if (stereo) {
              for (let c = 0; c < 2; c++) block[i * 2 + c] = toInt16(channels[c][pos + i]);
            } else {
              const mono = channels.reduce((sum, arr) => sum + arr[pos + i], 0) / channels.length;
              block[i] = toInt16(mono);
            }
          }
          send(block.buffer);
          await sleep(Math.max(1, start + (pos + frames) / 16 - performance.now()));
        }
        if (!stopped) finish();
      },
      async stop() { stopped = true; },
      release() { stopped = true; },
    };
  }
  if (!navigator.mediaDevices?.getUserMedia) throw new Error("请在 localhost 或 HTTPS 页面打开麦克风。");
  const capture = await navigator.mediaDevices.getUserMedia({audio: {
    channelCount: 1, echoCancellation: true, noiseSuppression: true,
    ...(deviceId ? {deviceId: {exact: deviceId}} : {}),
  }});
  let context, node, source, flushed;
  const release = () => {
    capture.getTracks().forEach(track => track.stop());
    source?.disconnect();
    node?.disconnect();
    if (context && context.state !== "closed") context.close().catch(() => {});
  };
  try {
    context = new AudioContext({sampleRate: 16000});
    await context.resume();
    await context.audioWorklet.addModule("/pcm-worklet.js");
    node = new AudioWorkletNode(context, "seat-capture", {numberOfOutputs: 1, outputChannelCount: [1]});
    source = context.createMediaStreamSource(capture);
  } catch (error) {
    release();
    throw error;
  }
  return {
    duration: 0,
    async start(send, finish) {
      node.port.onmessage = event => {
        if (event.data === "flushed") flushed?.();
        else send(event.data);
      };
      capture.getAudioTracks()[0].addEventListener("ended", finish, {once: true});
      source.connect(node);
      node.connect(context.destination);
    },
    async stop() {
      const drain = new Promise(resolve => { flushed = resolve; });
      node.port.postMessage("stop");
      await Promise.race([drain, sleep(350)]);
      release();
    },
    release,
  };
}

function toInt16(value) {
  return Math.round(Math.max(-1, Math.min(1, value)) * 32767);
}

export function openSpeech(callId, layout, input, events) {
  const uri = new URL("/api/calls/" + encodeURIComponent(callId) + "/stream", location.href);
  uri.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  uri.searchParams.set("layout", layout);
  const ws = new WebSocket(uri);
  let ending = false, settled = false, online = false;
  const handshake = setTimeout(() => abort("连接千问语音服务超时，请检查服务端网络。"), 38000);
  function abort(message) {
    if (settled) return;
    settled = true;
    clearTimeout(handshake);
    input.release();
    ws.close();
    events.closed(message);
  }
  async function finish() {
    if (ending || settled) return;
    ending = true;
    events.finishing();
    await input.stop();
    if (!online) { abort("已取消连接。"); return; }
    if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({type: "end"}));
  }
  function send(block) {
    if (ws.readyState !== WebSocket.OPEN || settled) return;
    if (ws.bufferedAmount > 1048576) { abort("音频上传积压，连接已中断。"); return; }
    ws.send(block);
    const samples = new Int16Array(block);
    let amplitude = 0;
    for (let i = 0; i < samples.length; i += 8) amplitude += Math.abs(samples[i]);
    events.level(Math.min(1, (amplitude / Math.max(1, samples.length / 8) / 6000) ** .7));
  }
  ws.onmessage = event => {
    const value = JSON.parse(event.data);
    if (value.type === "ready") {
      clearTimeout(handshake);
      online = true;
      events.ready();
      input.start(send, finish).catch(() => abort("音频输入中断，已接收的内容会保留。"));
    } else if (value.type === "done") abort(null);
    else if (value.type === "error") abort(value.message);
    else events.message(value);
  };
  ws.onerror = () => abort("无法连接语音服务，请检查 Python 后端并重试。");
  ws.onclose = () => abort("语音连接已断开，已接收的片段会保留。");
  return {finish};
}
