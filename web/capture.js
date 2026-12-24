// Micro → PCM 16 bits à 16 kHz, par blocs de 1280 échantillons (80 ms).
class Capture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.pas = sampleRate / 16000;
    this.somme = 0; this.n = 0; this.reste = this.pas;
    this.bloc = new Int16Array(1280); this.i = 0;
  }
  process(entrees) {
    const canal = entrees[0]?.[0];
    if (!canal) return true;
    for (const x of canal) {
      this.somme += x; this.n += 1; this.reste -= 1;
      if (this.reste > 0) continue;
      this.reste += this.pas;
      const v = Math.max(-1, Math.min(1, this.somme / this.n));   // moyenne : anti-repliement simple
      this.somme = 0; this.n = 0;
      this.bloc[this.i++] = v * 32767;
      if (this.i === this.bloc.length) {
        this.port.postMessage(this.bloc.buffer, [this.bloc.buffer]);
        this.bloc = new Int16Array(1280); this.i = 0;
      }
    }
    return true;
  }
}
registerProcessor("capture", Capture);
