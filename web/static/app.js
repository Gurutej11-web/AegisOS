"use strict";

const WS_URL   = `ws://${location.host}/ws`;
const TERM_URL = '/api/terminal';
const CHAT_URL = '/api/chat';
const SNAP_URL = '/api/snapshot';
const HIST_LEN = 60;
const STORE    = 'aegis_chat_v4';

// ── State ─────────────────────────────────────────────────────────────────────
const cpuH = new Array(HIST_LEN).fill(0);
const ramH = new Array(HIST_LEN).fill(0);
const upH  = new Array(HIST_LEN).fill(0);
const dnH  = new Array(HIST_LEN).fill(0);
const lbl  = new Array(HIST_LEN).fill('');

let wsConn = false, lastSnap = null;
let prevCpu = 0, prevRam = 0, prevDisk = 0;
let lastCpu = 0, lastRam = 0;
let updateCnt = 0;
let peakUp = 0, peakDn = 0;
let allProcs = [], sortCol = 'cpu', sortDir = -1, procFilter = '';
const chatLog = [];

// ── Boot splash ───────────────────────────────────────────────────────────────
const bootSteps = [
  'Loading kernel modules...',
  'Initializing resource manager...',
  'Connecting to AI engine...',
  'Starting WebSocket server...',
  'Mounting dashboard...',
];
let bootIdx = 0;

function bootProgress() {
  const bar = $('boot-bar');
  const status = $('boot-status');
  let pct = 0;
  const iv = setInterval(() => {
    pct += 22;
    if (bar) bar.style.width = Math.min(pct, 100) + '%';
    if (status && bootSteps[bootIdx]) status.textContent = bootSteps[bootIdx++];
    if (pct >= 100) {
      clearInterval(iv);
      if (status) status.textContent = 'All systems online.';
      setTimeout(() => {
        const splash = $('boot-splash');
        if (splash) splash.classList.add('hidden');
      }, 400);
    }
  }, 260);
}

// ── Charts ────────────────────────────────────────────────────────────────────
function makeChart(id, color, data, maxY = 100) {
  const el = document.getElementById(id);
  if (!el) return null;
  return new Chart(el.getContext('2d'), {
    type: 'line',
    data: {
      labels: lbl,
      datasets: [{
        data,
        borderColor: color,
        backgroundColor: color + '14',
        borderWidth: 1.5,
        pointRadius: 0,
        fill: true,
        tension: 0.4
      }]
    },
    options: {
      animation: false, responsive: true, maintainAspectRatio: false,
      scales: {
        x: { display: false },
        y: {
          min: 0, max: maxY,
          grid: { color: 'rgba(255,255,255,0.028)', drawBorder: false },
          ticks: { color: '#3a4a5a', font: { family: "'JetBrains Mono',monospace", size: 9 }, callback: v => maxY === 100 ? v + '%' : v, maxTicksLimit: 4 },
          border: { display: false }
        }
      },
      plugins: { legend: { display: false }, tooltip: {
        enabled: true, mode: 'index', intersect: false,
        backgroundColor: 'rgba(9,9,22,0.9)', borderColor: color,
        borderWidth: 1, titleFont: { family: "'JetBrains Mono',monospace", size: 9 },
        bodyFont:  { family: "'JetBrains Mono',monospace", size: 10 },
        callbacks: { label: ctx => ' ' + ctx.parsed.y.toFixed(1) + (maxY === 100 ? '%' : ' KB/s') }
      }}
    }
  });
}

const cpuChart   = makeChart('cpu-chart',    '#ff6b35', cpuH);
const ramChart   = makeChart('ram-chart',    '#4ecdc4', ramH);
const netUpChart = makeChart('net-up-chart', '#74b9ff', upH, 500);
const netDnChart = makeChart('net-dn-chart', '#a29bfe', dnH, 500);

const $ = id => document.getElementById(id);

// ── Toast ─────────────────────────────────────────────────────────────────────
const toastEl = document.createElement('div');
toastEl.id = 'toast-container';
document.body.appendChild(toastEl);

