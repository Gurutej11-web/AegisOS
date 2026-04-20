"use strict";

const WS_URL   = `ws://${location.host}/ws`;
const TERM_URL = '/api/terminal';
const CHAT_URL = '/api/chat';
const SNAP_URL = '/api/snapshot';
const KILL_URL = pid => `/api/kill/${pid}`;
const PROC_URL = pid => `/api/process/${pid}`;
const HIST_LEN = 60;
const STORE    = 'aegis_chat_v5';
const SETT_KEY = 'aegis_settings';

// ── Default settings ───────────────────────────────────────────────────────────
const DEF_SETTINGS = { cpuWarn:75, cpuCrit:90, ramWarn:80, ramCrit:90, autoAI:true, typewriter:true, sound:false };
let cfg = { ...DEF_SETTINGS };
function loadSettings() {
  try { Object.assign(cfg, JSON.parse(localStorage.getItem(SETT_KEY) || '{}')); } catch(_) {}
}
function saveSettings() {
  localStorage.setItem(SETT_KEY, JSON.stringify(cfg));
}

// ── State ─────────────────────────────────────────────────────────────────────
const cpuH = new Array(HIST_LEN).fill(0);
const ramH = new Array(HIST_LEN).fill(0);
const upH  = new Array(HIST_LEN).fill(0);
const dnH  = new Array(HIST_LEN).fill(0);
const lbl  = new Array(HIST_LEN).fill('');

let wsConn = false, lastSnap = null;
let prevCpu = 0, prevRam = 0, prevDisk = 0;
let lastCpu = 0, lastRam = 0;
let lastUpdateTs = 0;
let updateCnt = 0;
let peakUp = 0, peakDn = 0;
let allProcs = [], sortCol = 'cpu', sortDir = -1, procFilter = '';
let focusedProcIdx = -1;
const chatLog = [];
let scrollLocked = false;
let chatSearchActive = false, chatSearchQ = '';

const $ = id => document.getElementById(id);

