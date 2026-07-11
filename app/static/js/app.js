const API = ""; // same origin

let state = {
  businesses: [],
  currentBizId: null,
};

// ---------- helpers ----------
function $(sel){ return document.querySelector(sel); }
function $all(sel){ return document.querySelectorAll(sel); }

async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = j.detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  if (res.status === 204) return null;
  return res.json();
}

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2600);
}

function fmtDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function fmtDuration(sec) {
  if (sec === null || sec === undefined) return "—";
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}m ${s}s`;
}

function sentimentLabel(score) {
  if (score === null || score === undefined) return "—";
  if (score > 0.3) return `+${score.toFixed(2)} 🙂`;
  if (score < -0.3) return `${score.toFixed(2)} 🙁`;
  return `${score.toFixed(2)} 😐`;
}

// ---------- navigation ----------
const viewTitles = {
  overview: ["Overview", "Live status across every line you're fielding."],
  calls: ["Call log", "Every conversation the agent has handled."],
  bookings: ["Bookings", "Appointments confirmed through the voice agent."],
  escalations: ["Escalations", "Calls handed off to a human."],
  faqs: ["FAQ knowledge", "What the agent tells callers when they ask."],
  settings: ["Agent config", "How the agent introduces itself and when it escalates."],
  businesses: ["Businesses", "Every client registered on this instance."],
};

function showView(name) {
  $all(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.view === name));
  $all(".view").forEach(v => v.classList.add("hidden"));
  $(`#view-${name}`).classList.remove("hidden");
  const [title, sub] = viewTitles[name];
  $("#viewTitle").textContent = title;
  $("#viewSub").textContent = sub;
  loadView(name);
}

function loadView(name) {
  if (!state.currentBizId && name !== "businesses") return;
  if (name === "overview") loadOverview();
  if (name === "calls") loadCalls();
  if (name === "bookings") loadBookings();
  if (name === "escalations") loadEscalations();
  if (name === "faqs") loadFaqs();
  if (name === "settings") loadSettings();
  if (name === "businesses") loadBusinesses();
}

$all(".nav-item").forEach(btn => btn.addEventListener("click", () => showView(btn.dataset.view)));
$all("[data-goto]").forEach(btn => btn.addEventListener("click", () => showView(btn.dataset.goto)));

// ---------- connection status ----------
async function checkConn() {
  try {
    await api("/health");
    $("#connDot").className = "conn-dot live";
    $("#connLabel").textContent = "API connected";
  } catch (e) {
    $("#connDot").className = "conn-dot down";
    $("#connLabel").textContent = "API unreachable";
  }
}

// ---------- business picker ----------
async function loadBusinessPicker() {
  state.businesses = await api("/businesses");
  const sel = $("#bizSelect");
  sel.innerHTML = "";
  if (state.businesses.length === 0) {
    sel.innerHTML = `<option value="">No businesses yet</option>`;
    return;
  }
  state.businesses.forEach(b => {
    const opt = document.createElement("option");
    opt.value = b.id;
    opt.textContent = `${b.name} (${b.twilio_number})`;
    sel.appendChild(opt);
  });
  if (!state.currentBizId || !state.businesses.find(b => b.id === state.currentBizId)) {
    state.currentBizId = state.businesses[0].id;
  }
  sel.value = state.currentBizId;
}

$("#bizSelect").addEventListener("change", (e) => {
  state.currentBizId = e.target.value;
  const activeView = document.querySelector(".nav-item.active").dataset.view;
  loadView(activeView);
});

$("#newBizBtn").addEventListener("click", () => showView("businesses"));