function toast(msg, type = 'info', dur = 4500) {
  const t = document.createElement('div');
  t.className = `toast toast-${type}`;
  t.textContent = msg;
  toastEl.appendChild(t);
  requestAnimationFrame(() => t.classList.add('toast-show'));
  setTimeout(() => { t.classList.remove('toast-show'); setTimeout(() => t.remove(), 350); }, dur);
}

// ── Alert log ─────────────────────────────────────────────────────────────────
const alertLog = [];
function pushAlert(msg, sev = 'warn') {
  alertLog.unshift({ t: nowStr(), msg, sev });
  if (alertLog.length > 80) alertLog.pop();
  const el = $('alert-list');
  if (!el) return;
  el.innerHTML = alertLog.map(a =>
    `<div class="alert-item alert-${a.sev}"><span class="event-time">${a.t}</span>${esc(a.msg)}</div>`
  ).join('');
  // badge the alerts tab
  const btn = document.querySelector('.tab-btn[data-tab="alerts"]');
  if (btn && sev === 'danger') btn.style.color = 'var(--danger)';
}

// ── WebSocket ─────────────────────────────────────────────────────────────────
let ws;
function connect() {
  ws = new WebSocket(WS_URL);
  ws.onopen = () => {
    wsConn = true;
    setBadge('ws','connected','Live: connected');
    set('sb-ws','● WS: connected'); $('sb-ws').style.color='var(--good)';
  };
  ws.onclose = () => {
    wsConn = false;
    setBadge('ws','error','Reconnecting...');
    set('sb-ws','● WS: reconnecting'); $('sb-ws').style.color='var(--warning)';
    setTimeout(connect, 2000);
  };
  ws.onerror = () => ws.close();
  ws.onmessage = e => { try { updateDash(JSON.parse(e.data)); updateCnt++; } catch(_){} };
}
function setBadge(which, cls, txt) {
  const b = $(which === 'ws' ? 'ws-badge' : 'ai-badge');
  const t = $(which === 'ws' ? 'ws-status-text' : 'ai-status-text');
  if (b) b.className = (which==='ws'?'ws-badge ':'ai-badge ') + cls;
  if (t) t.textContent = txt;
}