// ── Smooth number animation ───────────────────────────────────────────────────
function animateValue(el, from, to, suffix = '', dur = 500) {
  if (!el || Math.abs(to - from) < 0.05) { if(el) el.textContent = to.toFixed(1) + suffix; return; }
  const start = performance.now();
  const ease  = t => t < 0.5 ? 2*t*t : -1+(4-2*t)*t;
  const step  = now => {
    const p = Math.min((now - start) / dur, 1);
    el.textContent = (from + (to - from) * ease(p)).toFixed(1) + suffix;
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// ── Charts ────────────────────────────────────────────────────────────────────
function makeChart(id, color, data, maxY = 100) {
  const el = document.getElementById(id);
  if (!el) return null;
  return new Chart(el.getContext('2d'), {
    type: 'line',
    data: { labels: lbl, datasets: [{ data, borderColor: color, backgroundColor: color + '14', borderWidth: 1.5, pointRadius: 0, fill: true, tension: 0.4 }] },
    options: {
      animation: false, responsive: true, maintainAspectRatio: false,
      scales: {
        x: { display: false },
        y: { min:0, max:maxY, grid:{ color:'rgba(255,255,255,0.028)', drawBorder:false },
          ticks:{ color:'#3a4a5a', font:{family:"'JetBrains Mono',monospace",size:9}, callback: v => maxY===100?v+'%':v, maxTicksLimit:4 },
          border:{display:false} }
      },
      plugins: {
        legend:{display:false},
        tooltip:{
          enabled:true, mode:'index', intersect:false,
          backgroundColor:'rgba(9,9,22,0.92)', borderColor:color, borderWidth:1,
          titleFont:{family:"'JetBrains Mono',monospace",size:9},
          bodyFont: {family:"'JetBrains Mono',monospace",size:10},
          callbacks:{ label: ctx => ' ' + ctx.parsed.y.toFixed(1) + (maxY===100?'%':' KB/s') }
        }
      }
    }
  });
}

const cpuChart   = makeChart('cpu-chart',    '#ff6b35', cpuH);
const ramChart   = makeChart('ram-chart',    '#4ecdc4', ramH);
const netUpChart = makeChart('net-up-chart', '#74b9ff', upH, 500);
const netDnChart = makeChart('net-dn-chart', '#a29bfe', dnH, 500);

// ── Toast ─────────────────────────────────────────────────────────────────────
const toastEl = document.createElement('div');
toastEl.id = 'toast-container';
document.body.appendChild(toastEl);

function toast(msg, type = 'info', dur = 4500) {
  if (cfg.sound && type === 'danger') {
    try { const ctx = new AudioContext(); const o = ctx.createOscillator(); const g = ctx.createGain(); o.connect(g); g.connect(ctx.destination); o.frequency.value = 880; g.gain.setValueAtTime(0.08,ctx.currentTime); g.gain.exponentialRampToValueAtTime(0.001,ctx.currentTime+0.3); o.start(); o.stop(ctx.currentTime+0.3); } catch(_){}
  }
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
  const btn = document.querySelector('.tab-btn[data-tab="alerts"]');
  if (btn && sev === 'danger') btn.style.color = 'var(--danger)';
}

// ── Kill process ──────────────────────────────────────────────────────────────
async function killProcess(pid, name, ev) {
  if (ev) { ev.stopPropagation(); ev.preventDefault(); }
  if (!confirm(`Kill "${name}" (PID ${pid})?\n\nThis will immediately terminate the process.`)) return;
  try {
    const r = await fetch(KILL_URL(pid), { method: 'DELETE' });
    const d = await r.json();
    if (d.ok) { toast(`✓ Killed ${name} (PID ${pid})`, 'info'); pushAlert(`Killed ${name} PID ${pid}`, 'warn'); }
    else       toast(`Kill failed: ${d.error}`, 'danger');
  } catch(e) { toast('Kill request failed: ' + e.message, 'danger'); }
}

// ── Process detail popover ────────────────────────────────────────────────────
let popoverEl = null;
async function showPopover(pid, anchorEl) {
  hidePopover();
  try {
    const d = await (await fetch(PROC_URL(pid))).json();
    if (d.error) return;
    popoverEl = document.createElement('div');
    popoverEl.className = 'proc-popover';
    popoverEl.innerHTML = [
      ['Name', esc(d.name)], ['PID', d.pid], ['Status', esc(d.status)],
      ['CPU', d.cpu + '%'], ['Memory', d.mem_mb + ' MB'],
      ['Threads', d.threads], ['Started', esc(d.created)],
      ['Exe', esc((d.exe||'').slice(-40))]
    ].map(([k,v]) => `<div class="proc-popover-row"><span class="proc-popover-k">${k}</span><span class="proc-popover-v">${v}</span></div>`).join('');
    document.body.appendChild(popoverEl);
    const rect = anchorEl.getBoundingClientRect();
    popoverEl.style.left = Math.min(rect.left, window.innerWidth - 250) + 'px';
    popoverEl.style.top  = (rect.bottom + 6) + 'px';
  } catch(_) {}
}
function hidePopover() {
  if (popoverEl) { popoverEl.remove(); popoverEl = null; }
}
document.addEventListener('click', hidePopover);

// ── Contextual AI chips ───────────────────────────────────────────────────────
let lastChipCpu = -1, lastChipRam = -1;
function updateContextualChips(snap) {
  const cpu = snap.cpu || 0, ram = snap.ram || 0, disk = snap.disk || 0;
  // Only re-render if the tier changed (avoids DOM thrashing every 2s)
  const tier = (v, w, c) => v > c ? 2 : v > w ? 1 : 0;
  const cpuT = tier(cpu, cfg.cpuWarn, cfg.cpuCrit);
  const ramT = tier(ram, cfg.ramWarn, cfg.ramCrit);
  if (cpuT === lastChipCpu && ramT === lastChipRam) return;
  lastChipCpu = cpuT; lastChipRam = ramT;

  const chips = [];
  if (cpuT === 2) chips.push({ label:'🔥 CPU Critical!', cmd:`CPU is ${cpu.toFixed(1)}% — what is causing this and how do I fix it?`, hot:true });
  else if (cpuT === 1) chips.push({ label:'⚡ CPU elevated', cmd:`CPU is at ${cpu.toFixed(1)}%, slightly high. Any quick wins?`, hot:true });
  if (ramT === 2) chips.push({ label:'⚠ RAM Critical!', cmd:`RAM usage is ${ram.toFixed(1)}% — what should I free immediately?`, hot:true });
  else if (ramT === 1) chips.push({ label:'💾 RAM elevated', cmd:`RAM is ${ram.toFixed(1)}%, what is using the most memory?`, hot:true });
  if (disk > 85) chips.push({ label:'📀 Low disk space', cmd:`Disk is ${disk.toFixed(1)}% full — show me what's taking up space`, hot:true });
  // always-present chips
  chips.push({ label:'health', cmd:'health' });
  chips.push({ label:'diagnose', cmd:'diagnose' });
  chips.push({ label:'top procs', cmd:'show top processes' });
  chips.push({ label:'AI tips', cmd:'ai recommend' });
  chips.push({ label:'network', cmd:'network' });
  chips.push({ label:'sim CPU', cmd:'simulate cpu spike' });
  chips.push({ label:'help', cmd:'help' });

  const bar = document.querySelector('.quick-cmds');
  if (!bar) return;
  bar.innerHTML = '<span class="qcmd-label">Quick:</span>' + chips.slice(0, 9).map(c =>
    `<button class="qcmd${c.hot?' qcmd-hot':''}" data-cmd="${esc(c.cmd)}">${c.label}</button>`
  ).join('');
  bar.querySelectorAll('.qcmd').forEach(b => b.addEventListener('click', () => sendCmd(b.dataset.cmd)));
}

// ── Freshness indicator ───────────────────────────────────────────────────────
setInterval(() => {
  const badge = $('freshness-badge');
  const txt   = $('freshness-text');
  if (!badge || !txt || !lastUpdateTs) return;
  const secs = Math.round((Date.now() - lastUpdateTs) / 1000);
  txt.textContent = secs <= 2 ? 'live' : secs + 's ago';
  badge.className = 'freshness-badge' + (secs > 8 ? ' old' : secs > 4 ? ' stale' : '');
}, 1000);

// ── WebSocket ─────────────────────────────────────────────────────────────────
let ws;
function connect() {
  ws = new WebSocket(WS_URL);
  ws.onopen  = () => { wsConn=true;  setBadge('ws','connected','Live: connected'); set('sb-ws','● WS: connected'); $('sb-ws').style.color='var(--good)'; };
  ws.onclose = () => { wsConn=false; setBadge('ws','error','Reconnecting...'); set('sb-ws','● WS: reconnecting'); $('sb-ws').style.color='var(--warning)'; setTimeout(connect,2000); };
  ws.onerror = () => ws.close();
  ws.onmessage = e => { try { updateDash(JSON.parse(e.data)); updateCnt++; lastUpdateTs = Date.now(); } catch(_){} };
}
function setBadge(which, cls, txt) {
  const b = $(which==='ws'?'ws-badge':'ai-badge');
  const t = $(which==='ws'?'ws-status-text':'ai-status-text');
  if (b) b.className = (which==='ws'?'ws-badge ':'ai-badge ') + cls;
  if (t) t.textContent = txt;
}

// ── Dashboard update ──────────────────────────────────────────────────────────
let prevBigCpu = 0, prevBigRam = 0, prevBigDisk = 0;

function updateDash(d) {
  lastSnap = d;

  // Health ring
  const hs  = d.health_score ?? 0;
  const circ = 2 * Math.PI * 28;
  const arc  = $('ring-arc');
  if (arc) {
    arc.style.strokeDasharray  = circ;
    arc.style.strokeDashoffset = circ - (hs/100)*circ;
    const hc = healthCol(hs); arc.style.stroke = hc;
    arc.style.filter = `drop-shadow(0 0 8px ${hc})`;
  }
  const sn = $('health-score');
  if (sn) { sn.textContent = Math.round(hs); sn.style.color = healthCol(hs); }
  set('health-label', hs > 80 ? 'HEALTHY' : hs > 60 ? 'MODERATE' : 'CRITICAL');

  set('si-host',    d.hostname);
  set('si-os',      d.os);
  set('si-cpu',     (d.cpu_model||'').substring(0,30));
  set('si-uptime',  d.uptime);
  const bat = d.battery;
  set('si-battery', bat != null ? bat + '% ' + (d.battery_plugged ? '⚡' : '🔋') : 'N/A');

  const ab = $('ai-badge');
  if (ab) ab.className = 'ai-badge' + (d.ai_online?' online':'');
  set('ai-status-text', d.ai_online ? '🤖 AI Online' : '⚠ AI Offline');
  set('sb-ai', '◆ ' + (d.ai_online ? 'AI online' : 'AI offline'));

  const cpu = d.cpu??0, ram = d.ram??0, disk = d.disk??0;
  const up  = d.net_up??0, down = d.net_down??0;

  // Smooth big numbers
  const elCpu  = $('v-cpu'),  elRam  = $('v-ram'),  elDisk = $('v-disk');
  animateValue(elCpu,  prevBigCpu,  cpu,  '%');
  animateValue(elRam,  prevBigRam,  ram,  '%');
  animateValue(elDisk, prevBigDisk, disk, '%');
  prevBigCpu = cpu; prevBigRam = ram; prevBigDisk = disk;

  set('v-procs',  d.process_count??'--');
  set('v-net-up', fmt(up)+' KB/s');
  set('net-up',   fmt(up)+' KB/s');
  set('net-down', fmt(down)+' KB/s');
  set('sub-ram',  (d.ram_used_gb??'--')+' / '+(d.ram_total_gb??'--')+' GB');
  set('sub-disk', (d.disk_free_gb??'--')+' GB free');
  set('sub-conns',(d.connections??'--')+' connections');
  set('sub-health-label','Health '+Math.round(hs)+'/100');

  setBar('bar-cpu', cpu); setBar('bar-ram', ram); setBar('bar-disk', disk);
  stress('v-cpu', cpu); stress('v-ram', ram); stress('v-disk', disk);
  updateRing('cpu-ring', cpu, '#ff6b35');
  updateRing('ram-ring', ram, '#4ecdc4');
  updateRing('disk-ring', disk, '#ffe66d');

  // Card pulse
  if (cpu > cfg.cpuCrit)  { cc('card-cpu'); }
  if (ram > cfg.ramCrit)  { cc('card-ram'); }

  setTrend('trend-cpu',  cpu,  prevCpu);
  setTrend('trend-ram',  ram,  prevRam);
  setTrend('trend-disk', disk, prevDisk);
  prevCpu = cpu; prevRam = ram; prevDisk = disk;

  // Threshold alerts
  if (cpu > cfg.cpuCrit && lastCpu <= cfg.cpuCrit)      { toast(`🔥 CPU Critical: ${cpu.toFixed(1)}%`,'danger'); pushAlert(`CPU critical ${cpu.toFixed(1)}%`,'danger'); }
  else if (cpu > cfg.cpuWarn && lastCpu <= cfg.cpuWarn) { toast(`CPU elevated: ${cpu.toFixed(1)}%`,'warn'); pushAlert(`CPU elevated ${cpu.toFixed(1)}%`,'warn'); }
  if (ram > cfg.ramCrit && lastRam <= cfg.ramCrit)      { toast(`⚠ RAM Critical: ${ram.toFixed(1)}%`,'danger'); pushAlert(`RAM critical ${ram.toFixed(1)}%`,'danger'); }
  else if (ram > cfg.ramWarn && lastRam <= cfg.ramWarn) { toast(`RAM elevated: ${ram.toFixed(1)}%`,'warn'); pushAlert(`RAM elevated ${ram.toFixed(1)}%`,'warn'); }
  lastCpu = cpu; lastRam = ram;

  // Charts
  cpuH.shift(); cpuH.push(cpu); ramH.shift(); ramH.push(ram);
  upH.shift();  upH.push(up);   dnH.shift();  dnH.push(down);
  if (cpuChart)   cpuChart.update('none');
  if (ramChart)   ramChart.update('none');
  if (netUpChart) { netUpChart.options.scales.y.max = Math.max(50,...upH)*1.3; netUpChart.update('none'); }
  if (netDnChart) { netDnChart.options.scales.y.max = Math.max(50,...dnH)*1.3; netDnChart.update('none'); }

  if (d.top_processes) { allProcs = d.top_processes; renderProcs(); }

  if (up > peakUp) peakUp = up;
  if (down > peakDn) peakDn = down;
  set('ns-peak-up', fmt(peakUp)+' KB/s');
  set('ns-peak-dn', fmt(peakDn)+' KB/s');

  // Decisions
  const dl = $('decisions-list');
  if (dl) {
    if (d.decisions && d.decisions.length) {
      dl.innerHTML = d.decisions.map(dec => {
        const sev = (dec.severity||'low').toLowerCase();
        const sm  = esc(dec.summary||'');
        const rc  = esc(dec.recommendation||dec.action||'');
        return `<div class="decision-card sev-${sev}">
          <div class="dc-top"><span class="dc-sev">${sev}</span><span class="dc-summary">${sm}</span></div>
          <div class="dc-rec">${rc}</div>
          <button class="dc-ask" onclick="sendCmd('Explain this system issue: ${sm.replace(/'/g,"\\'")}')">Ask AI &rarr;</button>
        </div>`;
      }).join('');
    } else {
      dl.innerHTML = '<div class="decision-card sev-healthy"><div class="dc-top"><span class="dc-sev">ok</span><span class="dc-summary">All systems nominal</span></div></div>';
    }
  }

  // Tabs
  set('ns-up',   fmt(up)+' KB/s'); set('ns-down', fmt(down)+' KB/s'); set('ns-conns', d.connections??'--');
  set('sm-health', Math.round(hs)); stress2('sm-health', hs);
  set('sm-cpu',  cpu.toFixed(1)+'%'); set('sm-ram',  ram.toFixed(1)+'%'); set('sm-disk', disk.toFixed(1)+'%');
  set('sm-procs', d.process_count??'--'); set('sm-conns', d.connections??'--');
  set('sm-ts',   d.timestamp||nowStr());

  const evEl = $('event-list');
  if (evEl && d.events && d.events.length)
    evEl.innerHTML = d.events.map(ev => `<div class="event-item"><span class="event-time">${ev.time||''}</span>${esc(ev.message||'')}</div>`).join('');

  set('sb-time', nowStr());
  set('sb-time-bar', nowStr());
  set('sb-procs', (d.process_count??'--')+' proc');

  updateContextualChips(d);
}

function cc(id) {
  const c = $(id); if(!c) return;
  c.classList.remove('alert-pulse'); void c.offsetWidth; c.classList.add('alert-pulse');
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
    if (sortCol==='name'){ av=av.toLowerCase(); bv=bv.toLowerCase(); } else { av=+av; bv=+bv; }
    return av < bv ? sortDir : av > bv ? -sortDir : 0;
  });
  const cl = $('proc-count-label');
  if (cl) cl.textContent = list.length+'/'+allProcs.length;
  if (!list.length) { tbody.innerHTML=`<tr><td colspan="7" class="empty-state">No match</td></tr>`; return; }

  tbody.innerHTML = list.slice(0,18).map((p,i) => {
    const cpu = +p.cpu, high = cpu > 20;
    const barW = Math.min(cpu,100).toFixed(0);
    const sc   = (p.status||'').toLowerCase().startsWith('r') ? 'stat-run' : 'stat-slp';
    return `<tr class="proc-row${high?' high-cpu':''}" data-idx="${i}" data-pid="${p.pid}" data-name="${esc(p.name)}" tabindex="-1">
      <td class="pid-val">${p.pid}</td>
      <td title="${esc(p.name)}">${trunc(p.name,20)}</td>
      <td class="cpu-val">${cpu.toFixed(1)}</td>
      <td class="ram-val">${(+p.mem).toFixed(2)}</td>
      <td class="${sc}">${p.status||'--'}</td>
      <td class="cpu-bar-cell"><div class="cpu-bar-mini" style="width:${barW}%"></div></td>
      <td><button class="kill-btn" title="Kill process" onclick="killProcess(${p.pid},${JSON.stringify(p.name)},event)">&#10005;</button></td>
    </tr>`;
  }).join('');

  tbody.querySelectorAll('.proc-row').forEach(row => {
    row.addEventListener('click', e => {
      if (e.target.classList.contains('kill-btn')) return;
      sendCmd(`What is "${row.dataset.name}" (PID ${row.dataset.pid})? Is it safe and what does it do?`);
    });
    let hoverTimer;
    row.addEventListener('mouseenter', e => { hoverTimer = setTimeout(() => showPopover(row.dataset.pid, row), 600); });
    row.addEventListener('mouseleave', () => { clearTimeout(hoverTimer); hidePopover(); });
  });

  // Restore keyboard focus
  if (focusedProcIdx >= 0) {
    const rows = tbody.querySelectorAll('.proc-row');
    if (rows[focusedProcIdx]) rows[focusedProcIdx].classList.add('focused');
  }
}

