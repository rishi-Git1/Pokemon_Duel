import API from "./api.js";
import { navigate } from "./router.js";

const WHEEL_COLORS = {
  red: "#ef4444",
  white: "#e2e8f0",
  purple: "#a855f7",
  gold: "#eab308",
  blue: "#3b82f6",
};

let board = null;
let match = null;
let selectedFigureId = null;
let reachable = {};
let canvas, ctx;
let scaleX = 1;
let scaleY = 1;

export async function initMatchView() {
  const active = await API.matchActive();
  if (!active.active) {
    navigate("/");
    return;
  }
  match = active.match;
  board = await API.getBoard();

  const app = document.getElementById("app");
  app.innerHTML = `
    <section class="view play">
      <header class="match-header">
        <div>
          <h1>Sandbox Match</h1>
          <p id="turn-info">Turn ${match.turn_number} · ${match.phase.replace(/_/g, " ")}</p>
        </div>
        <div class="match-actions">
          <button type="button" class="btn" id="btn-skip">Skip Battle</button>
          <button type="button" class="btn danger" id="btn-forfeit">Forfeit</button>
        </div>
      </header>
      <div class="play-layout">
        <aside class="bench bench-opponent">
          <h3>AI Bench / P.C.</h3>
          <div id="red-bench"></div>
          <div class="pc-box"><span>P.C.</span><div id="red-pc"></div></div>
        </aside>
        <div class="board-wrap">
          <canvas id="board" width="800" height="520"></canvas>
          <p id="status-line" class="status-line">${match.last_action || "Select a blue figure to move."}</p>
        </div>
        <aside class="bench bench-player">
          <h3>Your Bench / P.C.</h3>
          <div id="blue-bench"></div>
          <div class="pc-box"><span>P.C.</span><div id="blue-pc"></div></div>
        </aside>
      </div>
      <div id="battle-bar" class="battle-bar hidden">
        <p>Adjacent enemy — initiate battle?</p>
        <div id="battle-targets"></div>
      </div>
    </section>
  `;

  canvas = document.getElementById("board");
  ctx = canvas.getContext("2d");
  scaleX = canvas.width / 100;
  scaleY = canvas.height / 100;

  canvas.addEventListener("click", onBoardClick);
  document.getElementById("btn-skip").onclick = async () => {
    const res = await API.skipBattle();
    await applyMatchUpdate(res.match);
  };
  document.getElementById("btn-forfeit").onclick = async () => {
    if (confirm("Forfeit match?")) {
      await API.forfeit();
      navigate("/");
    }
  };

  renderAll();
  if (match.last_battle) showBattleModal(match.last_battle);
}

export async function refreshMatch() {
  const data = await API.matchActive();
  if (data.active) {
    match = data.match;
    renderAll();
  }
}

function renderAll() {
  if (!match) return;
  document.getElementById("turn-info").textContent =
    `Turn ${match.turn_number} · ${match.active_side === "blue" ? "Your turn" : "AI turn"} · ${match.phase.replace(/_/g, " ")}`;
  document.getElementById("status-line").textContent = match.last_action || "Select a blue figure.";
  renderBench("blue-bench", "blue");
  renderBench("red-bench", "red");
  renderPc("blue-pc", match.pc_boxes.blue);
  renderPc("red-pc", match.pc_boxes.red);
  renderBattleBar();
  drawBoard();
}

function renderBench(containerId, side) {
  const el = document.getElementById(containerId);
  const figs = match.figures.filter((f) => f.side === side && !f.in_pc);
  el.innerHTML = figs.map((f) => figureChip(f, side === "blue")).join("");
  el.querySelectorAll("[data-figure-id]").forEach((chip) => {
    chip.addEventListener("click", () => selectFigure(Number(chip.dataset.figureId)));
  });
}

function renderPc(containerId, ids) {
  const el = document.getElementById(containerId);
  el.innerHTML = ids
    .map((id) => {
      const f = match.figures.find((fig) => fig.id === id);
      return f ? `<div class="pc-chip">${f.name}</div>` : "";
    })
    .join("");
}

