// Jarvis ne doit pas s'entendre parler. L'annulation d'écho de l'appareil laisse passer des restes, voire tout. Pendant qu'il
// parle, et juste après, le micro n'est transmis que si le son dépasse nettement l'écho attendu : on peut lui couper la parole.
// L'écho attendu (part de sa voix qui revient dans le micro) s'apprend sur l'appareil. Même règle : GardeEcho.kt dans CCS.
export const TRAINE = 0.7;         // s : retard du haut-parleur (Bluetooth compris) et résonance de la pièce
const MARGE = 4;                   // 12 dB au-dessus de l'écho attendu
const PLANCHER = 700;              // au casque l'écho est nul : un souffle ne suffit pas
const BLOCS = 3;                   // 240 ms de suite
const APPRENTISSAGE = 12;          // blocs entendus avant de croire ce qu'on a appris

export const niveauDe = (pcm) => { let s = 0; for (const v of pcm) s += v * v; return Math.sqrt(s / (pcm.length || 1)); };

export class Garde {
  constructor() { this.part = 0; this.appris = 0; this.vider(); }

  vider() { this.dehors = []; this.suite = 0; this.ouverte = false; this.retenus = []; }

  // Voix de Jarvis qui sera jouée de `debut` à `fin` (secondes, même horloge que `filtrer`).
  sortie(niveau, debut, fin) { this.dehors.push({ niveau, debut, fin }); }

  // Voix coupée : ce qui n'a pas été joué ne reviendra pas.
  couper(t) {
    this.dehors = this.dehors.filter((d) => d.debut <= t);
    for (const d of this.dehors) d.fin = Math.min(d.fin, t);
  }

  // Blocs à transmettre pour ce bloc du micro : lui-même, du silence, ou lui et le début retenu.
  filtrer(bloc, t) {
    this.dehors = this.dehors.filter((d) => d.fin + TRAINE > t);
    let fort = 0;
    for (const d of this.dehors) if (d.debut <= t) fort = Math.max(fort, d.niveau);
    if (!this.dehors.some((d) => d.debut <= t)) { this.suite = 0; this.ouverte = false; this.retenus = []; return [bloc]; }
    const niveau = niveauDe(bloc);
    const attendu = Math.max(PLANCHER, this.part * fort * MARGE);
    const sur = this.appris >= APPRENTISSAGE;
    this.suite = sur && niveau > attendu ? this.suite + 1 : 0;
    if (fort > 200) {
      const r = niveau / fort;
      // après l'apprentissage, la part monte lentement : une phrase dite pendant la sienne ne la fausse pas
      this.part = sur ? Math.max(this.part * 0.99, Math.min(r, this.part * 1.02 + 1e-4)) : Math.max(this.part, r);
      this.appris += 1;
    }
    if (this.ouverte) return [bloc];
    if (this.suite >= BLOCS) {
      this.ouverte = true;
      const debut = this.retenus;
      this.retenus = [];
      return [...debut, bloc];
    }
    this.retenus = [...this.retenus, bloc].slice(-BLOCS - 1);
    return [new Int16Array(bloc.length)];
  }
}