// Sort headers
document.querySelectorAll('.proc-table th[data-col]').forEach(th => {
  th.addEventListener('click', () => {
    const col = th.dataset.col;
    if (sortCol===col) sortDir *= -1; else { sortCol=col; sortDir = col==='name'?1:-1; }
    document.querySelectorAll('.proc-table th').forEach(h => { h.classList.remove('sorted'); const a=h.querySelector('.sort-arrow'); if(a) a.textContent=''; });
    th.classList.add('sorted'); const arr=th.querySelector('.sort-arrow'); if(arr) arr.innerHTML = sortDir===1?' &#8593;':' &#8595;';
    renderProcs();
  });
});

// Process search
const procSearch = $('proc-search');
if (procSearch) procSearch.addEventListener('input', () => { procFilter=procSearch.value.trim().toLowerCase(); renderProcs(); });

// Keyboard nav in process list
document.addEventListener('keydown', e => {
  if (document.activeElement !== termInput && !e.altKey && !e.ctrlKey) {
    const rows = document.querySelectorAll('#proc-body .proc-row');
    if (!rows.length) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      if (document.activeElement && document.activeElement.closest('#proc-body')) {
        e.preventDefault();
        focusedProcIdx = e.key==='ArrowDown'
          ? Math.min(focusedProcIdx+1, rows.length-1)
          : Math.max(focusedProcIdx-1, 0);
        rows.forEach(r => r.classList.remove('focused'));
        rows[focusedProcIdx].classList.add('focused');
        rows[focusedProcIdx].scrollIntoView({block:'nearest'});
      }
    }
  }
});