// ---------- overview ----------
async function loadOverview() {
  const kpiRow = $("#kpiRow");
  kpiRow.innerHTML = `<div class="empty-note">Loading…</div>`;
  try {
    const summary = await api(`/dashboard/analytics?business_id=${state.currentBizId}`);
    kpiRow.innerHTML = `
      ${kpi("Total calls", summary.total_calls)}
      ${kpi("Resolved by AI", summary.calls_resolved_by_ai, "accent")}
      ${kpi("Escalated", summary.calls_escalated, "warn")}
      ${kpi("Bookings made", summary.bookings_made, "accent")}
      ${kpi("Avg duration", fmtDuration(Math.round(summary.avg_call_duration_seconds || 0)))}
    `;
  } catch (e) {
    kpiRow.innerHTML = `<div class="empty-note">Couldn't load analytics: ${e.message}</div>`;
  }

  try {
    const calls = await api(`/calls?business_id=${state.currentBizId}`);
    const recent = calls.slice(0, 5);
    $("#recentCalls").innerHTML = recent.length ? recent.map(c => `
      <div class="mini-row clickable" data-call-id="${c.id}">
        <div class="m-main">
          <span>${c.caller_number || "Unknown caller"}</span>
          <span class="m-sub">${c.intent} · ${fmtDate(c.started_at)}</span>
        </div>
        <span class="badge ${c.status}">${c.status.replace("_", " ")}</span>
      </div>
    `).join("") : `<div class="empty-note">No calls yet — they'll show up here as soon as one comes in.</div>`;
    $all("#recentCalls .clickable").forEach(row => row.addEventListener("click", () => openCallDrawer(row.dataset.callId)));
  } catch (e) { /* ignore */ }

  try {
    const escalations = await api(`/dashboard/escalations?business_id=${state.currentBizId}`);
    const recent = escalations.slice(0, 5);
    $("#recentEscalations").innerHTML = recent.length ? recent.map(e => `
      <div class="mini-row">
        <div class="m-main">
          <span>${e.reason.replace("_", " ")}</span>
          <span class="m-sub">${fmtDate(e.created_at)}</span>
        </div>
        <span class="badge ${e.sms_sent ? "confirmed" : "pending"}">${e.sms_sent ? "sms sent" : "pending"}</span>
      </div>
    `).join("") : `<div class="empty-note">No escalations — the agent is handling everything on its own.</div>`;
  } catch (e) { /* ignore */ }
}

function kpi(label, value, cls) {
  return `
    <div class="kpi">
      <div class="kpi-label">${label}</div>
      <div class="kpi-value ${cls || ""}">${value}</div>
    </div>
  `;
}

// ---------- calls ----------
async function loadCalls() {
  const tbody = $("#callsTable tbody");
  tbody.innerHTML = `<tr><td colspan="6" class="empty-note">Loading…</td></tr>`;
  const status = $("#callFilterStatus").value.trim();
  const intent = $("#callFilterIntent").value.trim();
  let path = `/calls?business_id=${state.currentBizId}`;
  if (status) path += `&status=${encodeURIComponent(status)}`;
  if (intent) path += `&intent=${encodeURIComponent(intent)}`;
  try {
    const calls = await api(path);
    tbody.innerHTML = calls.length ? calls.map(c => `
      <tr class="clickable" data-call-id="${c.id}">
        <td>${c.caller_number || "Unknown"}</td>
        <td><span class="badge ${c.status}">${c.status.replace("_", " ")}</span></td>
        <td>${c.intent}</td>
        <td>${sentimentLabel(c.sentiment_score)}</td>
        <td>${fmtDuration(c.duration_seconds)}</td>
        <td>${fmtDate(c.started_at)}</td>
      </tr>
    `).join("") : `<tr><td colspan="6" class="empty-note">No calls match those filters yet.</td></tr>`;
    $all("#callsTable tbody .clickable").forEach(row => row.addEventListener("click", () => openCallDrawer(row.dataset.callId)));
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-note">${e.message}</td></tr>`;
  }
}
$("#applyCallFilters").addEventListener("click", loadCalls);