// ── Dashboard update ──────────────────────────────────────────────────────────
function updateDash(d) {
  lastSnap = d;

  // Health ring
  const hs = d.health_score ?? 0;
  const circ = 2 * Math.PI * 28;
  const arc = $('ring-arc');
  if (arc) {
    arc.style.strokeDasharray  = circ;
    arc.style.strokeDashoffset = circ - (hs / 100) * circ;
    const hc = healthCol(hs);
    arc.style.stroke = hc;
    arc.style.filter = `drop-shadow(0 0 8px ${hc})`;
  }
  const sn = $('health-score');
  if (sn) { sn.textContent = Math.round(hs); sn.style.color = healthCol(hs); }
  set('health-label', hs > 80 ? 'HEALTHY' : hs > 60 ? 'MODERATE' : 'CRITICAL');

  // Sysinfo
  set('si-host',    d.hostname);
  set('si-os',      d.os);
  set('si-cpu',     (d.cpu_model||'').substring(0,30));
  set('si-uptime',  d.uptime);
  const bat = d.battery;
  set('si-battery', bat != null ? bat + '% ' + (d.battery_plugged ? '⚡' : '🔋') : 'N/A');

  // AI badge
  const ab = $('ai-badge');
  if (ab) ab.className = 'ai-badge' + (d.ai_online ? ' online' : '');
  set('ai-status-text', d.ai_online ? '🤖 AI Online' : '⚠ AI Offline');
  set('sb-ai', '◆ ' + (d.ai_online ? 'AI online' : 'AI offline'));

  const cpu  = d.cpu  ?? 0;
  const ram  = d.ram  ?? 0;
  const disk = d.disk ?? 0;
  const up   = d.net_up   ?? 0;
  const down = d.net_down ?? 0;

  // Values
  setFlash('v-cpu',  cpu.toFixed(1)  + '%');
  setFlash('v-ram',  ram.toFixed(1)  + '%');
  setFlash('v-disk', disk.toFixed(1) + '%');
  set('v-procs',  d.process_count ?? '--');
  set('v-net-up', fmt(up) + ' KB/s');
  set('net-up',   fmt(up)   + ' KB/s');
  set('net-down', fmt(down) + ' KB/s');
  set('sub-ram',  (d.ram_used_gb??'--') + ' / ' + (d.ram_total_gb??'--') + ' GB');
  set('sub-disk', (d.disk_free_gb??'--') + ' GB free');
  set('sub-conns',(d.connections??'--') + ' connections');
  set('sub-health-label', 'Health ' + Math.round(hs) + '/100');

  setBar('bar-cpu',  cpu);
  setBar('bar-ram',  ram);
  setBar('bar-disk', disk);
  stress('v-cpu',  cpu);
  stress('v-ram',  ram);
  stress('v-disk', disk);

  // Mini rings
  updateRing('cpu-ring',  cpu,  '#ff6b35');
  updateRing('ram-ring',  ram,  '#4ecdc4');
  updateRing('disk-ring', disk, '#ffe66d');

  // Card pulse on critical
  if (cpu > 90)  { const c = $('card-cpu');  if(c){c.classList.remove('alert-pulse');void c.offsetWidth;c.classList.add('alert-pulse');} }
  if (ram > 90)  { const c = $('card-ram');  if(c){c.classList.remove('alert-pulse');void c.offsetWidth;c.classList.add('alert-pulse');} }

  // Trend arrows
  setTrend('trend-cpu',  cpu,  prevCpu);
  setTrend('trend-ram',  ram,  prevRam);
  setTrend('trend-disk', disk, prevDisk);
  prevCpu = cpu; prevRam = ram; prevDisk = disk;

  // Threshold alerts
  if (cpu > 90 && lastCpu <= 90) { toast('⚠ CPU Critical: '+cpu.toFixed(1)+'%','danger'); pushAlert('CPU '+cpu.toFixed(1)+'%','danger'); }
  else if (cpu > 75 && lastCpu <= 75) { toast('CPU High: '+cpu.toFixed(1)+'%','warn'); pushAlert('CPU elevated '+cpu.toFixed(1)+'%','warn'); }
  if (ram > 90 && lastRam <= 90) { toast('⚠ RAM Critical: '+ram.toFixed(1)+'%','danger'); pushAlert('RAM '+ram.toFixed(1)+'%','danger'); }
  else if (ram > 80 && lastRam <= 80) { toast('RAM High: '+ram.toFixed(1)+'%','warn'); pushAlert('RAM elevated '+ram.toFixed(1)+'%','warn'); }
  lastCpu = cpu; lastRam = ram;

  // Charts
  cpuH.shift(); cpuH.push(cpu);
  ramH.shift(); ramH.push(ram);
  upH.shift();  upH.push(up);
  dnH.shift();  dnH.push(down);
  if (cpuChart)   cpuChart.update('none');
  if (ramChart)   ramChart.update('none');
  if (netUpChart) { netUpChart.options.scales.y.max = Math.max(50, ...upH) * 1.3; netUpChart.update('none'); }
  if (netDnChart) { netDnChart.options.scales.y.max = Math.max(50, ...dnH) * 1.3; netDnChart.update('none'); }

  // Processes
  if (d.top_processes) { allProcs = d.top_processes; renderProcs(); }

  // Peak network
  if (up > peakUp)   peakUp = up;
  if (down > peakDn) peakDn = down;
  set('ns-peak-up', fmt(peakUp) + ' KB/s');
  set('ns-peak-dn', fmt(peakDn) + ' KB/s');

  // Decisions
  const dl = $('decisions-list');
  if (dl) {
    if (d.decisions && d.decisions.length) {
      dl.innerHTML = d.decisions.map(dec => {
        const sev = (dec.severity || 'low').toLowerCase();
        const summary = esc(dec.summary || '');
        const rec     = esc(dec.recommendation || dec.action || '');
        return `<div class="decision-card sev-${sev}">
          <div class="dc-top">
            <span class="dc-sev">${sev}</span>
            <span class="dc-summary">${summary}</span>
          </div>
          <div class="dc-rec">${rec}</div>
          <button class="dc-ask" onclick="sendCmd('Explain: ${summary.replace(/'/g,"\\'")}')">Ask AI about this &rarr;</button>
        </div>`;
      }).join('');
    } else {
      dl.innerHTML = '<div class="decision-card sev-healthy"><div class="dc-top"><span class="dc-sev">ok</span><span class="dc-summary">All systems nominal</span></div></div>';
    }
  }

  // Tabs
  set('ns-up',    fmt(up)   + ' KB/s');
  set('ns-down',  fmt(down) + ' KB/s');
  set('ns-conns', d.connections ?? '--');
  set('sm-health', Math.round(hs));
  stress2('sm-health', hs);
  set('sm-cpu',   cpu.toFixed(1)  + '%');
  set('sm-ram',   ram.toFixed(1)  + '%');
  set('sm-disk',  disk.toFixed(1) + '%');
  set('sm-procs', d.process_count ?? '--');
  set('sm-conns', d.connections ?? '--');
  set('sm-ts',    d.timestamp || nowStr());

  const el = $('event-list');
  if (el && d.events && d.events.length) {
    el.innerHTML = d.events.map(ev =>
      `<div class="event-item"><span class="event-time">${ev.time||''}</span>${esc(ev.message||'')}</div>`
    ).join('');
  }

  set('sb-time',  nowStr());
  set('sb-time-bar', nowStr());
  set('sb-procs', (d.process_count??'--') + ' proc');
}