// ── Tabs ──────────────────────────────────────────────────────────────────────
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
    btn.classList.add('active'); btn.style.color='';
    const pane = $('tab-'+btn.dataset.tab); if(pane) pane.classList.add('active');
  });
});

// ── Collapse panels ────────────────────────────────────────────────────────────
document.querySelectorAll('.collapse-btn').forEach(btn => {
  btn.addEventListener('click', () => btn.closest('.panel')?.classList.toggle('collapsed'));
});

// ── Scroll lock ────────────────────────────────────────────────────────────────
const scrollLockBtn = $('scroll-lock-btn');
if (scrollLockBtn) scrollLockBtn.addEventListener('click', () => {
  scrollLocked = !scrollLocked;
  scrollLockBtn.classList.toggle('locked', scrollLocked);
  scrollLockBtn.textContent = scrollLocked ? '🔒 Locked' : '🔓 Scroll';
  if (!scrollLocked && termOutput) termOutput.scrollTop = termOutput.scrollHeight;
});

// ── Chat search ────────────────────────────────────────────────────────────────
function toggleChatSearch() {
  chatSearchActive = !chatSearchActive;
  const bar = $('chat-search-bar');
  if (bar) bar.style.display = chatSearchActive ? 'flex' : 'none';
  if (chatSearchActive) { const inp = $('chat-search-input'); if(inp) inp.focus(); }
  else { chatSearchQ = ''; filterChatMsgs(''); }
}

