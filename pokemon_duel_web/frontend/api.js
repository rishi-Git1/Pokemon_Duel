const API = {
  async getTeam() {
    const res = await fetch("/api/team");
    if (!res.ok) {
      throw new Error(`Failed to load team library (${res.status}). Restart the server from pokemon_duel_web.`);
    }
    return res.json();
  },
  async assignSlot(slotIndex, templateId) {
    const res = await fetch(`/api/team/slot/${slotIndex}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ template_id: templateId }),
    });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  },
  async getBoard() {
    const res = await fetch("/api/board");
    return res.json();
  },
  async matchActive() {
    const res = await fetch("/api/match/active");
    if (!res.ok) {
      throw new Error(`Failed to load match state (${res.status}).`);
    }
    return res.json();
  },
  async startMatch() {
    const res = await fetch("/api/match/start", { method: "POST" });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    return res.json();
  },
  async validMoves(figureId) {
    const res = await fetch(`/api/match/valid-moves/${figureId}`);
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  },
  async moveFigure(figureId, destination) {
    const res = await fetch(`/api/match/move/${figureId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ destination }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    return res.json();
  },
  async battle(attackerId, defenderId) {
    const res = await fetch(`/api/match/battle/${attackerId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ defender_id: defenderId }),
    });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  },
  async skipBattle() {
    const res = await fetch("/api/match/skip-battle", { method: "POST" });
    return res.json();
  },
  async forfeit() {
    const res = await fetch("/api/match/forfeit", { method: "POST" });
    return res.json();
  },
};

export default API;
