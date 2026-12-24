// Micro et haut-parleur. La lecture s'arrête net quand on coupe la parole à Jarvis.
export class Audio16 {
  constructor(surBloc) {
    this.surBloc = surBloc;
    this.sources = new Set();
    this.fin = 0;
  }

  async ouvrir() {
    if (this.flux) return;
    const flux = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    const ctx = new AudioContext();
    await ctx.audioWorklet.addModule("/capture.js");
    await ctx.resume();
    const noeud = new AudioWorkletNode(ctx, "capture");
    noeud.port.onmessage = (e) => this.surBloc(new Int16Array(e.data));
    ctx.createMediaStreamSource(flux).connect(noeud);
    this.sortie = ctx.createAnalyser();
    this.sortie.fftSize = 256;
    this.sortie.connect(ctx.destination);
    this.flux = flux;
    this.ctx = ctx;
    this.noeud = noeud;
  }

  fermer() {
    this.couper();
    this.flux?.getTracks().forEach((p) => p.stop());
    this.ctx?.close();
    this.flux = this.ctx = this.noeud = this.sortie = null;
  }

  jouer(base64) {
    if (!this.ctx) return;
    const octets = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
    const pcm = new Int16Array(octets.buffer, 0, octets.length >> 1);
    if (!pcm.length) return;
    const tampon = this.ctx.createBuffer(1, pcm.length, 24000);
    const canal = tampon.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) canal[i] = pcm[i] / 32768;
    const s = this.ctx.createBufferSource();
    s.buffer = tampon;
    s.connect(this.sortie);
    this.fin = Math.max(this.fin, this.ctx.currentTime + 0.03);
    s.start(this.fin);
    this.fin += tampon.duration;
    this.sources.add(s);
    s.onended = () => this.sources.delete(s);
  }

  couper() {
    for (const s of this.sources) s.stop();
    this.sources.clear();
    this.fin = 0;
  }

  get parle() { return this.sources.size > 0; }

  niveauSortie() {
    if (!this.sortie || !this.parle) return 0;
    const d = new Uint8Array(this.sortie.fftSize);
    this.sortie.getByteTimeDomainData(d);
    return Math.min(1, Math.sqrt(d.reduce((s, v) => s + (v - 128) ** 2, 0) / d.length) / 40);
  }

  bip() {
    if (!this.ctx) return;
    const o = this.ctx.createOscillator(), g = this.ctx.createGain(), t = this.ctx.currentTime;
    o.frequency.setValueAtTime(660, t);
    o.frequency.exponentialRampToValueAtTime(990, t + 0.12);
    g.gain.setValueAtTime(0.12, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + 0.18);
    o.connect(g).connect(this.ctx.destination);
    o.start(t);
    o.stop(t + 0.2);
  }
}