const chatSearchInp = $('chat-search-input');
if (chatSearchInp) chatSearchInp.addEventListener('input', () => { chatSearchQ=chatSearchInp.value.toLowerCase(); filterChatMsgs(chatSearchQ); });
const chatSearchClear = $('chat-search-clear');
if (chatSearchClear) chatSearchClear.addEventListener('click', () => { if(chatSearchInp) chatSearchInp.value=''; chatSearchQ=''; filterChatMsgs(''); if(chatSearchInp) chatSearchInp.focus(); });

function filterChatMsgs(q) {
  if (!termOutput) return;
  termOutput.querySelectorAll('.msg').forEach(m => {
    const body = m.querySelector('.msg-body');
    const text = body ? body.textContent.toLowerCase() : '';
    m.style.display = !q || text.includes(q) ? '' : 'none';
  });
}

// ── Pinned insight ─────────────────────────────────────────────────────────────
function pinInsight(text) {
  const box = $('pinned-insight'), txt = $('pinned-text');
  if (!box || !txt) return;
  txt.textContent = text; box.classList.add('visible');
}
const pinClose = $('pin-close');
if (pinClose) pinClose.addEventListener('click', () => $('pinned-insight').classList.remove('visible'));

// ── AI typewriter ──────────────────────────────────────────────────────────────
function typewrite(bodyEl, fullText) {
  if (!cfg.typewriter || fullText.length < 15) { bodyEl.innerHTML = renderAI(fullText); return; }
  const rendered = renderAI(fullText);
  const tmp = document.createElement('div'); tmp.innerHTML = rendered;
  const plain = tmp.textContent;
  bodyEl.classList.add('typewriter-cursor');
  let i = 0;
  const speed = Math.max(6, Math.min(22, 1400 / plain.length));
  const iv = setInterval(() => {
    i++;
    bodyEl.textContent = plain.slice(0, i);
    if (!scrollLocked && termOutput) termOutput.scrollTop = termOutput.scrollHeight;
    if (i >= plain.length) {
      clearInterval(iv);
      bodyEl.classList.remove('typewriter-cursor');
      bodyEl.innerHTML = rendered;
    }
  }, speed);
}

