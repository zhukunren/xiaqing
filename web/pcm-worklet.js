class SeatCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new Int16Array(1600);
    this.used = 0;
    this.running = true;
    this.port.onmessage = () => {
      this.running = false;
      if (this.used) this.port.postMessage(this.buffer.slice(0, this.used).buffer);
      this.port.postMessage("flushed");
    };
  }
  process(inputs) {
    if (!this.running) return false;
    const channel = inputs[0]?.[0];
    if (!channel) return true;
    for (const sample of channel) {
      this.buffer[this.used++] = Math.round(Math.max(-1, Math.min(1, sample)) * 32767);
      if (this.used === this.buffer.length) {
        this.port.postMessage(this.buffer.buffer, [this.buffer.buffer]);
        this.buffer = new Int16Array(1600);
        this.used = 0;
      }
    }
    return true;
  }
}
registerProcessor("seat-capture", SeatCapture);
