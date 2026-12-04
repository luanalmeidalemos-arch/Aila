"use strict";

class AilaPcm16Processor extends AudioWorkletProcessor {
    constructor(options) {
        super();
        this.targetRate = options.processorOptions?.targetRate || 16000;
        this.ratio = sampleRate / this.targetRate;
        this.inputBuffer = new Float32Array(0);
        this.position = 0;
        this.output = new Int16Array(1280); // 80 ms em 16 kHz
        this.outputOffset = 0;
        this.enabled = false;
        this.port.onmessage = event => {
            const command = event.data?.type;
            if (command === "start") this.enabled = true;
            if (command === "pause") {
                this.enabled = false;
                this.inputBuffer = new Float32Array(0);
                this.position = 0;
                this.outputOffset = 0;
            }
        };
    }

    process(inputs, outputs) {
        for (const channel of outputs[0] || []) channel.fill(0);
        if (!this.enabled) return true;

        const channels = inputs[0];
        if (!channels?.length || !channels[0]?.length) return true;

        const length = channels[0].length;
        const mono = new Float32Array(length);
        for (const channel of channels) {
            for (let i = 0; i < length; i += 1) mono[i] += channel[i] / channels.length;
        }

        const combined = new Float32Array(this.inputBuffer.length + mono.length);
        combined.set(this.inputBuffer);
        combined.set(mono, this.inputBuffer.length);
        this.inputBuffer = combined;

        while (this.position + 1 < this.inputBuffer.length) {
            const base = Math.floor(this.position);
            const fraction = this.position - base;
            const sample = this.inputBuffer[base] * (1 - fraction)
                + this.inputBuffer[base + 1] * fraction;
            const clipped = Math.max(-1, Math.min(1, sample));
            this.output[this.outputOffset] = clipped < 0
                ? Math.round(clipped * 32768)
                : Math.round(clipped * 32767);
            this.outputOffset += 1;
            this.position += this.ratio;

            if (this.outputOffset === this.output.length) {
                const buffer = this.output.buffer;
                this.port.postMessage({ type: "pcm", buffer }, [buffer]);
                this.output = new Int16Array(1280);
                this.outputOffset = 0;
            }
        }

        const consumed = Math.floor(this.position);
        if (consumed > 0) {
            this.inputBuffer = this.inputBuffer.slice(consumed);
            this.position -= consumed;
        }
        return true;
    }
}

registerProcessor("aila-pcm16", AilaPcm16Processor);
