let state = null;
let spinning = false;
let currentAngle = 0; // degrees rotated so far

const wheel = document.getElementById('wheel');
const ctx = wheel.getContext('2d');
const spinBtn = document.getElementById('spinBtn');
const winBtn = document.getElementById('winBtn');
const lossBtn = document.getElementById('lossBtn');

const strategiesTable = document.getElementById('strategiesTable');
const newName = document.getElementById('newName');
const addBtn = document.getElementById('addBtn');
const resetBtn = document.getElementById('resetBtn');
const gammaInp = document.getElementById('gamma');
const etaInp = document.getElementById('eta');
const lambdaInp = document.getElementById('lambda');

const saveParams = document.getElementById('saveParams');
const exportBtn = document.getElementById('exportBtn');
const importBtn = document.getElementById('importBtn');
const importFile = document.getElementById('importFile');

function fmtPct(x) { return (x * 100).toFixed(2) + '%'; }

async function loadState() {
  const res = await fetch('/state');
  state = await res.json();
  gammaInp.value = state.params.gamma;
  etaInp.value = state.params.eta;
  lambdaInp.value = state.params.lambda;
// ...existing code...
  renderTable();
  drawWheel(0);
}

function renderTable() {
  const rows = state.strategies.map(s => `
    <tr>
      <td><input class="name-edit" data-id="${s.id}" value="${s.name}"/></td>
      <td>${fmtPct(s.p)}</td>
      <td class="badge">${s.plays}</td>
      <td class="badge ok">${s.wins}</td>
      <td class="badge warn">${s.losses}</td>
// ...existing code...
      <td><button data-del="${s.id}">🗑</button></td>
    </tr>
  `).join('');
  strategiesTable.innerHTML = `
    <table>
      <thead>
  <tr><th>Название</th><th>p</th><th>Игр</th><th>Win</th><th>Loss</th><th></th></tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
  strategiesTable.querySelectorAll('input.name-edit').forEach(inp => {
    inp.addEventListener('change', async (e) => {
      const id = parseInt(inp.dataset.id, 10);
      const name = inp.value.trim();
      if (!name) return;
      await fetch('/strategies', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'rename', payload: {id, name}}),
      });
      await loadState();
    });
  });
  strategiesTable.querySelectorAll('button[data-del]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const id = parseInt(btn.dataset.del, 10);
      await fetch('/strategies', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'delete', payload: {id}}),
      });
      await loadState();
    });
  });
}

function drawWheel(angleDeg) {
  const W = wheel.width, H = wheel.height;
  const cx = W / 2, cy = H / 2;
  const r = Math.min(cx, cy) - 8;
  ctx.clearRect(0, 0, W, H);
  ctx.save();
  // rotate around center (clockwise)
  ctx.translate(cx, cy);
  ctx.rotate(angleDeg * Math.PI / 180);
  ctx.translate(-cx, -cy);

  // draw sectors
  let startAng = -Math.PI/2; // 0° at 12 o'clock
  for (const s of state.strategies) {
    const span = (s.p || 0) * Math.PI * 2;
    const endAng = startAng + span;
    // sector fill
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.arc(cx, cy, r, startAng, endAng, false);
    ctx.closePath();
    ctx.fillStyle = sectorColor(s.id);
    ctx.fill();
    // sector border
    ctx.strokeStyle = '#0b1020';
    ctx.lineWidth = 2;
    ctx.stroke();

    // text
    ctx.save();
    const mid = (startAng + endAng) / 2;
    const tx = cx + (r * 0.62) * Math.cos(mid);
    const ty = cy + (r * 0.62) * Math.sin(mid);
    ctx.translate(tx, ty);
    ctx.rotate(mid + Math.PI/2);
    ctx.fillStyle = '#e5e7eb';
    ctx.font = '14px system-ui, sans-serif';
    const label = s.name + ' (' + Math.round((s.p||0)*100) + '%)';
    ctx.textAlign = 'center';
    ctx.fillText(label, 0, 0);
    ctx.restore();

    startAng = endAng;
  }

  ctx.restore();
}

function sectorColor(i) {
  // Deterministic palette without specifying exact colors in CSS
  // We'll generate HSL-like hues via simple hash
  const hues = [30, 80, 150, 200, 260, 320, 0, 110];
  const hue = hues[i % hues.length];
  return `hsl(${hue}deg 60% 35%)`;
}

// Easing for rotation
function easeOutCubic(t) { return 1 - Math.pow(1 - t, 3); }

async function doSpin() {
  if (spinning) return;
  disableControls(true);
  const res = await fetch('/spin', { method: 'POST' });
  if (!res.ok) {
    alert(await res.text());
    disableControls(false);
    return;
  }
  const data = await res.json();
  // Сохраняем выбранную стратегию для sendResult
  window._chosen_id = data.chosen_id;
  // Update local p to match response (for drawing during animation)
  state.strategies.forEach((s, i) => s.p = data.p[i]);
  const targetAngle = data.spin_angle_deg;
  // Показываем выбранную стратегию
  const chosenDiv = document.getElementById('chosenStrategy');
  const chosen = state.strategies.find(s => s.id === data.chosen_id);
  if (chosenDiv) {
    chosenDiv.textContent = chosen ? `Выпала стратегия: ${chosen.name}` : '';
  }
  await animateToAngle(targetAngle);
  // Enable result buttons
  winBtn.disabled = false;
  lossBtn.disabled = false;
}

async function animateToAngle(target) {
  spinning = true;
  const start = currentAngle;
  const delta = target - start;
  const dur = 1800 + Math.min(3000, delta * 2); // ms
  const t0 = performance.now();

  return new Promise(resolve => {
    function step(t) {
      const u = Math.min(1, (t - t0) / dur);
      const e = easeOutCubic(u);
      const ang = start + delta * e;
      drawWheel(ang);
      if (u < 1) {
        requestAnimationFrame(step);
      } else {
        currentAngle = target % 360;
        spinning = false;
        resolve();
      }
    }
    requestAnimationFrame(step);
  });
}

function disableControls(spinInProgress) {
  spinBtn.disabled = !!spinInProgress;
  winBtn.disabled = true;
  lossBtn.disabled = true;
  // ...existing code...
}

async function sendResult(outcome) {
  const chosenId = await getPendingChosenId(); // from last /spin call stored on server
  const res = await fetch('/result', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ chosen_id: chosenId, outcome })
  });
  if (!res.ok) {
    alert(await res.text());
    return;
  }
  state = await res.json(); // updated state
  renderTable();
  drawWheel(currentAngle);
  disableControls(false);
}

async function getPendingChosenId() {
  // lightweight: server already stores it; to avoid a new endpoint,
  // we can infer it by calling /state and checking which probability increased?
  // Better: store it locally on Spin: but server already returns chosen_id.
  // We'll store it on window._chosen_id when spinning.
  return window._chosen_id;
}

// Hook chosen_id storage in Spin flow
(async function patchSpinChosen(){
  const orig = doSpin;
  doSpin = async function() {
    if (spinning) return;
    disableControls(true);
    const res = await fetch('/spin', { method: 'POST' });
    if (!res.ok) { alert(await res.text()); disableControls(false); return; }
    const data = await res.json();
    window._chosen_id = data.chosen_id;
    state.strategies.forEach((s, i) => s.p = data.p[i]);
    await animateToAngle(data.spin_angle_deg);
    winBtn.disabled = false;
    lossBtn.disabled = false;
    drawBtn.disabled = false;
  }
})();

// Events
spinBtn.addEventListener('click', doSpin);
winBtn.addEventListener('click', () => sendResult('win'));
lossBtn.addEventListener('click', () => sendResult('loss'));
// ...existing code...
addBtn.addEventListener('click', async () => {
  const name = newName.value.trim();
  await fetch('/strategies', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({action:'add', payload:{name}})
  });
  newName.value='';
  await loadState();
});
resetBtn.addEventListener('click', async () => {
  await fetch('/strategies', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({action:'reset_weights'})
  });
  await loadState();
});
saveParams.addEventListener('click', async () => {
  const body = {
    gamma: parseFloat(gammaInp.value),
    eta: parseFloat(etaInp.value),
    lambda: parseFloat(lambdaInp.value),
// ...existing code...
  };
  const res = await fetch('/params', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body)
  });
  if (!res.ok) { alert(await res.text()); return; }
  await loadState();
});

exportBtn.addEventListener('click', async () => {
  const res = await fetch('/export');
  const data = await res.json();
  const blob = new Blob([JSON.stringify(data, null, 2)], {type: 'application/json'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = 'state.json';
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
});
importBtn.addEventListener('click', async () => {
  if (!importFile.files.length) return alert('Выберите JSON-файл.');
  const file = importFile.files[0];
  const text = await file.text();
  let data;
  try { data = JSON.parse(text); }
  catch(e){ alert('Некорректный JSON'); return; }
  const res = await fetch('/import', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(data)
  });
  if (!res.ok) { alert(await res.text()); return; }
  await loadState();
});

// Init
loadState();