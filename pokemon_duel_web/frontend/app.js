import API from "./api.js";
import { initMatchView, refreshMatch } from "./match.js";
import { navigate, onRouteChange, parseRoute, setActiveNav } from "./router.js";

const app = document.getElementById("app");
let teamCache = null;
let selectedPokemon = null;
let matchActive = false;

function showError(err) {
  console.error(err);
  app.innerHTML = `
    <section class="view">
      <header class="view-header">
        <h1>Something went wrong</h1>
        <p class="muted">${err?.message || err}</p>
      </header>
      <p>Make sure the server was started from <code>pokemon_duel_web</code>:</p>
      <pre class="code-block">cd pokemon_duel_web
.venv\\Scripts\\uvicorn backend.main:app --reload</pre>
      <button type="button" class="btn primary" id="retry-boot">Retry</button>
    </section>
  `;
  document.getElementById("retry-boot")?.addEventListener("click", () => boot());
}

async function boot() {
  try {
    await refreshMatchState();
    const route = parseRoute();
    setActiveNav(route);
    if (route === "/play" && !matchActive) {
      navigate("/");
      return;
    }
    if (route === "/") await renderHub();
    else if (route === "/deck") await renderDeck();
    else if (route === "/play") await initMatchView();
  } catch (err) {
    showError(err);
  }
}

onRouteChange((route) => {
  boot();
});

async function loadTeam() {
  teamCache = await API.getTeam();
  return teamCache;
}

async function refreshMatchState() {
  const data = await API.matchActive();
  matchActive = data.active;
  const navPlay = document.getElementById("nav-play");
  if (navPlay) navPlay.classList.toggle("disabled", !matchActive);
  return data;
}

async function renderHub() {
  const [team, matchData] = await Promise.all([loadTeam(), refreshMatchState()]);
  const deck = team.active_deck.filter(Boolean);

  app.innerHTML = `
    <section class="view hub">
      <header class="view-header">
        <h1>Sandbox Hub</h1>
        <p>All figures unlocked. Build your deck and spar against the local AI.</p>
      </header>
      <div class="hub-grid">
        <div class="panel">
          <h2>Active Team (${deck.length}/6)</h2>
          <div class="team-row">
            ${deck.length ? deck.map(cardHtml).join("") : '<p class="muted">No figures assigned — visit Deck Builder.</p>'}
          </div>
          <button class="btn primary" id="launch-match" ${deck.length < 6 ? "disabled" : ""}>
            Launch Sandbox Match
          </button>
          ${matchActive ? '<p class="hint">Match in progress — <a href="#/play">resume</a></p>' : ""}
        </div>
        <div class="panel stats-panel">
          <h2>Quick Stats</h2>
          <ul class="stat-list">
            <li><span>Library size</span><strong>${team.library.length}</strong></li>
            <li><span>3 MP Runners</span><strong>${team.library.filter((p) => p.mp === 3).length}</strong></li>
            <li><span>2 MP Fighters</span><strong>${team.library.filter((p) => p.mp === 2).length}</strong></li>
            <li><span>1 MP Anchors</span><strong>${team.library.filter((p) => p.mp === 1).length}</strong></li>
          </ul>
        </div>
      </div>
    </section>
  `;

  document.getElementById("launch-match")?.addEventListener("click", async () => {
    try {
      await API.startMatch();
      matchActive = true;
      navigate("/play");
    } catch (err) {
      alert(err.message);
    }
  });
}

async function renderDeck() {
  const team = await loadTeam();
  app.innerHTML = `
    <section class="view deck">
      <header class="view-header">
        <h1>Deck Builder</h1>
        <p>Select a figure to inspect its wheel, then assign it to a slot.</p>
      </header>
      <div class="deck-layout">
        <div class="panel">
          <h2>Active Slots</h2>
          <div class="slot-grid">
            ${team.active_deck.map((fig, i) => slotHtml(fig, i)).join("")}
          </div>
        </div>
        <div class="panel library-panel">
          <h2>Library</h2>
          <div class="library-grid">
            ${team.library.map((p) => libraryCardHtml(p)).join("")}
          </div>
        </div>
        <div class="panel detail-panel" id="detail-panel">
          ${selectedPokemon ? detailHtml(selectedPokemon) : '<p class="muted">Click a Pokémon to inspect.</p>'}
        </div>
      </div>
    </section>
  `;

  app.querySelectorAll(".library-card").forEach((el) => {
    el.addEventListener("click", () => {
      const id = Number(el.dataset.id);
      selectedPokemon = team.library.find((p) => p.id === id);
      document.getElementById("detail-panel").innerHTML = detailHtml(selectedPokemon);
      bindAssignButtons();
    });
  });

  bindAssignButtons();
}

function bindAssignButtons() {
  document.querySelectorAll("[data-assign-slot]").forEach((btn) => {
    btn.onclick = async () => {
      if (!selectedPokemon) return;
      const slot = Number(btn.dataset.assignSlot);
      await API.assignSlot(slot, selectedPokemon.id);
      await renderDeck();
    };
  });
}

function cardHtml(p) {
  return `
    <article class="figure-card">
      <img src="${p.sprite_url}" alt="${p.name}" loading="lazy" />
      <div>
        <strong>${p.name}</strong>
        <span class="badge mp">${p.mp} MP</span>
        <p class="tiny">${p.category}</p>
      </div>
    </article>
  `;
}

function slotHtml(fig, index) {
  if (!fig) {
    return `<div class="slot empty"><span>Slot ${index + 1}</span></div>`;
  }
  return `
    <div class="slot filled">
      <img src="${fig.sprite_url}" alt="${fig.name}" />
      <span>${fig.name}</span>
      <small>${fig.mp} MP</small>
    </div>
  `;
}

function libraryCardHtml(p) {
  return `
    <button type="button" class="library-card" data-id="${p.id}">
      <img src="${p.sprite_url}" alt="${p.name}" loading="lazy" />
      <span>${p.name}</span>
      <small>${p.rarity} · ${p.mp} MP</small>
    </button>
  `;
}

function detailHtml(p) {
  const total = p.wheel_allocation.reduce((s, w) => s + w.size, 0);
  return `
    <h2>${p.name}</h2>
    <img class="detail-art" src="${p.sprite_url}" alt="${p.name}" />
    <p><span class="badge">${p.category}</span> <span class="badge mp">${p.mp} MP</span></p>
    <p><strong>${p.ability.name}</strong> — ${p.ability.description}</p>
    <h3>Battle Wheel (${total}/96)</h3>
    <div class="wheel-breakdown">
      ${p.wheel_allocation.map(wheelSliceHtml).join("")}
    </div>
    <div class="assign-row">
      ${[0, 1, 2, 3, 4, 5].map((i) => `<button type="button" class="btn small" data-assign-slot="${i}">Slot ${i + 1}</button>`).join("")}
    </div>
  `;
}

function wheelSliceHtml(slice) {
  const pct = ((slice.size / 96) * 100).toFixed(1);
  const colorClass = slice.color.toLowerCase();
  const extra = slice.stars ? ` · ${slice.stars}★` : slice.value ? ` · ${slice.value} dmg` : "";
  return `
    <div class="wheel-slice ${colorClass}">
      <span>${slice.name} (${slice.color})</span>
      <span>${slice.size} slots (${pct}%)${extra}</span>
    </div>
  `;
}

export { refreshMatch, refreshMatchState };