// ── Process render ────────────────────────────────────────────────────────────
function renderProcs() {
  const tbody = $('proc-body');
  if (!tbody) return;
  let list = allProcs.filter(p =>
    !procFilter || p.name.toLowerCase().includes(procFilter) || String(p.pid).includes(procFilter)
  );
  list = [...list].sort((a,b) => {
    let av = a[sortCol], bv = b[sortCol];
    if (sortCol === 'name') { av = av.toLowerCase(); bv = bv.toLowerCase(); }
    else { av = +av; bv = +bv; }
    return av < bv ? sortDir : av > bv ? -sortDir : 0;
  });
  const cl = $('proc-count-label');
  if (cl) cl.textContent = list.length + '/' + allProcs.length;
  if (!list.length) { tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No match</td></tr>`; return; }
  tbody.innerHTML = list.slice(0,18).map(p => {
    const cpu   = +p.cpu;
    const barW  = Math.min(cpu, 100).toFixed(0);
    const high  = cpu > 20;
    const statC = (p.status||'').toLowerCase().startsWith('r') ? 'stat-run' : 'stat-slp';
    return `<tr class="proc-row${high?' high-cpu':''}" data-name="${esc(p.name)}" data-pid="${p.pid}" title="Click to ask AI">
      <td class="pid-val">${p.pid}</td>
      <td title="${esc(p.name)}">${trunc(p.name,22)}</td>
      <td class="cpu-val">${cpu.toFixed(1)}</td>
      <td class="ram-val">${(+p.mem).toFixed(2)}</td>
      <td class="${statC}">${p.status||'--'}</td>
      <td class="cpu-bar-cell"><div class="cpu-bar-mini" style="width:${barW}%"></div></td>
    </tr>`;
  }).join('');
  tbody.querySelectorAll('.proc-row').forEach(row => {
    row.addEventListener('click', () =>
      sendCmd(`What is "${row.dataset.name}" (PID ${row.dataset.pid})? Is it safe?`)
    );
  });
}

// Sort headers
document.querySelectorAll('.proc-table th[data-col]').forEach(th => {
  th.addEventListener('click', () => {
    const col = th.dataset.col;
    if (sortCol === col) sortDir *= -1;
    else { sortCol = col; sortDir = col === 'name' ? 1 : -1; }
    document.querySelectorAll('.proc-table th').forEach(h => {
      h.classList.remove('sorted');
      const a = h.querySelector('.sort-arrow'); if (a) a.textContent = '';
    });
    th.classList.add('sorted');
    const arr = th.querySelector('.sort-arrow');
    if (arr) arr.innerHTML = sortDir === 1 ? ' &#8593;' : ' &#8595;';
    renderProcs();
  });
});

const procSearch = $('proc-search');
if (procSearch) procSearch.addEventListener('input', () => { procFilter = procSearch.value.trim().toLowerCase(); renderProcs(); });

// ── Tabs ──────────────────────────────────────────────────────────────────────
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    const tab = btn.dataset.tab;
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    const pane = $('tab-' + tab);
    if (pane) pane.classList.add('active');
    btn.style.color = '';  // clear alert tint
  });
});

// ── Collapse panels ───────────────────────────────────────────────────────────
document.querySelectorAll('.collapse-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    const panel = btn.closest('.panel');
    if (panel) panel.classList.toggle('collapsed');
  });
});

// ── Pinned insight ────────────────────────────────────────────────────────────
function pinInsight(text) {
  const box = $('pinned-insight');
  const txt = $('pinned-text');
  if (!box || !txt) return;
  txt.textContent = text;
  box.classList.add('visible');
}
const pinClose = $('pin-close');
if (pinClose) pinClose.addEventListener('click', () => $('pinned-insight').classList.remove('visible'));

// ── AI typewriter response ────────────────────────────────────────────────────
function typewrite(bodyEl, fullText) {
  const rendered = renderAI(fullText);
  bodyEl.innerHTML = '';
  bodyEl.classList.add('typewriter-cursor');
  const tmp = document.createElement('div');
  tmp.innerHTML = rendered;
  const plain = tmp.textContent;  // fallback to plain in typewriter
  let i = 0;
  const speed = Math.max(6, Math.min(20, 1200 / plain.length));
  const iv = setInterval(() => {
    i++;
    bodyEl.textContent = plain.slice(0, i);
    const out = $('term-output');
    if (out) out.scrollTop = out.scrollHeight;
    if (i >= plain.length) {
      clearInterval(iv);
      bodyEl.classList.remove('typewriter-cursor');
      bodyEl.innerHTML = rendered;  // final — with markup
    }
  }, speed);
}

// ── AI markdown ───────────────────────────────────────────────────────────────
function renderAI(text) {
  text = text.replace(/^\[AI\]\s*Intent:\s*\w+\s*\n+/i, '');
  text = text.replace(/^\[Local\]\s*Intent:\s*\w+\s*\n+/i, '');
  text = text.replace(/^\[AI\]\s*/i, '');
  text = text.trim();
  text = text.replace(/^#+\s+(.+)$/gm, '<span class="ai-h">$1</span>');
  text = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  text = text.replace(/`([^`]+)`/g, '<code>$1</code>');
  text = text.replace(/^\d+\.\s+(.+)$/gm, '<span class="ai-num">$1</span>');
  text = text.replace(/^[•\-]\s+(.+)$/gm, '<span class="ai-bullet">$1</span>');
  text = text.replace(/\n/g, '<br>');
  return text;
}

// ── Chat persistence ──────────────────────────────────────────────────────────
function saveChatHistory() {
  try { localStorage.setItem(STORE, JSON.stringify(chatLog.slice(-200))); } catch(_){}
}
function loadChatHistory() {
  try {
    const msgs = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (!msgs || !msgs.length) return;
    msgs.forEach(m => addMsg(m.type, m.text, { time: m.time, noSave: true, noType: true }));
    const sep = document.createElement('div');
    sep.className = 'history-sep';
    sep.textContent = '─── previous session ─── new session below ───';
    termOutput.appendChild(sep);
  } catch(_){}
}

// ── addMsg ────────────────────────────────────────────────────────────────────
const termInput  = $('term-input');
const termSend   = $('term-send');
const termOutput = $('term-output');

function addMsg(type, text, opts = {}) {
  const labels = { you:'▶ YOU', ai:'◆ AI', sys:'● SYS', err:'✕ ERR' };
  const badges = { you:'badge-you', ai:'badge-ai', sys:'badge-sys', err:'badge-err' };
  const bodies = { you:'body-you', ai:'body-ai', sys:'body-sys', err:'body-err' };
  if (!opts.noSave && type !== 'sys') {
    chatLog.push({ type, text, time: opts.time || nowStr() });
    saveChatHistory();
  }
  const div = document.createElement('div');
  div.className = 'msg';
  const safeText = esc(text);
  div.innerHTML = `
    <div class="msg-meta">
      <span class="msg-badge ${badges[type]}">${labels[type]}</span>
      <span class="msg-time">${opts.time || nowStr()}</span>
      <button class="msg-copy" onclick="navigator.clipboard.writeText(${JSON.stringify(text).replace(/</g,'\\u003c')})">copy</button>
      ${type==='ai' ? `<button class="msg-pin" onclick="pinInsight(${JSON.stringify(text).replace(/</g,'\\u003c')})">pin</button>` : ''}
    </div>
    <div class="msg-body ${bodies[type]}${opts.thinking?' thinking-dots':''}">${
      type==='you' ? safeText : (type==='ai' ? renderAI(text) : safeText.replace(/\n/g,'<br>'))
    }</div>`;
  termOutput.appendChild(div);
  termOutput.scrollTop = termOutput.scrollHeight;

  // Typewriter for fresh AI messages
  if (type === 'ai' && !opts.noType && !opts.thinking && text.length > 10) {
    const bodyEl = div.querySelector('.msg-body');
    if (bodyEl) typewrite(bodyEl, text);
  }
  return div;
}

function removeThinking() {
  document.querySelectorAll('.thinking-dots').forEach(el => el.closest('.msg')?.remove());
}

// ── sendCmd ───────────────────────────────────────────────────────────────────
const cmdHistory = [];
let histIdx = -1;

async function sendCmd(cmd) {
  cmd = (cmd !== undefined ? cmd : termInput.value).trim();
  if (!cmd) return;
  termInput.value = '';
  if (cmdHistory[cmdHistory.length-1] !== cmd) { cmdHistory.push(cmd); if (cmdHistory.length > 100) cmdHistory.shift(); }
  histIdx = -1;
  termInput.disabled = termSend.disabled = true;
  addMsg('you', cmd);
  addMsg('sys', 'Processing', { thinking: true });
  try {
    const resp = await fetch(TERM_URL, { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ command: cmd }) });
    if (!resp.ok) throw new Error('Server ' + resp.status);
    const data = await resp.json();
    removeThinking();
    const text = data.response || '(no response)';
    const isAI = text.startsWith('[AI]') || /^\[Grok\]/i.test(text);
    addMsg(isAI ? 'ai' : 'sys', text, { time: data.timestamp });
  } catch (err) {
    removeThinking();
    addMsg('err', 'Connection error: ' + err.message);
  } finally {
    termInput.disabled = termSend.disabled = false;
    termInput.focus();
  }
}

