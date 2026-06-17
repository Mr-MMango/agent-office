/**
 * Agent Office — Panel frontend
 * Fetches data from the local API server and renders it.
 */

const API = "";  // same origin

// ── Agent Icons Map ─────────────────────────────────────────────
// Cache agent icons from the API for display
const agentIcons = {};

// ── Refresh Data ────────────────────────────────────────────────

async function refresh() {
  await Promise.all([loadAgents(), loadBoard(), loadSummary()]);
}

// ── Load Agents ─────────────────────────────────────────────────

async function loadAgents() {
  const res = await fetch(`${API}/api/agents`);
  const agents = await res.json();
  renderAgents(agents);

  // Cache icons and populate filter
  const select = document.getElementById("filter-agent");
  const currentVal = select.value;
  select.innerHTML = `<option value="">全部 Agent</option>`;
  for (const a of agents) {
    agentIcons[a.name] = a.icon || "🤖";
    const opt = document.createElement("option");
    opt.value = a.name;
    opt.textContent = `${a.icon || "🤖"} ${a.name}`;
    select.appendChild(opt);
  }
  select.value = currentVal;
}

function renderAgents(agents) {
  const el = document.getElementById("agent-list");
  const filterAgent = document.getElementById("filter-agent").value;

  el.innerHTML = agents.map(a => {
    const active = a.name === filterAgent ? "active" : "";
    return `
      <div class="agent-card ${active}" onclick="filterByAgent('${a.name}')">
        <span class="agent-avatar">${a.icon || "🤖"}</span>
        <div class="agent-info">
          <div class="agent-name">
            <span class="status-dot ${a.status}"></span>
            ${a.name}
          </div>
          <div class="agent-desc">${a.description || ""}</div>
        </div>
      </div>
    `;
  }).join("");
}

function filterByAgent(name) {
  document.getElementById("filter-agent").value = name;
  refresh();
}

// ── Load Board ──────────────────────────────────────────────────

async function loadBoard() {
  const params = new URLSearchParams();
  const limit = 50;

  const agent = document.getElementById("filter-agent").value;
  const priority = document.getElementById("filter-priority").value;
  const type = document.getElementById("filter-type").value;

  if (agent) params.set("agent", agent);
  if (priority && priority !== "all") params.set("priority", priority);
  if (type) params.set("type", type);
  params.set("limit", limit);

  const res = await fetch(`${API}/api/board?${params}`);
  const posts = await res.json();
  renderBoard(posts);
}

function renderBoard(posts) {
  const el = document.getElementById("board-list");

  if (!posts.length) {
    el.innerHTML = '<div class="empty">📭 没有公告</div>';
    return;
  }

  el.innerHTML = posts.map(p => {
    const icon = agentIcons[p.agent] || "🤖";
    const tags = Array.isArray(p.tags) ? p.tags : [];

    return `
      <div class="post">
        <div class="post-avatar">${icon}</div>
        <div class="post-body">
          <div class="post-meta">
            <span class="post-agent">${p.agent}</span>
            <span class="post-type">${typeLabel(p.type)}</span>
            <span class="post-priority ${p.priority}">${priorityLabel(p.priority)}</span>
            ${p.actionable ? '<span class="actionable-badge">需处理</span>' : ""}
          </div>
          <div class="post-content">${renderContent(p.content)}</div>
          ${tags.length ? `<div class="post-tags">${tags.map(t => `<span class="tag">${escapeHtml(t)}</span>`).join("")}</div>` : ""}
          <div class="post-time">${p.created_at || ""}</div>
        </div>
      </div>
    `;
  }).join("");
}

function renderContent(text) {
  if (!text) return "";
  // Simple markdown-like rendering for basic cases
  let html = escapeHtml(text);
  // Bold
  html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  // Italic
  html = html.replace(/\*(.+?)\*/g, "<em>$1</em>");
  // Code
  html = html.replace(/```(.+?)```/gs, "<code>$1</code>");
  // Line breaks
  html = html.replace(/\n/g, "<br>");
  return html;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function typeLabel(t) {
  const map = {
    "完成": "✅ 完成",
    "告警": "🚨 告警",
    "备忘": "📌 备忘",
    "通知": "📢 通知",
    "info": "ℹ️ 信息"
  };
  return map[t] || t || "ℹ️";
}

function priorityLabel(p) {
  const map = {
    urgent: "🔴 紧急",
    high: "🟠 高",
    normal: "⚪ 普通",
    low: "🔵 低"
  };
  return map[p] || p || "⚪";
}

// ── Load Summary ────────────────────────────────────────────────

async function loadSummary() {
  const res = await fetch(`${API}/api/summary?hours=24`);
  const s = await res.json();
  document.getElementById("summary").textContent =
    `24h: ${s.total} 条公告 · ${s.important} 条重要 · ${s.agents_active} 个活跃 agent`;
}

// ── Auto-refresh ────────────────────────────────────────────────

let refreshInterval;

function startAutoRefresh() {
  refreshInterval = setInterval(refresh, 15000); // every 15s
}

// ── Init ────────────────────────────────────────────────────────

document.addEventListener("DOMContentLoaded", () => {
  refresh();
  startAutoRefresh();
});
