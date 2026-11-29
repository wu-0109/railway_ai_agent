class OrangeMicProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.samples = new Float32Array(2048);
    this.used = 0;
    this.energy = 0;
  }

  process(inputs) {
    const channel = inputs[0]?.[0];
    if (!channel) return true;
    for (const value of channel) {
      this.samples[this.used++] = value;
      this.energy += value * value;
      if (this.used === this.samples.length) {
        const level = Math.sqrt(this.energy / this.used);
        this.port.postMessage({samples: this.samples, level}, [this.samples.buffer]);
        this.samples = new Float32Array(2048);
        this.used = 0;
        this.energy = 0;
      }
    }
    return true;
  }
}

registerProcessor("orange-mic", OrangeMicProcessor);