// Input
termSend.addEventListener('click', () => sendCmd());
termInput.addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); sendCmd(); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); if (!cmdHistory.length) return; histIdx = histIdx===-1?cmdHistory.length-1:Math.max(0,histIdx-1); termInput.value=cmdHistory[histIdx]; }
  else if (e.key === 'ArrowDown') { e.preventDefault(); if(histIdx===-1)return; histIdx++; termInput.value=histIdx>=cmdHistory.length?(histIdx=-1,''):cmdHistory[histIdx]; }
});

document.querySelectorAll('.qcmd').forEach(b => b.addEventListener('click', () => sendCmd(b.dataset.cmd)));

const clearBtn = $('clear-history-btn');
if (clearBtn) clearBtn.addEventListener('click', () => {
  chatLog.length = 0; localStorage.removeItem(STORE);
  termOutput.innerHTML = '';
  addMsg('sys', 'History cleared.');
  toast('History cleared', 'info', 2000);
});

const exportBtn = $('export-btn');
if (exportBtn) exportBtn.addEventListener('click', exportReport);

// ── Export ────────────────────────────────────────────────────────────────────
async function exportReport() {
  try {
    const resp = await fetch(SNAP_URL);
    const d    = await resp.json();
    const ts   = new Date().toISOString().slice(0,19).replace('T',' ');
    const hr   = '='.repeat(54);
    let txt = `AegisOS System Report\n${hr}\nGenerated: ${ts}\n${hr}\n\n`;
    txt += `Host:       ${d.hostname}\nOS:         ${d.os}\nCPU Model:  ${d.cpu_model}\nUptime:     ${d.uptime}\n\n`;
    txt += `METRICS\n${'-'.repeat(30)}\nCPU:        ${d.cpu}%\nRAM:        ${d.ram}% (${d.ram_used_gb}/${d.ram_total_gb} GB)\nDisk:       ${d.disk}% (${d.disk_free_gb} GB free)\nHealth:     ${d.health_score}/100\nProcesses:  ${d.process_count}\n\n`;
    txt += `NETWORK\n${'-'.repeat(30)}\nUpload:     ${d.net_up} KB/s\nDownload:   ${d.net_down} KB/s\nConnections:${d.connections}\n\n`;
    txt += `TOP PROCESSES\n${'-'.repeat(30)}\n`;
    txt += (d.top_processes||[]).map(p=>`  ${String(p.name).padEnd(24)} PID:${p.pid}  CPU:${p.cpu}%  MEM:${p.mem}%`).join('\n');
    txt += `\n\nDECISIONS\n${'-'.repeat(30)}\n`;
    txt += (d.decisions||[]).map(x=>`  [${x.severity.toUpperCase()}] ${x.summary}\n         ${x.recommendation}`).join('\n');
    const blob = new Blob([txt], { type:'text/plain' });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement('a');
    a.href = url;
    a.download = 'aegis_report_' + ts.replace(/[ :]/g,'-') + '.txt';
    a.click();
    URL.revokeObjectURL(url);
    toast('Report exported!', 'info', 3000);
    pushAlert('Report exported', 'info');
  } catch(e) { toast('Export failed: ' + e.message, 'danger'); }
}