function figureChip(f, selectable) {
  const sel = selectedFigureId === f.id ? "selected" : "";
  const onField = f.node ? "on-field" : "";
  const disabled =
    !selectable || match.active_side !== "blue" || match.phase === "game_over" ? "disabled" : "";
  return `
    <button type="button" class="figure-chip ${sel} ${onField} ${disabled}" data-figure-id="${f.id}" ${disabled ? "disabled" : ""}>
      <img src="${f.sprite_url}" alt="${f.name}" />
      <span>${f.name}${f.node ? " · field" : ""}</span>
      <small>${f.mp} MP</small>
    </button>
  `;
}

async function selectFigure(id) {
  if (match.active_side !== "blue" || match.phase === "game_over") return;
  selectedFigureId = id;
  const data = await API.validMoves(id);
  reachable = data.reachable;
  renderAll();
}

function renderBattleBar() {
  const bar = document.getElementById("battle-bar");
  if (!bar) return;
  const show = match.phase === "optional_battle" && match.adjacent_enemies?.length;
  bar.classList.toggle("hidden", !show);
  if (!show) return;
  const targets = document.getElementById("battle-targets");
  targets.innerHTML = match.adjacent_enemies
    .map((defId) => {
      const def = match.figures.find((f) => f.id === defId);
      return `<button type="button" class="btn primary" data-def="${defId}">Battle ${def?.name}</button>`;
    })
    .join("");
  targets.querySelectorAll("[data-def]").forEach((btn) => {
    btn.onclick = async () => {
      const res = await API.battle(selectedFigureId, Number(btn.dataset.def));
      await applyMatchUpdate(res.match, true);
    };
  });
}

async function onBoardClick(event) {
  if (match.active_side !== "blue") return;
  const rect = canvas.getBoundingClientRect();
  const x = ((event.clientX - rect.left) / rect.width) * canvas.width;
  const y = ((event.clientY - rect.top) / rect.height) * canvas.height;

  for (const fig of match.figures) {
    if (fig.side !== "blue" || !fig.node || fig.in_pc) continue;
    const node = board.nodes.find((n) => n.id === fig.node);
    const nx = node.x * scaleX;
    const ny = node.y * scaleY;
    if (Math.hypot(nx - x, ny - y) < 18) {
      await selectFigure(fig.id);
      return;
    }
  }

  if (!selectedFigureId) return;
  const rect = canvas.getBoundingClientRect();
  const x = ((event.clientX - rect.left) / rect.width) * canvas.width;
  const y = ((event.clientY - rect.top) / rect.height) * canvas.height;

  let closest = null;
  let best = Infinity;
  for (const node of board.nodes) {
    const nx = node.x * scaleX;
    const ny = node.y * scaleY;
    const d = Math.hypot(nx - x, ny - y);
    if (d < best && d < 24) {
      best = d;
      closest = node.id;
    }
  }
  if (!closest || !(closest in reachable)) return;

  try {
    const res = await API.moveFigure(selectedFigureId, closest);
    reachable = {};
    await applyMatchUpdate(res.match, res.match.phase === "optional_battle");
  } catch (err) {
    alert(err.message);
  }
}

async function applyMatchUpdate(newMatch, showBattle = false) {
  match = newMatch;
  selectedFigureId = null;
  reachable = {};
  renderAll();
  if (showBattle && match.last_battle) {
    await animateBattle(match.last_battle);
  }
  if (match.winner) {
    const won = match.winner === "blue";
    setTimeout(() => {
      alert(won ? "You win!" : "AI wins! " + (match.win_reason || ""));
      navigate("/");
    }, 400);
  }
  if (match.active_side === "red" && match.phase !== "game_over") {
    setTimeout(async () => {
      const data = await API.matchActive();
      if (data.active) await applyMatchUpdate(data.match, !!data.match.last_battle);
    }, 300);
  }
}

