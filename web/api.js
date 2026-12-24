export async function api(chemin, corps = {}) {
  const r = await fetch(chemin, {
    method: "POST", redirect: "manual",
    headers: { "Content-Type": "application/json", "X-Jarvis": "1" },
    body: JSON.stringify(corps),
  });
  if (r.type === "opaqueredirect" || r.status === 401) throw new Error("Session expirée : recharge la page.");
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.erreur || `Erreur du serveur (${r.status}).`);
  return d;
}