// ── Auto AI ───────────────────────────────────────────────────────────────────
setInterval(async () => {
  if (!wsConn || !lastSnap) return;
  const cpu = lastSnap.cpu??0, ram = lastSnap.ram??0, hs = lastSnap.health_score??100;
  if (cpu < 70 && ram < 70 && hs > 80) return;
  try {
    const r = await fetch(CHAT_URL, { method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ message: `CPU ${cpu.toFixed(1)}%, RAM ${ram.toFixed(1)}%, health ${hs.toFixed(0)}. One concise tip?` }) });
    const d = await r.json();
    if (d.response) addMsg('ai', '🤖 ' + d.response, { time: d.timestamp });
  } catch(_){}
}, 30000);

// ── Keyboard shortcuts ─────────────────────────────────────────────────────────
document.addEventListener('keydown', e => {
  const alt = e.altKey, k = e.key.toLowerCase();
  if (alt && k==='h') { e.preventDefault(); sendCmd('health'); }
  else if (alt && k==='t') { e.preventDefault(); sendCmd('show top processes'); }
  else if (alt && k==='d') { e.preventDefault(); sendCmd('diagnose'); }
  else if (alt && k==='n') { e.preventDefault(); sendCmd('network'); }
  else if (alt && k==='r') { e.preventDefault(); sendCmd('ai recommend'); }
  else if (alt && k==='e') { e.preventDefault(); exportReport(); }
  else if (e.ctrlKey && k==='k') { e.preventDefault(); termOutput.innerHTML=''; addMsg('sys','Cleared. (Ctrl+K)'); }
  else if (!e.ctrlKey && !e.altKey && !e.metaKey && e.key.length===1
    && document.activeElement !== termInput && document.activeElement !== $('proc-search')) {
    termInput.focus();
  }
});