function drawBoard() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#1e293b";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  for (const [from, neighbors] of Object.entries(board.adjacency)) {
    const a = board.nodes.find((n) => n.id === from);
    if (!a) continue;
    for (const toId of neighbors) {
      if (from > toId) continue;
      const b = board.nodes.find((n) => n.id === toId);
      ctx.strokeStyle = "#475569";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(a.x * scaleX, a.y * scaleY);
      ctx.lineTo(b.x * scaleX, b.y * scaleY);
      ctx.stroke();
    }
  }

  for (const node of board.nodes) {
    const x = node.x * scaleX;
    const y = node.y * scaleY;
    const isReachable = node.id in reachable;

    if (isReachable) {
      ctx.fillStyle = "rgba(250, 204, 21, 0.35)";
      ctx.beginPath();
      ctx.arc(x, y, 16, 0, Math.PI * 2);
      ctx.fill();
    }

    if (node.kind === "goal") {
      ctx.fillStyle = node.goal_owner === "blue" ? "#2563eb" : "#ea580c";
      ctx.beginPath();
      ctx.arc(x, y, 12, 0, Math.PI * 2);
      ctx.fill();
    } else if (node.kind === "entry") {
      ctx.fillStyle = "#facc15";
      ctx.beginPath();
      ctx.arc(x, y, 10, 0, Math.PI * 2);
      ctx.fill();
    } else {
      ctx.fillStyle = "#cbd5e1";
      ctx.beginPath();
      ctx.arc(x, y, 7, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  for (const fig of match.figures) {
    if (!fig.node || fig.in_pc) continue;
    const node = board.nodes.find((n) => n.id === fig.node);
    if (!node) continue;
    const x = node.x * scaleX;
    const y = node.y * scaleY;
    ctx.fillStyle = fig.side === "blue" ? "#1d4ed8" : "#b91c1c";
    ctx.beginPath();
    ctx.arc(x, y, 14, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.font = "10px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(fig.name.slice(0, 3), x, y + 3);
  }
}

function showBattleModal(outcome) {
  const modal = document.getElementById("battle-modal");
  document.getElementById("battle-outcome").textContent = formatOutcome(outcome);
  document.getElementById("attacker-result").textContent = `${outcome.attacker_segment.name} (${outcome.attacker_segment.color})`;
  document.getElementById("defender-result").textContent = `${outcome.defender_segment.name} (${outcome.defender_segment.color})`;
  modal.showModal();
}

async function animateBattle(outcome) {
  const modal = document.getElementById("battle-modal");
  const attackerCanvas = document.getElementById("wheel-attacker");
  const defenderCanvas = document.getElementById("wheel-defender");
  modal.showModal();

  await spinWheelAnimation(attackerCanvas, outcome.attacker_roll);
  await spinWheelAnimation(defenderCanvas, outcome.defender_roll);

  document.getElementById("attacker-result").textContent =
    `${outcome.attacker_segment.name} (${outcome.attacker_segment.color})`;
  document.getElementById("defender-result").textContent =
    `${outcome.defender_segment.name} (${outcome.defender_segment.color})`;
  document.getElementById("battle-outcome").textContent = formatOutcome(outcome);

  document.getElementById("battle-close").onclick = () => modal.close();
}

function spinWheelAnimation(canvasEl, finalRoll) {
  return new Promise((resolve) => {
    const c = canvasEl.getContext("2d");
    let frame = 0;
    const id = setInterval(() => {
      drawWheel(c, canvasEl.width, (finalRoll + frame * 7) % 96);
      frame += 1;
      if (frame > 24) {
        clearInterval(id);
        drawWheel(c, canvasEl.width, finalRoll);
        resolve();
      }
    }, 60);
  });
}

function drawWheel(ctx, size, highlightIndex) {
  const segments = 96;
  const cx = size / 2;
  const cy = size / 2;
  const r = size / 2 - 4;
  ctx.clearRect(0, 0, size, size);
  const palette = ["#ef4444", "#e2e8f0", "#a855f7", "#eab308", "#3b82f6"];
  for (let i = 0; i < segments; i += 8) {
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.arc(cx, cy, r, (i / segments) * Math.PI * 2, ((i + 8) / segments) * Math.PI * 2);
    ctx.closePath();
    ctx.fillStyle = palette[Math.floor(i / 24) % palette.length];
    ctx.fill();
  }
  const angle = (highlightIndex / segments) * Math.PI * 2;
  ctx.strokeStyle = "#fff";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(cx, cy);
  ctx.lineTo(cx + Math.cos(angle) * r, cy + Math.sin(angle) * r);
  ctx.stroke();
}

function formatOutcome(outcome) {
  if (outcome.result === "cancel") return "Blue segment — battle cancelled.";
  if (outcome.result === "draw") return "Draw — no knockout.";
  if (outcome.result === "attacker_win") return "Your attack wins!";
  return "Opponent wins the spin.";
}

export { drawWheel, WHEEL_COLORS };
