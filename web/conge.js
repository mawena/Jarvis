// « Merci », « arrête de m'écouter » : la conversation est finie. Toute la phrase doit le dire : « merci de lancer les
// tests » est une demande. Même règle dans l'appli Android de CCS (`Jarvis.conge`).
const AVANT = "(?:(?:ok|okay|non|oui|bon|bien|super|parfait|genial|d accord|tres bien|voila|c est (?:bon|tout|parfait)|ca (?:ira|suffit)) )*";
const APRES = "(?: (?:beaucoup|bien|a toi|infiniment|pour tout|ca (?:ira|suffit)|c est (?:tout|bon|parfait)|au revoir|a (?:plus tard|demain|bientot)|bonne (?:nuit|soiree|journee)))*";
const FINS = ["merci", "au revoir", "bonne (?:nuit|soiree|journee)", "tais toi", "(?:remets toi|mets toi|retourne|passe|repasse) en veille",
  "(?:tu peux |peux tu )?(?:arrete|arreter|cesse|cesser) (?:de |d )?(?:m )?(?:ecouter|ecoute|l ecoute)", "(?:ne )?(?:m |n )?ecoute plus", "ne m ecoute plus"];
const CONGE = new RegExp(`^${AVANT}(?:${FINS.join("|")})(?: maintenant)?${APRES}$`);

export function conge(phrase) {
  const p = phrase.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z]+/g, " ").replace(/\bjarvis\b/g, " ");
  return CONGE.test(p.replace(/\s+/g, " ").trim());
}