// ── Shortcut bar ──────────────────────────────────────────────────────────────
function renderShortcuts() {
  const bar = $('shortcut-bar');
  if (!bar) return;
  bar.innerHTML = [
    ['Alt+H','health'],['Alt+T','top procs'],['Alt+D','diagnose'],
    ['Alt+N','network'],['Alt+R','recommend'],['Alt+E','export'],['Ctrl+K','clear']
  ].map(([k,l]) => `<span class="sc-item"><kbd>${k}</kbd><span>${l}</span></span>`).join('');
}

// ── Utilities ─────────────────────────────────────────────────────────────────
function set(id,v)      { const e=$(id); if(e&&v!=null) e.textContent=v; }
function setBar(id,p)   { const e=$(id); if(e) e.style.width=Math.min(+p||0,100)+'%'; }
function setFlash(id,v) {
  const e=$(id); if(!e) return;
  if(e.textContent===v) return;
  e.textContent=v;
  e.animate([{opacity:0.3},{opacity:1}],{duration:300,easing:'ease'});
}
function fmt(n)         { return (+n).toFixed(1); }
function trunc(s,n)     { return s&&s.length>n?s.slice(0,n)+'…':(s||''); }
function nowStr()       { return new Date().toLocaleTimeString('en-GB',{hour12:false}); }
function esc(s)         { return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function healthCol(h)   { return h>80?'var(--accent)':h>60?'var(--warning)':'var(--danger)'; }
function stress(id,p)   { const e=$(id);if(!e)return; e.classList.toggle('danger-v',p>90); e.classList.toggle('warn-v',p>75&&p<=90); }
function stress2(id,v)  { const e=$(id);if(!e)return; e.classList.toggle('good-v',v>80); e.classList.toggle('warn-v',v>60&&v<=80); e.classList.toggle('danger-v',v<=60); }
function updateRing(id,pct,col) {
  const a=$(id);if(!a)return;
  const r=14,c=2*Math.PI*r;
  a.style.strokeDasharray=c;
  a.style.strokeDashoffset=c-(Math.min(pct,100)/100)*c;
  a.style.stroke=pct>90?'var(--danger)':pct>75?'var(--warning)':col;
}
function setTrend(id,curr,prev) {
  const e=$(id);if(!e)return;
  const d=curr-prev;
  if(Math.abs(d)<0.5){e.textContent='';return;}
  e.className='card-trend '+(d>0?'trend-up':'trend-dn');
  e.textContent=(d>0?'▲ +':'▼ ')+d.toFixed(1)+'%';
}

// FPS
setInterval(() => {
  const r = updateCnt;
  updateCnt = 0;
  set('sb-fps', r + ' upd/s');
  set('sb-fps-bar', r + ' upd/s');
}, 1000);
setInterval(() => set('sb-time', nowStr()), 1000);

// ── Boot & connect ────────────────────────────────────────────────────────────
renderShortcuts();
bootProgress();
loadChatHistory();

addMsg('sys',
  'AegisOS v4  |  AI: LLaMA-3.3-70B via Groq\n\n' +
  'Type anything — commands, questions, or natural language.\n' +
  'Click any process row to ask AI about it.\n' +
  'Click any decision card "Ask AI" to drill down.\n' +
  'Pin any AI response to keep it visible.\n' +
  'Shortcuts: Alt+H health  Alt+D diagnose  Alt+E export  Ctrl+K clear');

connect();
