// « Hey Jarvis » reconnu dans le navigateur (openWakeWord) : rien ne part tant qu'il n'est pas dit.
import * as ort from "/vendor/ort.wasm.min.mjs";

ort.env.wasm.wasmPaths = "/vendor/";
ort.env.wasm.numThreads = 1;

export class Eveil {
  constructor(surEveil, seuil = 0.5) {
    this.surEveil = surEveil;
    this.seuil = seuil;
    this.file = Promise.resolve();
    this.retard = 0;
    this.vider();
  }

  vider() {
    this.brut = new Float32Array(1760);                        // bloc + 3 trames de recouvrement
    this.trames = Array.from({ length: 76 }, () => new Float32Array(32).fill(1));
    this.empreintes = [];
    this.meilleur = 0;
  }

  async charger() {
    this.modeles ??= Promise.all(["melspectrogram", "embedding_model", "hey_jarvis_v0.1"]
      .map((n) => ort.InferenceSession.create(`/vendor/${n}.onnx`)));
    [this.mel, this.emb, this.mot] = await this.modeles;
  }

  ajouter(bloc) {
    if (this.retard > 5) return;                               // appareil trop lent : on saute
    this.retard += 1;
    this.file = this.file.then(() => this.traiter(bloc))
      .catch((e) => console.error("éveil", e)).finally(() => { this.retard -= 1; });
  }

  async traiter(bloc) {
    if (!this.mot) return;
    this.brut.copyWithin(0, bloc.length);
    this.brut.set(bloc, this.brut.length - bloc.length);       // échelle int16, comme à l'entraînement
    const [s] = Object.values(await this.mel.run({ [this.mel.inputNames[0]]: new ort.Tensor("float32", this.brut.slice(), [1, this.brut.length]) }));
    for (let i = 0; i < s.data.length; i += 32) this.trames.push(Float32Array.from(s.data.subarray(i, i + 32), (v) => v / 10 + 2));
    this.trames.splice(0, this.trames.length - 76);
    const entree = new Float32Array(76 * 32);
    this.trames.forEach((t, i) => entree.set(t, i * 32));
    const [e] = Object.values(await this.emb.run({ [this.emb.inputNames[0]]: new ort.Tensor("float32", entree, [1, 76, 32, 1]) }));
    this.empreintes.push(Float32Array.from(e.data));
    if (this.empreintes.length < 16) return;
    this.empreintes.splice(0, this.empreintes.length - 16);
    const fenetre = new Float32Array(16 * 96);
    this.empreintes.forEach((v, i) => fenetre.set(v, i * 96));
    const [r] = Object.values(await this.mot.run({ [this.mot.inputNames[0]]: new ort.Tensor("float32", fenetre, [1, 16, 96]) }));
    this.meilleur = Math.max(this.meilleur, r.data[0]);
    if (r.data[0] >= this.seuil) {
      this.vider();
      this.surEveil();
    }
  }
}