async function openCallDrawer(callId) {
  const drawer = $("#callDrawer");
  const body = $("#drawerBody");
  drawer.classList.add("open");
  body.innerHTML = `<div class="empty-note">Loading…</div>`;
  try {
    const c = await api(`/calls/${callId}`);
    $("#drawerTitle").textContent = c.caller_number || "Unknown caller";
    body.innerHTML = `
      <div class="detail-grid">
        <div class="detail-item"><span class="dl">Status</span><span class="badge ${c.status}">${c.status.replace("_", " ")}</span></div>
        <div class="detail-item"><span class="dl">Intent</span>${c.intent}</div>
        <div class="detail-item"><span class="dl">Sentiment</span>${sentimentLabel(c.sentiment_score)}</div>
        <div class="detail-item"><span class="dl">Duration</span>${fmtDuration(c.duration_seconds)}</div>
        <div class="detail-item"><span class="dl">Started</span>${fmtDate(c.started_at)}</div>
        <div class="detail-item"><span class="dl">Ended</span>${fmtDate(c.ended_at)}</div>
      </div>
      ${c.summary ? `<div class="detail-item" style="margin-bottom:16px;"><span class="dl">Summary</span>${c.summary}</div>` : ""}
      <div class="dl" style="margin-bottom:8px;">Transcript</div>
      <div>
        ${c.messages && c.messages.length ? c.messages.map(m => `
          <div class="transcript-line"><span class="who">${m.role}</span>${m.content}</div>
        `).join("") : `<div class="empty-note">No turn-by-turn transcript recorded for this call.</div>`}
      </div>
    `;
  } catch (e) {
    body.innerHTML = `<div class="empty-note">${e.message}</div>`;
  }
}
$("#drawerClose").addEventListener("click", () => $("#callDrawer").classList.remove("open"));
$("#drawerBackdrop").addEventListener("click", () => $("#callDrawer").classList.remove("open"));

// ---------- bookings ----------
async function loadBookings() {
  const tbody = $("#bookingsTable tbody");
  tbody.innerHTML = `<tr><td colspan="6" class="empty-note">Loading…</td></tr>`;
  try {
    const bookings = await api(`/bookings?business_id=${state.currentBizId}`);
    tbody.innerHTML = bookings.length ? bookings.map(b => `
      <tr>
        <td>${b.customer_name || "—"}</td>
        <td>${b.customer_phone || "—"}</td>
        <td>${fmtDate(b.start_time)}</td>
        <td>${fmtDate(b.end_time)}</td>
        <td><span class="badge ${b.status}">${b.status}</span></td>
        <td>${b.status !== "cancelled" ? `<button class="faq-del" data-booking-id="${b.id}">Cancel</button>` : ""}</td>
      </tr>
    `).join("") : `<tr><td colspan="6" class="empty-note">No bookings yet.</td></tr>`;
    $all("[data-booking-id]").forEach(btn => btn.addEventListener("click", async () => {
      try {
        await api(`/bookings/${btn.dataset.bookingId}`, { method: "DELETE" });
        toast("Booking cancelled");
        loadBookings();
      } catch (e) { toast(e.message); }
    }));
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-note">${e.message}</td></tr>`;
  }
}

