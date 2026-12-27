// Micro et haut-parleur. La lecture s'arrête net quand on coupe la parole à Jarvis.
import { Garde, niveauDe } from "./garde.js";

const PAS = 1920;            // 80 ms de sa voix

export class Audio16 {
  constructor(surBloc) {
    this.surBloc = surBloc;
    this.sources = new Set();
    this.fin = 0;
    this.garde = new Garde();
  }

  // Haut-parleur seul. Le contexte est gardé : après un premier geste, une annonce peut parler.
  async preparer() {
    if (!this.ctx) {
      const ctx = new AudioContext();
      await ctx.audioWorklet.addModule("/capture.js");
      this.sortie = ctx.createAnalyser();
      this.sortie.fftSize = 256;
      this.sortie.connect(ctx.destination);
      this.ctx = ctx;
      ctx.addEventListener("statechange", () => this.reprendre());
    }
    // cadre ouvert depuis CCS : sans geste dans cette page, le navigateur peut ne jamais répondre
    await Promise.race([this.ctx.resume(), new Promise((f) => setTimeout(f, 2000))]);
    if (this.ctx.state !== "running") throw new Error("Touche le cercle : le navigateur attend un geste pour le son.");
  }

  async ouvrir() {
    if (this.flux) return;
    const flux = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    try { await this.preparer(); } catch (e) { flux.getTracks().forEach((p) => p.stop()); throw e; }
    this.noeud = new AudioWorkletNode(this.ctx, "capture");
    this.noeud.port.onmessage = (e) => this.surBloc(new Int16Array(e.data));
    this.source = this.ctx.createMediaStreamSource(flux);
    this.source.connect(this.noeud);
    this.flux = flux;
    flux.getAudioTracks()[0].onended = () => { if (this.flux === flux) { this.fermer(); this.surPerte?.(); } };
  }

  fermer() {
    this.couper();
    if (!this.flux) return;
    this.flux.getTracks().forEach((p) => p.stop());
    this.source.disconnect();
    this.noeud.port.onmessage = null;
    this.ctx.suspend();
    this.flux = this.source = this.noeud = null;
  }

  // Le navigateur a pu suspendre le son (appel, autre onglet) sans fermer le micro.
  reprendre() { if (this.flux && this.ctx.state !== "running") this.ctx.resume().catch(() => {}); }

  get debloque() { return Boolean(this.ctx); }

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
    for (let i = 0; i < pcm.length; i += PAS) {
      const m = pcm.subarray(i, i + PAS), t = this.fin + i / 24000;
      this.garde.sortie(niveauDe(m), t, t + m.length / 24000);
    }
    this.fin += tampon.duration;
    this.sources.add(s);
    s.onended = () => this.sources.delete(s);
  }

  couper() {
    for (const s of this.sources) s.stop();
    this.sources.clear();
    if (this.ctx) this.garde.couper(this.ctx.currentTime);
    this.fin = 0;
  }

  // Ce que le micro peut transmettre : jamais la voix de Jarvis lui-même.
  sansEcho(pcm) { return this.garde.filtrer(pcm, this.ctx.currentTime); }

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