// ── AI markdown ────────────────────────────────────────────────────────────────
function renderAI(text) {
  text = text.replace(/^\[AI\]\s*Intent:\s*\w+\s*\n+/i, '').replace(/^\[Local\]\s*Intent:\s*\w+\s*\n+/i, '').replace(/^\[AI\]\s*/i, '').trim();
  text = text.replace(/^#+\s+(.+)$/gm, '<span class="ai-h">$1</span>');
  text = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  text = text.replace(/`([^`]+)`/g, '<code>$1</code>');
  text = text.replace(/^\d+\.\s+(.+)$/gm, '<span class="ai-num">$1</span>');
  text = text.replace(/^[•\-]\s+(.+)$/gm, '<span class="ai-bullet">$1</span>');
  text = text.replace(/\n/g, '<br>');
  return text;
}

// ── Chat persistence ───────────────────────────────────────────────────────────
function saveChatHistory() {
  try { localStorage.setItem(STORE, JSON.stringify(chatLog.slice(-200))); } catch(_){}
}
function loadChatHistory() {
  try {
    const msgs = JSON.parse(localStorage.getItem(STORE)||'null');
    if (!msgs || !msgs.length) return;
    msgs.forEach(m => addMsg(m.type, m.text, { time:m.time, noSave:true, noType:true }));
    const sep = document.createElement('div'); sep.className='history-sep';
    sep.textContent = '─── previous session ─── new session below ───';
    termOutput.appendChild(sep);
  } catch(_){}
}

// ── addMsg ─────────────────────────────────────────────────────────────────────
const termInput  = $('term-input');
const termSend   = $('term-send');
const termOutput = $('term-output');

function addMsg(type, text, opts = {}) {
  const labels = { you:'▶ YOU', ai:'◆ AI', sys:'● SYS', err:'✕ ERR' };
  const badges = { you:'badge-you', ai:'badge-ai', sys:'badge-sys', err:'badge-err' };
  const bodies = { you:'body-you', ai:'body-ai', sys:'body-sys', err:'body-err' };
  if (!opts.noSave && type!=='sys') { chatLog.push({ type, text, time:opts.time||nowStr() }); saveChatHistory(); }
  const div = document.createElement('div');
  div.className = 'msg';
  const safe = esc(text);
  div.innerHTML = `
    <div class="msg-meta">
      <span class="msg-badge ${badges[type]}">${labels[type]}</span>
      <span class="msg-time">${opts.time||nowStr()}</span>
      <button class="msg-copy" onclick="navigator.clipboard.writeText(${JSON.stringify(text).replace(/</g,'\\u003c')})">copy</button>
      ${type==='ai'?`<button class="msg-pin" onclick="pinInsight(${JSON.stringify(text).replace(/</g,'\\u003c')})">pin</button>`:''}
    </div>
    <div class="msg-body ${bodies[type]}${opts.thinking?' thinking-dots':''}">${
      type==='you' ? safe : (type==='ai' ? renderAI(text) : safe.replace(/\n/g,'<br>'))
    }</div>`;
  termOutput.appendChild(div);
  if (!scrollLocked) termOutput.scrollTop = termOutput.scrollHeight;

  // Apply typewriter to fresh AI messages
  if (type==='ai' && !opts.noType && !opts.thinking && text.length > 10)
    typewrite(div.querySelector('.msg-body'), text);

  // Filter if search is active
  if (chatSearchQ) filterChatMsgs(chatSearchQ);
  return div;
}

function removeThinking() {
  document.querySelectorAll('.thinking-dots').forEach(el => el.closest('.msg')?.remove());
}

// ── sendCmd ────────────────────────────────────────────────────────────────────
const cmdHistory = [];
let histIdx = -1;

async function sendCmd(cmd) {
  cmd = (cmd !== undefined ? cmd : termInput.value).trim();
  if (!cmd) return;
  termInput.value = '';
  if (cmdHistory[cmdHistory.length-1] !== cmd) { cmdHistory.push(cmd); if(cmdHistory.length>100) cmdHistory.shift(); }
  histIdx = -1;
  termInput.disabled = termSend.disabled = true;
  addMsg('you', cmd);
  addMsg('sys', 'Processing', { thinking:true });
  try {
    const resp = await fetch(TERM_URL, { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:cmd}) });
    if (!resp.ok) throw new Error('Server '+resp.status);
    const data = await resp.json();
    removeThinking();
    const text = data.response || '(no response)';
    const isAI = text.startsWith('[AI]') || /^\[Grok\]/i.test(text);
    addMsg(isAI?'ai':'sys', text, { time:data.timestamp });
  } catch(err) {
    removeThinking();
    addMsg('err', 'Connection error: '+err.message);
  } finally {
    termInput.disabled = termSend.disabled = false;
    termInput.focus();
  }
}

termSend.addEventListener('click', () => sendCmd());
termInput.addEventListener('keydown', e => {
  if (e.key==='Enter') { e.preventDefault(); sendCmd(); }
  else if (e.key==='ArrowUp')   { e.preventDefault(); if(!cmdHistory.length)return; histIdx=histIdx===-1?cmdHistory.length-1:Math.max(0,histIdx-1); termInput.value=cmdHistory[histIdx]; }
  else if (e.key==='ArrowDown') { e.preventDefault(); if(histIdx===-1)return; histIdx++; termInput.value=histIdx>=cmdHistory.length?(histIdx=-1,''):cmdHistory[histIdx]; }
});
document.querySelectorAll('.qcmd').forEach(b => b.addEventListener('click', () => sendCmd(b.dataset.cmd)));

const clearBtn = $('clear-history-btn');
if (clearBtn) clearBtn.addEventListener('click', () => {
  chatLog.length = 0; localStorage.removeItem(STORE);
  termOutput.innerHTML = '';
  addMsg('sys','History cleared.');
  toast('History cleared','info',2000);
});

const exportBtn = $('export-btn');
if (exportBtn) exportBtn.addEventListener('click', exportReport);

// ── Export ─────────────────────────────────────────────────────────────────────
async function exportReport() {
  try {
    const d   = await (await fetch(SNAP_URL)).json();
    const ts  = new Date().toISOString().slice(0,19).replace('T',' ');
    const hr  = '='.repeat(54);
    let txt = `AegisOS System Report\n${hr}\nGenerated: ${ts}\n${hr}\n\n`;
    txt += `Host: ${d.hostname}\nOS: ${d.os}\nCPU: ${d.cpu_model}\nUptime: ${d.uptime}\n\n`;
    txt += `METRICS\n${'-'.repeat(30)}\nCPU: ${d.cpu}%\nRAM: ${d.ram}% (${d.ram_used_gb}/${d.ram_total_gb} GB)\nDisk: ${d.disk}% (${d.disk_free_gb} GB free)\nHealth: ${d.health_score}/100\nProcesses: ${d.process_count}\n\n`;
    txt += `NETWORK\n${'-'.repeat(30)}\nUpload: ${d.net_up} KB/s\nDownload: ${d.net_down} KB/s\nConnections: ${d.connections}\n\n`;
    txt += `TOP PROCESSES\n${'-'.repeat(30)}\n`;
    txt += (d.top_processes||[]).map(p=>`  ${String(p.name).padEnd(24)} PID:${p.pid}  CPU:${p.cpu}%  MEM:${p.mem}%`).join('\n');
    txt += `\n\nDECISIONS\n${'-'.repeat(30)}\n`;
    txt += (d.decisions||[]).map(x=>`  [${x.severity.toUpperCase()}] ${x.summary}\n         ${x.recommendation}`).join('\n');
    const blob = new Blob([txt],{type:'text/plain'});
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement('a'); a.href=url; a.download='aegis_report_'+ts.replace(/[ :]/g,'-')+'.txt'; a.click();
    URL.revokeObjectURL(url);
    toast('Report exported!','info',3000); pushAlert('Report exported','info');
  } catch(e) { toast('Export failed: '+e.message,'danger'); }
}

// ── Settings modal ─────────────────────────────────────────────────────────────
function openSettings() {
  const m = $('settings-modal'); if (!m) return;
  // populate
  const s = (id,v) => { const el=$(id); if(el){el.value=v; updateSliderPct(el);} };
  const sc = (id,v) => { const el=$(id); if(el) el.checked=v; };
  s('s-cpu-warn', cfg.cpuWarn); s('s-cpu-crit', cfg.cpuCrit);
  s('s-ram-warn', cfg.ramWarn); s('s-ram-crit', cfg.ramCrit);
  sc('s-auto-ai', cfg.autoAI); sc('s-typewriter', cfg.typewriter); sc('s-sound', cfg.sound);
  m.classList.add('open');
}
function closeSettings() {
  const m = $('settings-modal'); if(m) m.classList.remove('open');
}
function saveSettingsFromModal() {
  const gi = id => +($( id)?.value || 0);
  const gc = id => !!($( id)?.checked);
  cfg.cpuWarn   = gi('s-cpu-warn'); cfg.cpuCrit   = gi('s-cpu-crit');
  cfg.ramWarn   = gi('s-ram-warn'); cfg.ramCrit   = gi('s-ram-crit');
  cfg.autoAI    = gc('s-auto-ai'); cfg.typewriter = gc('s-typewriter'); cfg.sound = gc('s-sound');
  saveSettings(); closeSettings();
  toast('Settings saved','info',2000);
  lastChipCpu = lastChipRam = -1; // force chip refresh
}

function updateSliderPct(slider) {
  const min=+slider.min, max=+slider.max, val=+slider.value;
  const pct = ((val-min)/(max-min)*100).toFixed(1)+'%';
  slider.style.setProperty('--pct', pct);
  const valEl = $(slider.id.replace('s-','sv-'));
  if (valEl) valEl.textContent = val+'%';
}

document.querySelectorAll('.modal-slider').forEach(sl => {
  sl.addEventListener('input', () => updateSliderPct(sl));
});

const settingsBtn = $('settings-btn');
if (settingsBtn) settingsBtn.addEventListener('click', openSettings);
const settingsClose = $('settings-close');
if (settingsClose) settingsClose.addEventListener('click', closeSettings);
const settingsCancel = $('settings-cancel');
if (settingsCancel) settingsCancel.addEventListener('click', closeSettings);
const settingsSave = $('settings-save');
if (settingsSave) settingsSave.addEventListener('click', saveSettingsFromModal);
const settingsModal = $('settings-modal');
if (settingsModal) settingsModal.addEventListener('click', e => { if(e.target===settingsModal) closeSettings(); });

// ── Auto AI ────────────────────────────────────────────────────────────────────
setInterval(async () => {
  if (!cfg.autoAI || !wsConn || !lastSnap) return;
  const cpu=lastSnap.cpu??0, ram=lastSnap.ram??0, hs=lastSnap.health_score??100;
  if (cpu < cfg.cpuWarn && ram < cfg.ramWarn && hs > 80) return;
  try {
    const r = await fetch(CHAT_URL, { method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ message:`CPU ${cpu.toFixed(1)}%, RAM ${ram.toFixed(1)}%, health ${hs.toFixed(0)}. One concise tip?` }) });
    const d = await r.json();
    if (d.response) addMsg('ai','🤖 '+d.response, { time:d.timestamp });
  } catch(_){}
}, 30000);

// ── Keyboard shortcuts ─────────────────────────────────────────────────────────
document.addEventListener('keydown', e => {
  const alt=e.altKey, k=e.key.toLowerCase();
  if (alt && k==='h') { e.preventDefault(); sendCmd('health'); }
  else if (alt && k==='t') { e.preventDefault(); sendCmd('show top processes'); }
  else if (alt && k==='d') { e.preventDefault(); sendCmd('diagnose'); }
  else if (alt && k==='n') { e.preventDefault(); sendCmd('network'); }
  else if (alt && k==='r') { e.preventDefault(); sendCmd('ai recommend'); }
  else if (alt && k==='e') { e.preventDefault(); exportReport(); }
  else if (alt && k==='s') { e.preventDefault(); openSettings(); }
  else if (alt && k==='f') { e.preventDefault(); toggleChatSearch(); }
  else if (e.ctrlKey && k==='k') { e.preventDefault(); termOutput.innerHTML=''; addMsg('sys','Cleared. (Ctrl+K)'); }
  else if (!e.ctrlKey && !e.altKey && !e.metaKey && e.key.length===1
    && document.activeElement !== termInput && document.activeElement !== $('proc-search')
    && document.activeElement !== $('chat-search-input') && !$('settings-modal')?.classList.contains('open')) {
    termInput.focus();
  }
});

// ── Shortcut bar ───────────────────────────────────────────────────────────────
function renderShortcuts() {
  const bar = $('shortcut-bar'); if (!bar) return;
  bar.innerHTML = [
    ['Alt+H','health'],['Alt+T','top procs'],['Alt+D','diagnose'],
    ['Alt+N','network'],['Alt+R','recommend'],['Alt+E','export'],
    ['Alt+S','settings'],['Alt+F','search'],['Ctrl+K','clear']
  ].map(([k,l]) => `<span class="sc-item"><kbd>${k}</kbd><span>${l}</span></span>`).join('');
}

// ── Utilities ──────────────────────────────────────────────────────────────────
function set(id,v)     { const e=$(id); if(e&&v!=null) e.textContent=v; }
function setBar(id,p)  { const e=$(id); if(e) e.style.width=Math.min(+p||0,100)+'%'; }
function fmt(n)        { return (+n).toFixed(1); }
function trunc(s,n)    { return s&&s.length>n?s.slice(0,n)+'…':(s||''); }
function nowStr()      { return new Date().toLocaleTimeString('en-GB',{hour12:false}); }
function esc(s)        { return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function healthCol(h)  { return h>80?'var(--accent)':h>60?'var(--warning)':'var(--danger)'; }
function stress(id,p)  { const e=$(id);if(!e)return; e.classList.toggle('danger-v',p>cfg.cpuCrit); e.classList.toggle('warn-v',p>cfg.cpuWarn&&p<=cfg.cpuCrit); }
function stress2(id,v) { const e=$(id);if(!e)return; e.classList.toggle('good-v',v>80); e.classList.toggle('warn-v',v>60&&v<=80); e.classList.toggle('danger-v',v<=60); }
function updateRing(id,pct,col) {
  const a=$(id);if(!a)return;
  const r=14,c=2*Math.PI*r;
  a.style.strokeDasharray=c;
  a.style.strokeDashoffset=c-(Math.min(pct,100)/100)*c;
  a.style.stroke = pct>cfg.cpuCrit?'var(--danger)':pct>cfg.cpuWarn?'var(--warning)':col;
}
function setTrend(id,curr,prev) {
  const e=$(id);if(!e)return;
  const d=curr-prev;
  if(Math.abs(d)<0.5){e.textContent='';return;}
  e.className='card-trend '+(d>0?'trend-up':'trend-dn');
  e.textContent=(d>0?'▲ +':'▼ ')+d.toFixed(1)+'%';
}

// FPS
setInterval(()=>{ const r=updateCnt; updateCnt=0; set('sb-fps',r+' upd/s'); set('sb-fps-bar',r+' upd/s'); },1000);
setInterval(()=>set('sb-time',nowStr()),1000);

// ── Boot ───────────────────────────────────────────────────────────────────────
loadSettings();
renderShortcuts();

// Boot splash
const bootSteps=['Loading kernel…','Starting resource manager…','Connecting AI engine…','Opening WebSocket…','Building dashboard…'];
let bootIdx=0;
function bootProgress() {
  const bar=$('boot-bar'), status=$('boot-status'); let pct=0;
  const iv = setInterval(()=>{
    pct+=22;
    if(bar) bar.style.width=Math.min(pct,100)+'%';
    if(status&&bootSteps[bootIdx]) status.textContent=bootSteps[bootIdx++];
    if(pct>=100){clearInterval(iv); if(status) status.textContent='All systems online.'; setTimeout(()=>{ const s=$('boot-splash'); if(s) s.classList.add('hidden'); },400);}
  },260);
}
bootProgress();
loadChatHistory();

addMsg('sys',
  'AegisOS v5  |  AI: LLaMA-3.3-70B via Groq\n\n'+
  '  Type anything — commands, questions, natural language\n'+
  '  Click any process row to ask AI about it\n'+
  '  Hover a process for details — click ✕ to kill it\n'+
  '  Click "Ask AI →" on any Decision card\n'+
  '  ⚙ Settings (Alt+S) to set alert thresholds\n'+
  '  Alt+F to search message history\n'+
  '  🔒 Scroll button to lock terminal output');

connect();