// ---------- escalations ----------
async function loadEscalations() {
  const tbody = $("#escalationsTable tbody");
  tbody.innerHTML = `<tr><td colspan="4" class="empty-note">Loading…</td></tr>`;
  try {
    const escalations = await api(`/dashboard/escalations?business_id=${state.currentBizId}`);
    tbody.innerHTML = escalations.length ? escalations.map(e => `
      <tr class="clickable" data-call-id="${e.call_id}">
        <td>${e.call_id.slice(0, 8)}…</td>
        <td>${e.reason.replace("_", " ")}</td>
        <td><span class="badge ${e.sms_sent ? "confirmed" : "pending"}">${e.sms_sent ? "yes" : "no"}</span></td>
        <td>${fmtDate(e.created_at)}</td>
      </tr>
    `).join("") : `<tr><td colspan="4" class="empty-note">No escalations recorded.</td></tr>`;
    $all("#escalationsTable tbody .clickable").forEach(row => row.addEventListener("click", () => openCallDrawer(row.dataset.callId)));
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="4" class="empty-note">${e.message}</td></tr>`;
  }
}

// ---------- faqs ----------
async function loadFaqs() {
  const list = $("#faqList");
  list.innerHTML = `<div class="empty-note">Loading…</div>`;
  try {
    const faqs = await api(`/businesses/${state.currentBizId}/faqs`);
    list.innerHTML = faqs.length ? faqs.map(f => `
      <div class="faq-item">
        <div>
          <div class="faq-q">${f.question}</div>
          <div class="faq-a">${f.answer}</div>
        </div>
        <button class="faq-del" data-faq-id="${f.id}">Delete</button>
      </div>
    `).join("") : `<div class="empty-note">No FAQs yet — add the questions your callers ask most.</div>`;
    $all("[data-faq-id]").forEach(btn => btn.addEventListener("click", async () => {
      try {
        await api(`/businesses/${state.currentBizId}/faqs/${btn.dataset.faqId}`, { method: "DELETE" });
        toast("FAQ deleted");
        loadFaqs();
      } catch (e) { toast(e.message); }
    }));
  } catch (e) {
    list.innerHTML = `<div class="empty-note">${e.message}</div>`;
  }
}

$("#faqForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = $("#faqQuestion").value.trim();
  const answer = $("#faqAnswer").value.trim();
  if (!question || !answer) return;
  try {
    await api(`/businesses/${state.currentBizId}/faqs`, {
      method: "POST",
      body: JSON.stringify({ question, answer }),
    });
    $("#faqForm").reset();
    toast("FAQ saved");
    loadFaqs();
  } catch (e) { toast(e.message); }
});

// ---------- settings ----------
async function loadSettings() {
  try {
    const b = await api(`/businesses/${state.currentBizId}`);
    $("#cfgName").value = b.name || "";
    $("#cfgTimezone").value = b.timezone || "";
    $("#cfgGreeting").value = b.greeting_script || "";
    $("#cfgEscalationPhone").value = b.escalation_phone || "";
    $("#cfgSlotMinutes").value = b.booking_slot_minutes || 30;
  } catch (e) {
    toast(e.message);
  }
}

$("#settingsForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api(`/businesses/${state.currentBizId}`, {
      method: "PATCH",
      body: JSON.stringify({
        name: $("#cfgName").value.trim(),
        timezone: $("#cfgTimezone").value.trim(),
        greeting_script: $("#cfgGreeting").value.trim(),
        escalation_phone: $("#cfgEscalationPhone").value.trim() || null,
        booking_slot_minutes: parseInt($("#cfgSlotMinutes").value, 10) || 30,
      }),
    });
    $("#settingsSaveStatus").textContent = "Saved ✓";
    setTimeout(() => $("#settingsSaveStatus").textContent = "", 2000);
    loadBusinessPicker();
  } catch (e) { toast(e.message); }
});

// ---------- businesses ----------
async function loadBusinesses() {
  const list = $("#bizList");
  list.innerHTML = `<div class="empty-note">Loading…</div>`;
  try {
    const businesses = await api("/businesses");
    list.innerHTML = businesses.length ? businesses.map(b => `
      <div class="mini-row">
        <div class="m-main">
          <span>${b.name}</span>
          <span class="m-sub">${b.twilio_number} · ${b.timezone}</span>
        </div>
      </div>
    `).join("") : `<div class="empty-note">No businesses registered yet.</div>`;
  } catch (e) {
    list.innerHTML = `<div class="empty-note">${e.message}</div>`;
  }
}

$("#bizForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = $("#newBizName").value.trim();
  const twilio_number = $("#newBizPhone").value.trim();
  const timezone = $("#newBizTz").value.trim() || "UTC";
  if (!name || !twilio_number) return;
  try {
    const biz = await api("/businesses", {
      method: "POST",
      body: JSON.stringify({ name, twilio_number, timezone }),
    });
    $("#bizForm").reset();
    $("#newBizTz").value = "America/New_York";
    toast(`${biz.name} registered`);
    state.currentBizId = biz.id;
    await loadBusinessPicker();
    loadBusinesses();
  } catch (e) { toast(e.message); }
});

// ---------- boot ----------
(async function init() {
  await checkConn();
  await loadBusinessPicker();
  showView("overview");
  setInterval(checkConn, 15000);
})();
