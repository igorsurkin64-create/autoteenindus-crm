const ORDER_STATUS_LABELS = {
  scheduled: "Broneeritud",
  on_lift: "Tõstukil",
  paused: "Pausil",
  waiting_parts: "Ootab varuosi",
  ready: "Valmis",
  completed: "Väljastatud",
};

const PART_STATUS_LABELS = {
  to_order: "Tellida",
  ordered: "Tellitud",
  arrived: "Kohal",
  installed: "Paigaldatud",
};

const PART_NEXT_STATUS = {
  to_order: "ordered",
  ordered: "arrived",
  arrived: "installed",
};

const DEFAULT_QUICK_WORKS = [
  { title: "Õli ja filtrite vahetus", price: 45 },
  { title: "Rehvivahetus (4 tk)", price: 55 },
  { title: "Piduriklotside vahetus", price: 50 },
  { title: "Veermiku kontroll", price: 25 },
  { title: "Arvutidiagnostika", price: 35 },
];

function getQuickWorks() {
  try {
    const raw = state.settings.quick_works;
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) return parsed;
    }
  } catch (_) {}
  return DEFAULT_QUICK_WORKS;
}

const state = {
  today: "",
  settings: {},
  theme: localStorage.getItem("sto_theme") || "dark",
  operator: "worker", // always taken from the server session (/api/me), never from browser storage
  pinIsDefault: false,
  ordersView: "active",
  ordersDate: "",
  weekStart: "",
  archiveQuery: "",
  archiveMonth: "",
  archiveLimit: 24,
  partsFilter: "all",
  reportPreset: "today",
  currentOrderId: null,
  currentVehicleId: null,
  newOrderWorks: [],
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatPlateInput(val) {
  const cleaned = String(val || "").trim().toUpperCase();
  const compact = cleaned.replace(/\s+/g, "");
  const m = compact.match(/^(\d{1,4})([A-Z]{2,3})$/);
  return m ? `${m[1]} ${m[2]}` : cleaned;
}

function money(val) {
  const n = Number(val || 0);
  return `${n.toLocaleString("et-EE", { minimumFractionDigits: 0, maximumFractionDigits: 2 })} €`;
}

function fmtDate(iso) {
  if (!iso) return "";
  const m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})/);
  return m ? `${m[3]}.${m[2]}.${m[1]}` : String(iso);
}

function roleLabel(role) {
  if (role === "owner") return state.settings.owner_name || "Omanik";
  return state.settings.worker_name || "Töötaja";
}

function showToast(msg, persistent = false) {
  const el = $("#toast");
  clearTimeout(showToast._t);
  if (persistent) {
    el.innerHTML = `<div style="display:flex;align-items:center;gap:12px;max-width:420px;"><span>${esc(msg)}</span><button type="button" class="btn btn-primary btn-sm" id="btnToastOk">OK</button></div>`;
    $("#btnToastOk").onclick = () => {
      el.hidden = true;
    };
    el.hidden = false;
    return;
  }
  el.textContent = msg;
  el.hidden = false;
  showToast._t = setTimeout(() => {
    el.hidden = true;
  }, 3200);
}

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function api(url, options = {}) {
  if (window.demoApi) return window.demoApi(url, options); // GitHub Pages demo: in-browser fake backend
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    credentials: "same-origin",
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 403 && state.operator === "owner") {
      await syncRole(); // the owner session expired: drop back to the worker view
    }
    throw new ApiError(data.error || `Viga ${res.status}`, res.status);
  }
  return data;
}

// Surface any failed action as a toast instead of failing silently in the console.
window.addEventListener("unhandledrejection", (event) => {
  event.preventDefault();
  showToast(event.reason?.message || "Midagi läks valesti");
});

async function copyText(text) {
  if (!text) return false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (_) {}
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.style.position = "fixed";
  ta.style.left = "-9999px";
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch (_) {}
  document.body.removeChild(ta);
  return ok;
}

async function openPartsSearch(plate, vin = "") {
  const queryValue = (vin && vin.trim()) || (plate && plate.trim()) || "";
  const copied = await copyText(queryValue);
  let url = (state.settings.parts_site_url || "https://aeromotors.ee/").trim();
  url = url
    .replace(/\{plate\}/gi, encodeURIComponent(plate || ""))
    .replace(/\{vin\}/gi, encodeURIComponent(vin || plate || ""));
  if (!/^https?:\/\//i.test(url)) url = "https://" + url;
  showToast(
    copied
      ? `Kopeeritud: ${queryValue} — avame ${state.settings.parts_site_name || "varuosade lehe"}`
      : `Avame ${state.settings.parts_site_name || "varuosade lehe"}`
  );
  window.open(url, "_blank", "noopener");
}

async function openMntLookup(plate) {
  const clean = (plate || "").trim();
  const copied = await copyText(clean);
  const url = (state.settings.mnt_site_url || "https://eteenindus.mnt.ee/public/soidukTaustakontroll.jsf").trim();
  showToast(copied ? `Reg-nr ${clean} kopeeritud — avame Transpordiameti kontrolli` : "Avame Transpordiameti kontrolli");
  window.open(url, "_blank", "noopener");
}

function buildClientMessage(order) {
  const total = money(order.grand_total);
  return `Tere! Teie auto ${order.plate} (${order.make_model || "auto"}) on valmis, võite järele tulla. Kokku: ${total}.`;
}

function normalizePhoneForWa(phone) {
  return String(phone || "").replace(/[^\d]/g, "");
}

function openModal(id) {
  $(`#${id}`).hidden = false;
}

function closeModal(id) {
  $(`#${id}`).hidden = true;
}

function applyTheme() {
  document.documentElement.setAttribute("data-theme", state.theme);
  const btn = $("#btnThemeToggle");
  if (btn) {
    btn.textContent = state.theme === "light" ? "🌙" : "☀️";
  }
}

function applyOperatorMode() {
  const workerName = state.settings.worker_name || "Töötaja";
  const ownerName = state.settings.owner_name || "Omanik";
  $("#opBtnWorker").textContent = workerName;
  $("#opBtnOwner").textContent = ownerName;
  $("#opBtnWorker").classList.toggle("active", state.operator === "worker");
  $("#opBtnOwner").classList.toggle("active", state.operator === "owner");

  const isWorker = state.operator === "worker";
  const reportsTabBtn = document.querySelector('.tab[data-tab="reports"]');
  if (reportsTabBtn) reportsTabBtn.hidden = isWorker;

  if (isWorker && $(".tab.active")?.dataset.tab === "reports") {
    $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === "orders"));
    $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === "tab-orders"));
  }

  const settingsCard = $("#settingsCard");
  if (settingsCard) settingsCard.hidden = isWorker;

  const statsBtn = $("#btnOpenStats");
  if (statsBtn) statsBtn.hidden = isWorker;

  const pinWarning = $("#pinWarning");
  if (pinWarning) pinWarning.hidden = isWorker || !state.pinIsDefault;
}

// The role lives on the server (HttpOnly session cookie). The browser only mirrors it.
async function syncRole() {
  const previous = state.operator;
  const me = await api("/api/me");
  state.operator = me.role;
  state.pinIsDefault = Boolean(me.pin_is_default);
  if (previous === "owner" && me.role === "worker") {
    showToast("Omaniku sessioon aegus — sisesta PIN uuesti");
    state.settings = await api("/api/settings");
  }
  applyOperatorMode();
  return previous !== me.role;
}

function askOwnerPin() {
  return new Promise((resolve) => {
    const form = $("#pinForm");
    const input = $("#pinInput");
    form.reset();
    $("#pinError").textContent = "";
    openModal("pinModal");
    input.focus();
    const finish = (value) => {
      form.onsubmit = null;
      $("#btnPinCancel").onclick = null;
      closeModal("pinModal");
      resolve(value);
    };
    $("#btnPinCancel").onclick = () => finish(null);
    form.onsubmit = async (event) => {
      event.preventDefault();
      try {
        await api("/api/login", { method: "POST", body: JSON.stringify({ pin: input.value }) });
        finish(true);
      } catch (err) {
        $("#pinError").textContent = err.message;
        input.select();
      }
    };
  });
}

function updateShiftHint() {
  const owner = state.settings.owner_name || "Omanik";
  const worker = state.settings.worker_name || "Töötaja";
  $("#shiftHint").textContent = `1 tõstuk • Meistrid: ${worker} / ${owner} (teostaja saad määrata igal tellimusel ja tööl)`;
}

async function loadBootstrap() {
  const data = await api("/api/bootstrap");
  state.today = data.today;
  state.settings = data.settings;
  state.operator = data.role;
  state.pinIsDefault = Boolean(data.pin_is_default);
  if (!state.ordersDate) state.ordersDate = data.today;

  $("#serviceTitle").textContent = state.settings.service_name || "Autoteenindus (1 tõstuk)";
  $("#todayLabel").textContent = `Täna: ${fmtDate(data.today)}`;
  $("#filterDate").value = state.ordersDate;

  const workerName = state.settings.worker_name || "Töötaja";
  const ownerName = state.settings.owner_name || "Omanik";
  $("#newOrderMaster").innerHTML = `
    <option value="worker">${esc(workerName)}</option>
    <option value="owner">${esc(ownerName)}</option>
  `;

  fillSettingsForm();
  applyOperatorMode();
  updateShiftHint();
  await Promise.allSettled([loadKpiStrip(), loadOrders(), updatePartsBadge()]);
}

function fillSettingsForm() {
  const form = $("#settingsForm");
  for (const [k, v] of Object.entries(state.settings)) {
    if (form.elements[k]) form.elements[k].value = v;
  }
  renderSettingsQuickWorks();
}

function renderSettingsQuickWorks() {
  const container = $("#settingsQuickWorksList");
  if (!container) return;
  const list = getQuickWorks();
  if (!list.length) {
    container.innerHTML = `<div class="muted">Malle pole veel lisatud.</div>`;
    return;
  }
  container.innerHTML = list
    .map(
      (w, idx) => `
      <div class="item-row">
        <span>${esc(w.title)}</span>
        <div style="display:flex;align-items:center;gap:8px;">
          <strong>${money(w.price)}</strong>
          <button type="button" class="btn btn-danger btn-sm" data-del-quick-work="${idx}">✕</button>
        </div>
      </div>`
    )
    .join("");
}

async function loadKpiStrip() {
  const isOwner = state.operator === "owner";
  const [todayOrders, todayReport, partsToOrder] = await Promise.all([
    api(`/api/orders?date=${encodeURIComponent(state.today)}`),
    // Revenue is owner-only on the server, so the worker view never even requests it.
    isOwner ? api(`/api/reports?from=${encodeURIComponent(state.today)}&to=${encodeURIComponent(state.today)}`) : null,
    api("/api/parts?status=to_order&active=1"),
  ]);
  const onLift = todayOrders.find((o) => o.status === "on_lift") || null;
  const partsCount = partsToOrder.length;
  const completedToday = todayOrders.filter((o) => o.status === "completed").length;

  $("#kpiStrip").innerHTML = `
    <div class="kpi-card ${onLift ? "kpi-amber" : "kpi-green"}">
      <div class="kpi-label">Tõstuk nr 1</div>
      <div class="kpi-value">${onLift ? esc(onLift.plate) : "Vaba"}</div>
      <div class="kpi-sub">${onLift ? esc(roleLabel(onLift.master_role)) + " • " + esc(onLift.make_model || "Auto") : "Valmis vastuvõtuks"}</div>
    </div>
    <div class="kpi-card kpi-blue">
      <div class="kpi-label">Tänased autod</div>
      <div class="kpi-value">${todayOrders.length}</div>
      <div class="kpi-sub">Väljastatud: ${completedToday}</div>
    </div>
    <div class="kpi-card ${partsCount > 0 ? "kpi-red" : "kpi-green"}">
      <div class="kpi-label">Tellida varuosi</div>
      <div class="kpi-value">${partsCount}</div>
      <div class="kpi-sub">${partsCount > 0 ? "Ootab tellimist" : "Kõik tellitud"}</div>
    </div>
    ${
      isOwner
        ? `<div class="kpi-card kpi-green">
            <div class="kpi-label">Tänane käive</div>
            <div class="kpi-value">${money(todayReport.total_revenue)}</div>
            <div class="kpi-sub">Tööd + varuosad</div>
          </div>`
        : ""
    }
  `;
}

async function updatePartsBadge() {
  const [parts, debts] = await Promise.all([
    api("/api/parts?status=to_order&active=1"),
    api("/api/orders?status=unpaid"),
  ]);
  const badge = $("#partsBadge");
  if (parts.length > 0) {
    badge.textContent = String(parts.length);
    badge.hidden = false;
  } else {
    badge.hidden = true;
  }

  const debtsBadge = $("#debtsBadge");
  if (debtsBadge) {
    if (debts.length > 0) {
      debtsBadge.textContent = String(debts.length);
      debtsBadge.hidden = false;
    } else {
      debtsBadge.hidden = true;
    }
  }
}

function addDaysIso(iso, days) {
  const [y, m, d] = iso.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + days));
  return dt.toISOString().slice(0, 10);
}

const WEEKDAY_ET = ["P", "E", "T", "K", "N", "R", "L"];

function weekdayLabel(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return WEEKDAY_ET[dt.getUTCDay()];
}

async function loadOrders() {
  if (state.ordersView === "week") {
    const start = state.weekStart || state.today;
    const end = addDaysIso(start, 6);
    const orders = await api(`/api/orders?from=${encodeURIComponent(start)}&to=${encodeURIComponent(end)}`);
    renderLiftBanner(orders);
    renderWeekCalendar(orders, start, end);
    return;
  }

  let url = "/api/orders?status=active";
  if (state.ordersView === "unpaid") {
    url = "/api/orders?status=unpaid";
  } else if (state.ordersView === "date") {
    url = `/api/orders?date=${encodeURIComponent(state.ordersDate || state.today)}`;
  } else if (state.ordersView === "all") {
    url = "/api/orders?status=all";
  }

  let orders = await api(url);
  renderLiftBanner(orders);
  if (state.ordersView === "all") {
    orders = filterAndSortArchive(orders);
  }
  renderOrdersList(orders);
}

const MONTHS_ET = [
  "Jaanuar", "Veebruar", "Märts", "Aprill", "Mai", "Juuni",
  "Juuli", "August", "September", "Oktoober", "November", "Detsember",
];

function populateArchiveMonths(orders) {
  const select = $("#archiveMonth");
  if (!select) return;
  const months = Array.from(
    new Set(orders.map((o) => String(o.scheduled_date || "").slice(0, 7)).filter((m) => /^\d{4}-\d{2}$/.test(m)))
  ).sort((a, b) => b.localeCompare(a));

  select.innerHTML =
    `<option value="">Kõik kuud</option>` +
    months
      .map((m) => {
        const [y, mm] = m.split("-");
        const label = `${MONTHS_ET[Number(mm) - 1] || mm} ${y}`;
        return `<option value="${m}" ${state.archiveMonth === m ? "selected" : ""}>${esc(label)}</option>`;
      })
      .join("");
}

function filterAndSortArchive(orders) {
  populateArchiveMonths(orders);
  const q = state.archiveQuery.trim().toLowerCase();
  const month = state.archiveMonth.trim();
  const filtered = orders.filter((o) => {
    if (month && !String(o.scheduled_date || "").startsWith(month)) return false;
    if (!q) return true;
    const hay = [o.plate, o.make_model, o.last_name, o.first_name, o.phone, o.complaint]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    return hay.includes(q);
  });
  // Newest first in archive
  filtered.sort((a, b) =>
    `${b.scheduled_date} ${b.scheduled_time}`.localeCompare(`${a.scheduled_date} ${a.scheduled_time}`) || b.id - a.id
  );
  return filtered;
}

function formatTimeRange(timeStr, durationHours) {
  const dur = Math.max(1, Number(durationHours || 1));
  if (dur <= 1) return timeStr || "09:00";
  const [h, m] = String(timeStr || "09:00").split(":").map(Number);
  const endH = Math.min(23, (h || 9) + dur);
  return `${timeStr}–${String(endH).padStart(2, "0")}:${String(m || 0).padStart(2, "0")}`;
}

function renderWeekCalendar(orders, startIso, endIso) {
  const container = $("#ordersList");
  const days = Array.from({ length: 7 }, (_, i) => addDaysIso(startIso, i));
  const hours = [8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20];

  const byDayHour = {};
  const countByDay = {};
  for (const d of days) {
    byDayHour[d] = {};
    countByDay[d] = 0;
    for (const h of hours) byDayHour[d][h] = [];
  }
  for (const o of orders) {
    if (!byDayHour[o.scheduled_date]) continue;
    countByDay[o.scheduled_date]++;
    const hRaw = Number(String(o.scheduled_time || "09:00").split(":")[0]);
    const startH = Math.min(20, Math.max(8, Number.isFinite(hRaw) ? hRaw : 9));
    const dur = Math.max(1, Math.min(12, Number(o.duration_hours || 1)));
    for (let offset = 0; offset < dur; offset++) {
      const slotH = startH + offset;
      if (byDayHour[o.scheduled_date][slotH]) {
        byDayHour[o.scheduled_date][slotH].push({ order: o, isCont: offset > 0 });
      }
    }
  }

  container.innerHTML = `
    <div class="week-nav">
      <button type="button" class="btn btn-secondary btn-sm" id="btnPrevWeek">← Eelmine nädal</button>
      <strong>${esc(fmtDate(startIso))} — ${esc(fmtDate(endIso))}</strong>
      <div style="display:flex;gap:6px;">
        <button type="button" class="btn btn-secondary btn-sm" id="btnThisWeek">Täna</button>
        <button type="button" class="btn btn-secondary btn-sm" id="btnNextWeek">Järgmine nädal →</button>
      </div>
    </div>
    <div class="week-legend">
      <span><span class="week-free-tag">+ Vaba</span> = vaba aken (kliki uue auto lisamiseks)</span>
      <span><strong style="color:var(--primary);">■</strong> = broneeritud / töös (mitmetunnised tööd hõivavad järjest mitu tundi)</span>
    </div>
    <div class="week-grid">
      ${days
        .map((d) => {
          const dayCount = countByDay[d];
          return `
            <div class="week-day ${d === state.today ? "is-today" : ""}">
              <div class="week-day-head">
                <span>${esc(weekdayLabel(d))} ${esc(fmtDate(d).slice(0, 5))}</span>
                <span class="pill" style="font-size:10px;padding:2px 6px;">${dayCount ? `${dayCount} tk` : "Vaba"}</span>
              </div>
              ${hours
                .map((h) => {
                  const hh = `${String(h).padStart(2, "0")}:00`;
                  const entries = byDayHour[d][h];
                  if (entries.length) {
                    return entries
                      .map(({ order: o, isCont }) => {
                        if (isCont) {
                          return `
                            <div class="week-slot week-slot-cont status-${esc(o.status)}" data-open-order="${o.id}" title="${esc(o.plate)} (jätkub)">
                              <div style="display:flex;justify-content:space-between;gap:4px;">
                                <span>↳ ${hh}</span>
                                <strong>${esc(o.plate)}</strong>
                              </div>
                            </div>`;
                        }
                        return `
                        <div class="week-slot status-${esc(o.status)}" data-open-order="${o.id}" title="${esc(o.complaint || o.make_model || "")}">
                          <div style="display:flex;justify-content:space-between;align-items:center;gap:4px;">
                            <strong>${esc(formatTimeRange(o.scheduled_time, o.duration_hours))}</strong>
                            <div style="display:flex;align-items:center;gap:4px;">
                              ${
                                o.status === "paused"
                                  ? `<span style="color:#d8b4fe;font-weight:700;">⏸️ Pausil</span>`
                                  : o.status === "waiting_parts"
                                  ? `<span style="color:#fca5a5;font-weight:700;">Varuosad</span>`
                                  : `<span class="muted">${esc(roleLabel(o.master_role))}</span>`
                              }
                              ${
                                o.status === "scheduled"
                                  ? `<button type="button" class="btn btn-danger btn-sm" style="padding:0 5px;font-size:10px;line-height:16px;" data-cancel-booking="${o.id}" data-cancel-plate="${esc(o.plate)}" title="Tühista broneering ja vabasta aeg">✕</button>`
                                  : ""
                              }
                            </div>
                          </div>
                          <div style="font-weight:800;margin-top:1px;">${esc(o.plate)}</div>
                          <div class="muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(o.make_model || "Auto")}</div>
                        </div>`;
                      })
                      .join("");
                  }
                  return `<button type="button" class="week-free-slot" data-book-date="${d}" data-book-time="${hh}" title="Lisa auto ${esc(fmtDate(d))} kell ${hh}">
                      <span>${hh}</span>
                      <span class="week-free-tag">+ Vaba</span>
                    </button>`;
                })
                .join("")}
            </div>
          `;
        })
        .join("")}
    </div>
  `;

  $("#btnPrevWeek").onclick = () => {
    state.weekStart = addDaysIso(startIso, -7);
    loadOrders();
  };
  $("#btnNextWeek").onclick = () => {
    state.weekStart = addDaysIso(startIso, 7);
    loadOrders();
  };
  $("#btnThisWeek").onclick = () => {
    state.weekStart = state.today;
    loadOrders();
  };
}

function renderLiftBanner(orders) {
  const onLift = orders.find((o) => o.status === "on_lift");
  const pausedList = orders.filter((o) => o.status === "paused");
  const banner = $("#liftBanner");

  const pausedHtml = pausedList.length
    ? `
      <div class="paused-strip">
        <div class="paused-strip-title">⏸️ Pausil — vajab veel lõpetamist (${pausedList.length})</div>
        <div class="paused-items">
          ${pausedList
            .map(
              (p) => `
            <div class="paused-pill-card">
              <span class="plate-badge" style="font-size:13px;padding:2px 7px 2px 3px;cursor:pointer;" data-open-order="${p.id}">${esc(p.plate)}</span>
              <span style="cursor:pointer;" data-open-order="${p.id}"><strong>${esc(p.make_model || "Auto")}</strong>${p.complaint ? ` <span class="muted">• ${esc(p.complaint.slice(0, 42))}${p.complaint.length > 42 ? "…" : ""}</span>` : ""}</span>
              <button type="button" class="btn btn-primary btn-sm" data-quick-status="${p.id}" data-next="on_lift">Tõstukile</button>
            </div>`
            )
            .join("")}
        </div>
      </div>`
    : "";

  if (!onLift) {
    banner.innerHTML =
      `
      <div class="lift-free">
        <span>Tõstuk on hetkel vaba. Valige auto järjekorrast või lisage uus broneering.</span>
        <button class="btn btn-secondary btn-sm" data-new-order>+ Lisa auto</button>
      </div>` + pausedHtml;
    return;
  }
  const clientName = [onLift.last_name, onLift.first_name].filter(Boolean).join(" ") || "Klient märkimata";
  const worksTotal = (onLift.works || []).length;
  const worksDone = (onLift.works || []).filter((w) => w.done).length;
  const pct = worksTotal ? Math.round((worksDone / worksTotal) * 100) : 0;

  banner.innerHTML =
    `
    <div class="lift-card">
      <div style="flex:1;min-width:240px;">
        <div class="lift-live">
          <span class="pulse-dot"></span>
          <span>Praegu tõstukil • ${esc(roleLabel(onLift.master_role))}</span>
        </div>
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <span class="plate-badge">${esc(onLift.plate)}</span>
          <strong style="font-size:16px;">${esc(onLift.make_model || "Auto")}</strong>
          <span class="muted">${esc(clientName)}</span>
        </div>
        ${onLift.complaint ? `<div class="muted" style="margin-top:6px;">${esc(onLift.complaint)}</div>` : ""}
        ${
          worksTotal
            ? `<div class="progress-wrap" style="margin-top:10px;max-width:320px;">
                <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
                <span>Tööd: ${worksDone}/${worksTotal}</span>
              </div>`
            : ""
        }
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button class="btn btn-secondary btn-sm" data-parts-plate="${esc(onLift.plate)}" data-parts-vin="${esc(onLift.vin || "")}">🔍 Varuosad</button>
        <button class="btn btn-secondary btn-sm" data-mnt-plate="${esc(onLift.plate)}">🇪🇪 MNT</button>
        <button class="btn btn-secondary btn-sm" data-quick-status="${onLift.id}" data-next="paused">⏸️ Pausile</button>
        <button class="btn btn-primary btn-sm" data-open-order="${onLift.id}">Ava tööleht (${money(onLift.grand_total)})</button>
      </div>
    </div>
  ` + pausedHtml;
}

function renderOrdersList(orders) {
  const container = $("#ordersList");
  if (!orders.length) {
    container.innerHTML = `<div class="empty-state">Tellimusi ei leitud. Vajutage «+ Uus broneering», et auto lisada.</div>`;
    return;
  }

  const totalCount = orders.length;
  const visible = state.ordersView === "all" ? orders.slice(0, state.archiveLimit) : orders;

  container.innerHTML = visible
    .map((o) => {
      const clientName = [o.last_name, o.first_name].filter(Boolean).join(" ") || "Klient märkimata";
      const partsToOrder = (o.parts || []).filter((p) => p.status === "to_order").length;
      const partsOrdered = (o.parts || []).filter((p) => p.status === "ordered").length;
      const worksTotal = (o.works || []).length;
      const worksDone = (o.works || []).filter((w) => w.done).length;
      const worksPct = worksTotal ? Math.round((worksDone / worksTotal) * 100) : 0;
      const waPhone = normalizePhoneForWa(o.phone);
      const msgText = encodeURIComponent(buildClientMessage(o));

      return `
        <article class="card order-card status-${esc(o.status)}" data-open-order="${o.id}">
          <div class="card-top">
            <div>
              <span class="plate-badge">${esc(o.plate)}</span>
              <div style="margin-top:7px;font-weight:700;font-size:15px;">${esc(o.make_model || "Mark märkimata")}</div>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end;">
              ${o.status === "completed" && o.payment_status === "unpaid" ? `<span class="pill pill-waiting_parts">VÕLG</span>` : ""}
              <span class="pill pill-${esc(o.status)}">${esc(ORDER_STATUS_LABELS[o.status] || o.status)}</span>
            </div>
          </div>

          <div class="card-meta">
            <span>📅 ${esc(fmtDate(o.scheduled_date))} ${esc(formatTimeRange(o.scheduled_time, o.duration_hours))}</span>
            <span class="pill pill-${esc(o.master_role)}">${esc(roleLabel(o.master_role))}</span>
            ${o.mileage ? `<span>🛣️ ${Number(o.mileage).toLocaleString("et-EE")} km</span>` : ""}
          </div>

          <div class="card-meta">
            <span>👤 ${esc(clientName)}</span>
            ${o.phone ? `<a class="phone-link" href="tel:${esc(o.phone)}">📞 ${esc(o.phone)}</a>` : ""}
          </div>

          ${o.complaint ? `<div class="muted">${esc(o.complaint)}</div>` : ""}

          ${
            worksTotal
              ? `<div class="progress-wrap">
                  <div class="progress-track"><div class="progress-fill" style="width:${worksPct}%"></div></div>
                  <span>${worksDone}/${worksTotal}</span>
                </div>`
              : ""
          }

          <div class="card-meta">
            <span>Tööd: ${money(o.works_total)}</span>
            <span>Varuosad: ${money(o.parts_sell_total)}</span>
            <span class="card-total">${money(o.grand_total)}</span>
          </div>

          ${
            partsToOrder || partsOrdered
              ? `<div class="card-meta">
                  ${partsToOrder ? `<span class="pill pill-to_order">Tellida: ${partsToOrder}</span>` : ""}
                  ${partsOrdered ? `<span class="pill pill-ordered">Teel: ${partsOrdered}</span>` : ""}
                </div>`
              : ""
          }

          <div class="card-actions">
            <button class="btn btn-secondary btn-sm" data-parts-plate="${esc(o.plate)}" data-parts-vin="${esc(o.vin || "")}">🔍 Varuosad</button>
            <button class="btn btn-secondary btn-sm" data-mnt-plate="${esc(o.plate)}">🇪🇪 MNT</button>
            ${
              o.status === "scheduled" || o.status === "paused" || o.status === "waiting_parts"
                ? `<button class="btn btn-primary btn-sm" data-quick-status="${o.id}" data-next="on_lift">Tõstukile</button>`
                : ""
            }
            ${
              o.status === "scheduled"
                ? `<button class="btn btn-danger btn-sm" data-cancel-booking="${o.id}" data-cancel-plate="${esc(o.plate)}">✕ Tühista</button>`
                : ""
            }
            ${
              o.status === "on_lift"
                ? `
                  <button class="btn btn-secondary btn-sm" data-quick-status="${o.id}" data-next="paused">⏸️ Pausile</button>
                  <button class="btn btn-secondary btn-sm" data-quick-status="${o.id}" data-next="ready">Valmis</button>
                `
                : ""
            }
            ${
              o.status === "ready"
                ? `
                  <button class="btn btn-secondary btn-sm" data-notify-order="${o.id}">💬 Teavita</button>
                  <button class="btn btn-primary btn-sm" data-quick-status="${o.id}" data-next="completed">Väljasta auto</button>
                `
                : ""
            }
            ${
              o.status === "completed" && o.payment_status === "unpaid"
                ? `<button class="btn btn-primary btn-sm" data-accept-payment="${o.id}">💶 Võta makse vastu</button>`
                : ""
            }
          </div>
        </article>
      `;
    })
    .join("");

  if (state.ordersView === "all" && totalCount > visible.length) {
    container.innerHTML += `
      <div style="grid-column:1 / -1;text-align:center;margin-top:6px;">
        <button type="button" class="btn btn-secondary" id="btnArchiveMore">
          Näita veel (${visible.length} / ${totalCount})
        </button>
      </div>
    `;
    $("#btnArchiveMore").onclick = () => {
      state.archiveLimit += 24;
      loadOrders();
    };
  }
}

function compressImageToDataUrl(file, maxDim = 1280) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Faili lugemine ebaõnnestus"));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("Vigane pilt"));
      img.onload = () => {
        const scale = Math.min(1, maxDim / Math.max(img.width, img.height));
        const w = Math.round(img.width * scale);
        const h = Math.round(img.height * scale);
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, w, h);
        resolve(canvas.toDataURL("image/jpeg", 0.82));
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

async function openOrderDetail(orderId) {
  state.currentOrderId = orderId;
  const o = await api(`/api/orders/${orderId}`);
  const clientName = [o.last_name, o.first_name].filter(Boolean).join(" ") || "Klient märkimata";
  $("#detailTitle").innerHTML = `<span class="plate-badge">${esc(o.plate)}</span> ${esc(o.make_model || "")}`;
  $("#detailSubtitle").textContent = `${clientName}${o.phone ? " • " + o.phone : ""}${o.vin ? " • VIN: " + o.vin : ""}`;

  const workerName = state.settings.worker_name || "Töötaja";
  const ownerName = state.settings.owner_name || "Omanik";
  const waPhone = normalizePhoneForWa(o.phone);
  const msgText = encodeURIComponent(buildClientMessage(o));

  $("#orderDetailBody").innerHTML = `
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
      <button class="btn btn-primary btn-sm" id="btnDetailSearchParts">🔍 Otsi varuosi (nr)</button>
      ${o.vin ? `<button class="btn btn-secondary btn-sm" id="btnDetailSearchVin">🔍 VIN järgi</button>` : ""}
      <button class="btn btn-secondary btn-sm" id="btnDetailMnt">🇪🇪 MNT kontroll</button>
      <button class="btn btn-secondary btn-sm" id="btnDetailNotify">💬 Teavita (WA / Viber / TG)</button>
      <button class="btn btn-secondary btn-sm" id="btnDetailOpenVehicle">🚘 Auto kaart</button>
      <button class="btn btn-danger btn-sm" id="btnDeleteOrder" style="margin-left:auto;">${o.status === "scheduled" ? "✕ Tühista broneering" : "Kustuta tellimus"}</button>
    </div>

    ${
      o.next_visit_notes
        ? `<div class="alert-next-visit"><strong>Märkus järgmiseks korraks:</strong> ${esc(o.next_visit_notes)}</div>`
        : ""
    }

    <form id="orderMetaForm" class="form-stack">
      <div class="form-row">
        <label class="field">
          <span>Tellimuse staatus</span>
          <select name="status" class="input">
            ${Object.entries(ORDER_STATUS_LABELS)
              .map(([k, lbl]) => `<option value="${k}" ${o.status === k ? "selected" : ""}>${lbl}</option>`)
              .join("")}
          </select>
        </label>
        <label class="field">
          <span>Vastutav meister</span>
          <select name="master_role" class="input">
            <option value="worker" ${o.master_role === "worker" ? "selected" : ""}>${esc(workerName)}</option>
            <option value="owner" ${o.master_role === "owner" ? "selected" : ""}>${esc(ownerName)}</option>
          </select>
        </label>
      </div>
      <div class="form-row">
        <label class="field">
          <span>Kuupäev</span>
          <input type="date" name="scheduled_date" class="input" value="${esc(o.scheduled_date)}" />
        </label>
        <div class="form-row" style="gap:6px;">
          <label class="field">
            <span>Kellaaeg</span>
            <input type="time" name="scheduled_time" class="input" value="${esc(o.scheduled_time)}" />
          </label>
          <label class="field">
            <span>Kestus</span>
            <select name="duration_hours" class="input">
              ${[1, 2, 3, 4, 5, 6, 8]
                .map((h) => `<option value="${h}" ${Number(o.duration_hours || 1) === h ? "selected" : ""}>${h === 1 ? "1 tund" : `${h} tundi`}</option>`)
                .join("")}
            </select>
          </label>
        </div>
      </div>
      <div class="form-row">
        <label class="field">
          <span>Läbisõit (km)</span>
          <input type="number" name="mileage" class="input" value="${o.mileage ?? ""}" min="0" placeholder="185400" />
        </label>
        <label class="field">
          <span>Soovitused järgmiseks külastuseks</span>
          <input type="text" name="next_visit_notes" class="input" value="${esc(o.next_visit_notes || "")}" placeholder="Nt: 5000 km pärast tagaklotsid" />
        </label>
      </div>
      <label class="field">
        <span>Pöördumise põhjus / märkused</span>
        <textarea name="complaint" id="detailComplaint" class="input" rows="2">${esc(o.complaint)}</textarea>
      </label>
      <div>
        <button type="submit" class="btn btn-secondary btn-sm">Salvesta andmed</button>
      </div>
    </form>

    <div class="detail-section">
      <h4>Tööd (Kokku: ${money(o.works_total)})</h4>
      <div class="chips-row">
        ${getQuickWorks().map(
          (p) => `<button type="button" class="chip-btn" data-quick-work="${esc(p.title)}" data-quick-price="${p.price}">+ ${esc(p.title)} (${p.price} €)</button>`
        ).join("")}
      </div>
      <div class="item-list">
        ${
          o.works.length
            ? o.works
                .map(
                  (w) => `
            <div class="item-row">
              <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
                <input type="checkbox" ${w.done ? "checked" : ""} data-toggle-work="${w.id}" />
                <span style="${w.done ? "text-decoration:line-through;color:var(--muted);" : ""}">${esc(w.title)}</span>
              </label>
              <div style="display:flex;align-items:center;gap:8px;">
                <select class="input" style="width:auto;padding:4px 8px;font-size:12px;" data-work-role="${w.id}">
                  <option value="worker" ${w.master_role === "worker" ? "selected" : ""}>${esc(workerName)}</option>
                  <option value="owner" ${w.master_role === "owner" ? "selected" : ""}>${esc(ownerName)}</option>
                </select>
                <input type="number" class="input" style="width:82px;padding:4px 7px;font-size:13px;text-align:right;font-weight:700;" min="0" step="any" value="${w.price}" data-work-price="${w.id}" title="Muuda hinda (€)" />
                <span class="muted">€</span>
                <button class="btn btn-danger btn-sm" data-del-work="${w.id}">✕</button>
              </div>
            </div>`
                )
                .join("")
            : `<div class="muted">Töid pole veel lisatud.</div>`
        }
      </div>
      <form id="addWorkForm" class="inline-form">
        <input type="text" name="title" class="input" placeholder="Töö nimetus (nt Piduriklotside vahetus)" required />
        <input type="number" name="price" class="input" placeholder="Hind € (võib hiljem)" min="0" step="any" />
        <select name="master_role" class="input">
          <option value="worker" ${state.operator === "worker" ? "selected" : ""}>${esc(workerName)}</option>
          <option value="owner" ${state.operator === "owner" ? "selected" : ""}>${esc(ownerName)}</option>
        </select>
        <button type="submit" class="btn btn-primary btn-sm">+ Lisa töö</button>
      </form>
    </div>

    <div class="detail-section">
      <h4>Varuosad (Kliendile: ${money(o.parts_sell_total)} • Ostuhind: ${money(o.parts_cost_total)})</h4>
      <div class="item-list">
        ${
          o.parts.length
            ? o.parts
                .map(
                  (p) => `
            <div class="item-row">
              <div>
                <strong>${esc(p.name)}</strong> ${p.article ? `<span class="muted">(${esc(p.article)})</span>` : ""}
                <div class="muted">${p.qty} tk • ost: ${money(p.cost_price)} • müük: ${money(p.sell_price)}</div>
              </div>
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <select class="input" style="width:auto;padding:4px 8px;font-size:12px;" data-part-status="${p.id}">
                  ${Object.entries(PART_STATUS_LABELS)
                    .map(([k, lbl]) => `<option value="${k}" ${p.status === k ? "selected" : ""}>${lbl}</option>`)
                    .join("")}
                </select>
                <button class="btn btn-danger btn-sm" data-del-part="${p.id}">✕</button>
              </div>
            </div>`
                )
                .join("")
            : `<div class="muted">Varuosi pole veel lisatud.</div>`
        }
      </div>
      <form id="addPartForm" class="inline-form-parts">
        <input type="text" name="name" class="input" placeholder="Detail (nt Õlifilter)" required />
        <input type="text" name="article" class="input" placeholder="Tootekood" />
        <input type="number" name="qty" class="input" value="1" min="1" title="Kogus" />
        <input type="number" name="cost_price" class="input" placeholder="Ost €" min="0" step="any" />
        <input type="number" name="sell_price" class="input" placeholder="Kliendile €" min="0" step="any" />
        <button type="submit" class="btn btn-primary btn-sm">+ Detail</button>
      </form>
    </div>

    <div class="detail-section">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:10px;">
        <h4 style="margin:0;">Fotod (${(o.photos || []).length})</h4>
        <label class="btn btn-secondary btn-sm" style="cursor:pointer;">
          📷 Lisa foto
          <input type="file" id="photoFileInput" accept="image/*" capture="environment" hidden />
        </label>
      </div>
      ${
        (o.photos || []).length
          ? `<div class="photo-grid">
              ${o.photos
                .map(
                  (ph) => {
                  const src = ph.data_url || `/uploads/${esc(ph.filename)}`;
                  return `
                <div class="photo-card">
                  <img src="${src}" alt="Foto" data-view-photo="${src}" />
                  <button type="button" class="photo-del" data-del-photo="${ph.id}">✕</button>
                </div>`;
                }
                )
                .join("")}
            </div>`
          : `<div class="muted">Fotosid pole veel lisatud.</div>`
      }
    </div>

    <div class="detail-section" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
      <div>
        <span class="muted">Tellimuse kogusumma</span>
        <strong style="font-size:20px;margin-left:8px;">${money(o.grand_total)}</strong>
      </div>
      ${
        o.status !== "completed"
          ? `<button type="button" class="btn btn-primary" id="btnDetailCheckout">Väljasta auto ja arvelda</button>`
          : o.payment_status === "unpaid"
          ? `<button type="button" class="btn btn-primary" id="btnDetailAcceptPay">💶 Võta makse vastu</button>`
          : `<span class="pill pill-ready">Makstud</span>`
      }
    </div>
  `;

  $("#btnDetailSearchParts").onclick = () => openPartsSearch(o.plate, "");
  if ($("#btnDetailSearchVin")) {
    $("#btnDetailSearchVin").onclick = () => openPartsSearch(o.plate, o.vin);
  }
  $("#btnDetailMnt").onclick = () => openMntLookup(o.plate);
  if ($("#btnDetailNotify")) {
    $("#btnDetailNotify").onclick = () => openNotifyModal(o.id);
  }
  $("#btnDetailOpenVehicle").onclick = () => {
    closeModal("orderDetailModal");
    openVehicleDetail(o.vehicle_id);
  };
  if ($("#btnDetailCheckout")) {
    $("#btnDetailCheckout").onclick = () => {
      closeModal("orderDetailModal");
      openCheckoutModal(o.id, false);
    };
  }
  if ($("#btnDetailAcceptPay")) {
    $("#btnDetailAcceptPay").onclick = () => {
      closeModal("orderDetailModal");
      openCheckoutModal(o.id, true);
    };
  }
  $("#btnDeleteOrder").onclick = async () => {
    if (!confirm("Kas kustutada see tööleht?")) return;
    await api(`/api/orders/${o.id}`, { method: "DELETE" });
    closeModal("orderDetailModal");
    showToast("Tellimus kustutatud");
    await refreshAll();
  };

  $("#orderMetaForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    await api(`/api/orders/${o.id}`, {
      method: "PUT",
      body: JSON.stringify(Object.fromEntries(fd.entries())),
    });
    showToast("Tellimus uuendatud");
    await openOrderDetail(o.id);
    await refreshAll();
  };

  $("#addWorkForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    await api(`/api/orders/${o.id}/works`, {
      method: "POST",
      body: JSON.stringify(Object.fromEntries(fd.entries())),
    });
    await openOrderDetail(o.id);
    await refreshAll();
  };

  $("#addPartForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    await api(`/api/orders/${o.id}/parts`, {
      method: "POST",
      body: JSON.stringify(Object.fromEntries(fd.entries())),
    });
    await openOrderDetail(o.id);
    await refreshAll();
  };

  $("#photoFileInput").onchange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    showToast("Laeme fotot üles...");
    const dataUrl = await compressImageToDataUrl(file);
    await api(`/api/orders/${o.id}/photos`, {
      method: "POST",
      body: JSON.stringify({ data_url: dataUrl }),
    });
    showToast("Foto lisatud");
    await openOrderDetail(o.id);
    await refreshAll();
  };

  openModal("orderDetailModal");
}

async function loadVehicles() {
  const q = $("#vehicleSearchInput").value.trim();
  const list = await api(`/api/vehicles?q=${encodeURIComponent(q)}`);
  const container = $("#vehiclesList");
  if (!list.length) {
    container.innerHTML = `<div class="empty-state">Autosid ei leitud.</div>`;
    return;
  }
  container.innerHTML = list
    .map((v) => {
      const clientName = [v.last_name, v.first_name].filter(Boolean).join(" ") || "Klient märkimata";
      return `
        <article class="card order-card" data-open-vehicle="${v.id}">
          <div class="card-top">
            <span class="plate-badge">${esc(v.plate)}</span>
            <span class="pill">Külastusi: ${v.orders_count || 0}</span>
          </div>
          <div style="font-weight:700;">${esc(v.make_model || "Mark märkimata")}</div>
          <div class="card-meta">
            <span>👤 ${esc(clientName)}${v.client_vehicles_count > 1 ? ` <span class="pill" style="margin-left:4px;">${v.client_vehicles_count} autot</span>` : ""}</span>
            ${v.phone ? `<span>📞 ${esc(v.phone)}</span>` : ""}
          </div>
          ${v.next_visit_notes ? `<div class="alert-next-visit" style="margin:0;padding:6px 9px;font-size:12px;">⚠️ ${esc(v.next_visit_notes)}</div>` : ""}
          ${v.vin ? `<div class="muted">VIN: ${esc(v.vin)}</div>` : ""}
          <div class="card-actions">
            <button class="btn btn-secondary btn-sm" data-parts-plate="${esc(v.plate)}" data-parts-vin="${esc(v.vin || "")}">🔍 Varuosad</button>
            <button class="btn btn-secondary btn-sm" data-mnt-plate="${esc(v.plate)}">🇪🇪 MNT</button>
            <button class="btn btn-primary btn-sm" data-book-vehicle="${v.id}">+ Broneeri</button>
          </div>
        </article>
      `;
    })
    .join("");
}

async function openVehicleDetail(vehicleId) {
  state.currentVehicleId = vehicleId;
  const v = await api(`/api/vehicles/${vehicleId}`);
  const clientName = [v.last_name, v.first_name].filter(Boolean).join(" ") || "Klient märkimata";
  $("#vehicleDetailTitle").innerHTML = `<span class="plate-badge">${esc(v.plate)}</span> ${esc(v.make_model || "")}`;
  $("#vehicleDetailSubtitle").textContent = `${clientName}${v.phone ? " • " + v.phone : ""}`;

  $("#vehicleDetailBody").innerHTML = `
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
      <button class="btn btn-primary btn-sm" id="btnVehSearchParts">🔍 Otsi varuosi</button>
      <button class="btn btn-secondary btn-sm" id="btnVehMnt">🇪🇪 MNT kontroll</button>
      <button class="btn btn-secondary btn-sm" id="btnVehNewOrder">+ Uus broneering</button>
      <button class="btn btn-secondary btn-sm" id="btnVehAddSecondCar">+ Lisa kliendile teine auto</button>
      ${state.operator === "owner" ? `<button class="btn btn-danger btn-sm" id="btnDeleteVehicle" style="margin-left:auto;">🗑️ Kustuta auto</button>` : ""}
    </div>

    ${
      v.other_vehicles && v.other_vehicles.length
        ? `<div class="busy-slots-box" style="margin-bottom:12px;">
            <strong>Selle kliendi teised autod:</strong>
            <div class="busy-chips">
              ${v.other_vehicles
                .map(
                  (ov) => `<button type="button" class="chip-btn" data-open-vehicle="${ov.id}">${esc(ov.plate)} (${esc(ov.make_model || "Auto")})</button>`
                )
                .join("")}
            </div>
          </div>`
        : ""
    }

    <form id="editVehicleForm" class="form-stack">
      <div class="form-row">
        <label class="field">
          <span>Reg-number *</span>
          <input type="text" name="plate" class="input plate-input" value="${esc(v.plate)}" required />
        </label>
        <label class="field">
          <span>Mark / mudel</span>
          <input type="text" name="make_model" class="input" value="${esc(v.make_model)}" />
        </label>
      </div>
      <div class="form-row">
        <label class="field">
          <span>Perekonnanimi</span>
          <input type="text" name="last_name" class="input" value="${esc(v.last_name)}" />
        </label>
        <label class="field">
          <span>Eesnimi</span>
          <input type="text" name="first_name" class="input" value="${esc(v.first_name)}" />
        </label>
      </div>
      <div class="form-row">
        <label class="field">
          <span>Telefon</span>
          <input type="tel" name="phone" class="input" value="${esc(v.phone)}" />
        </label>
        <label class="field">
          <span>VIN</span>
          <input type="text" name="vin" class="input" value="${esc(v.vin)}" />
        </label>
      </div>
      <label class="field">
        <span>Soovitused järgmiseks külastuseks</span>
        <input type="text" name="next_visit_notes" class="input" value="${esc(v.next_visit_notes || "")}" placeholder="Nt: 5000 km pärast tagapidurid" />
      </label>
      <div>
        <button type="submit" class="btn btn-secondary btn-sm">Salvesta auto ja kliendi andmed</button>
      </div>
    </form>

    <div class="detail-section">
      <h4>Remondiajalugu (${v.orders.length})</h4>
      <div class="item-list">
        ${
          v.orders.length
            ? v.orders
                .map(
                  (o) => `
            <div class="item-row" style="cursor:pointer;" data-open-order-from-veh="${o.id}">
              <div>
                <strong>${esc(fmtDate(o.scheduled_date))} ${esc(o.scheduled_time)}</strong>
                ${o.mileage ? `<span class="muted">• ${Number(o.mileage).toLocaleString("et-EE")} km</span>` : ""}
                <span class="pill pill-${esc(o.status)}" style="margin-left:6px;">${esc(ORDER_STATUS_LABELS[o.status] || o.status)}</span>
                <div class="muted">${esc(o.complaint || "Kirjeldus puudub")}</div>
                <div class="muted">Tööd: ${o.works.map((w) => esc(w.title)).join(", ") || "—"}</div>
              </div>
              <strong>${money(o.grand_total)}</strong>
            </div>`
                )
                .join("")
            : `<div class="muted">Remondiajalugu on tühi.</div>`
        }
      </div>
    </div>
  `;

  $("#btnVehSearchParts").onclick = () => openPartsSearch(v.plate, v.vin);
  $("#btnVehMnt").onclick = () => openMntLookup(v.plate);
  $("#btnVehNewOrder").onclick = () => {
    closeModal("vehicleDetailModal");
    openNewOrderModalPrefilled(v);
  };
  $("#btnVehAddSecondCar").onclick = () => {
    closeModal("vehicleDetailModal");
    openNewOrderModalPrefilled(null, null, {
      client_id: v.client_id,
      last_name: v.last_name,
      first_name: v.first_name,
      phone: v.phone,
    });
  };
  if ($("#btnDeleteVehicle")) $("#btnDeleteVehicle").onclick = async () => {
    if (!confirm(`Kas kustutada auto ${v.plate} nimekirjast? Kustub ka selle auto remondiajalugu.`)) return;
    await api(`/api/vehicles/${v.id}`, { method: "DELETE" });
    closeModal("vehicleDetailModal");
    showToast(`Auto ${v.plate} kustutatud`);
    await refreshAll();
  };
  $("#editVehicleForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    await api(`/api/vehicles/${v.id}`, {
      method: "PUT",
      body: JSON.stringify(Object.fromEntries(fd.entries())),
    });
    showToast("Andmed uuendatud");
    await openVehicleDetail(v.id);
    await refreshAll();
  };

  openModal("vehicleDetailModal");
}

async function loadPartsBoard() {
  const parts = await api(`/api/parts?status=${encodeURIComponent(state.partsFilter)}&active=1`);
  const container = $("#partsBoard");
  if (!parts.length) {
    container.innerHTML = `<div class="empty-state">Valitud filtriga varuosi ei leitud.</div>`;
    return;
  }
  container.innerHTML = parts
    .map((p) => {
      const nextStatus = PART_NEXT_STATUS[p.status];
      const nextLabel = nextStatus ? PART_STATUS_LABELS[nextStatus] : "";
      return `
        <div class="part-row">
          <div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="plate-badge">${esc(p.plate)}</span>
              <strong>${esc(p.name)}</strong>
              ${p.article ? `<span class="muted">(${esc(p.article)})</span>` : ""}
              <span class="pill pill-${esc(p.status)}">${esc(PART_STATUS_LABELS[p.status] || p.status)}</span>
            </div>
            <div class="muted" style="margin-top:4px;">
              ${esc(p.make_model || "Auto")} • ${p.qty} tk • Ost: ${money(p.cost_price)} • Kliendile: ${money(p.sell_price)}
            </div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button class="btn btn-secondary btn-sm" data-parts-plate="${esc(p.plate)}" data-parts-vin="${esc(p.vin || "")}">🔍 Otsi</button>
            <button class="btn btn-secondary btn-sm" data-open-order="${p.order_id}">Tellimus</button>
            ${
              nextStatus
                ? `<button class="btn btn-primary btn-sm" data-advance-part="${p.id}" data-next="${nextStatus}">→ ${esc(nextLabel)}</button>`
                : ""
            }
          </div>
        </div>
      `;
    })
    .join("");
}

function getPresetDates(preset) {
  const now = new Date();
  const toIso = (d) => d.toISOString().slice(0, 10);
  const end = toIso(now);
  if (preset === "today") return [end, end];
  if (preset === "week") {
    const start = new Date(now);
    start.setDate(start.getDate() - 6);
    return [toIso(start), end];
  }
  if (preset === "month") {
    const start = new Date(now.getFullYear(), now.getMonth(), 1);
    return [toIso(start), end];
  }
  return [$("#reportFrom").value || end, $("#reportTo").value || end];
}

async function loadReports() {
  const [from, to] = getPresetDates(state.reportPreset);
  $("#reportFrom").value = from;
  $("#reportTo").value = to;
  const r = await api(`/api/reports?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
  const workerName = state.settings.worker_name || "Töötaja";
  const ownerName = state.settings.owner_name || "Omanik";
  const hideOwnerProfit = state.operator === "worker";

  const totalBar = r.worker_works_sum + r.owner_works_sum + r.parts_sell;
  if (totalBar > 0 && !hideOwnerProfit) {
    const wPct = Math.round((r.worker_works_sum / totalBar) * 100);
    const oPct = Math.round((r.owner_works_sum / totalBar) * 100);
    const pPct = Math.max(0, 100 - wPct - oPct);
    $("#reportVisualBar").innerHTML = `
      <div class="split-bar">
        <div class="split-seg-worker" style="width:${wPct}%"></div>
        <div class="split-seg-owner" style="width:${oPct}%"></div>
        <div class="split-seg-parts" style="width:${pPct}%"></div>
      </div>
      <div class="split-legend">
        <span><i class="legend-dot" style="background:#38bdf8;"></i>${esc(workerName)} (${wPct}%)</span>
        <span><i class="legend-dot" style="background:#f59e0b;"></i>${esc(ownerName)} (${oPct}%)</span>
        <span><i class="legend-dot" style="background:#22c55e;"></i>Varuosad (${pPct}%)</span>
      </div>
    `;
  } else {
    $("#reportVisualBar").innerHTML = "";
  }

  $("#reportSummary").innerHTML = `
    <div class="stat-box">
      <div class="stat-label">Tellimusi kokku</div>
      <div class="stat-val">${r.orders_total}</div>
      <div class="stat-sub">Väljastatud: ${r.orders_completed}</div>
    </div>
    <div class="stat-box">
      <div class="stat-label">Tööd: ${esc(workerName)}</div>
      <div class="stat-val">${money(r.worker_works_sum)}</div>
      <div class="stat-sub">Töötasu (${r.worker_percent}%): <strong>${money(r.worker_payout)}</strong></div>
    </div>
    ${
      hideOwnerProfit
        ? ""
        : `
      <div class="stat-box">
        <div class="stat-label">Tööd: ${esc(ownerName)}</div>
        <div class="stat-val">${money(r.owner_works_sum)}</div>
        <div class="stat-sub">Töid: ${r.owner_works_count}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Varuosad (müük)</div>
        <div class="stat-val">${money(r.parts_sell)}</div>
        <div class="stat-sub">Ost: ${money(r.parts_cost)} • Kasum: ${money(r.parts_profit)}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Kogukäive</div>
        <div class="stat-val">${money(r.total_revenue)}</div>
        <div class="stat-sub">Tööd + varuosad</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Omaniku tulem</div>
        <div class="stat-val" style="color:var(--success);">${money(r.owner_net)}</div>
        <div class="stat-sub">Pärast töötasu ja varuosade ostu</div>
      </div>
    `
    }
    ${
      r.unpaid_total > 0
        ? `<div class="stat-box" style="border-color:rgba(239,68,68,0.45);">
            <div class="stat-label">Võlgu (maksmata)</div>
            <div class="stat-val" style="color:var(--danger);">${money(r.unpaid_total)}</div>
            <div class="stat-sub">Kliendid maksavad hiljem</div>
          </div>`
        : ""
    }
  `;
}

function timeToMin(hhmm) {
  const [h, m] = String(hhmm || "00:00").split(":").map(Number);
  return (h || 0) * 60 + (m || 0);
}

async function loadBusySlotsForNewOrder() {
  const box = $("#newOrderDayBusy");
  if (!box) return;
  const dateStr = $("#newOrderDate").value || state.today;
  const selectedTime = $("#newOrderTime").value || "09:00";
  const selectedStart = timeToMin(selectedTime);
  const selectedDur = Math.max(1, Number($("#newOrderDuration")?.value || 1));
  const selectedEnd = selectedStart + selectedDur * 60;

  const list = await api(`/api/orders?date=${encodeURIComponent(dateStr)}`);
  if (!list.length) {
    box.innerHTML = `<span class="muted">📅 ${esc(fmtDate(dateStr))}: sellel päeval pole veel ühtegi broneeringut (täiesti vaba).</span>`;
    return;
  }

  const overlaps = (o) => {
    const oStart = timeToMin(o.scheduled_time);
    const oEnd = oStart + Math.max(1, Number(o.duration_hours || 1)) * 60;
    return selectedStart < oEnd && oStart < selectedEnd;
  };
  const hasConflict = list.some(overlaps);
  box.innerHTML = `
    <div>
      <strong>📅 ${esc(fmtDate(dateStr))} broneeritud ajad (${list.length}):</strong>
      ${hasConflict ? `<span style="color:#fca5a5;margin-left:6px;">⚠️ Valitud ajavahemik kattub olemasoleva broneeringuga!</span>` : ""}
    </div>
    <div class="busy-chips">
      ${list
        .map((o) => {
          const isConflict = overlaps(o);
          return `<span class="busy-chip ${isConflict ? "conflict" : ""}">${esc(formatTimeRange(o.scheduled_time, o.duration_hours))} • ${esc(o.plate)} (${esc(roleLabel(o.master_role))})</span>`;
        })
        .join("")}
    </div>
  `;
}

function openNewOrderModalPrefilled(vehicle = null, presetDate = null, clientOnly = null, presetTime = null) {
  const form = $("#newOrderForm");
  form.reset();
  $("#newOrderClientId").value = "";
  $("#clientMatchHint").hidden = true;
  $("#plateLookupHint").textContent = "";
  $("#newOrderNextVisitAlert").hidden = true;
  $("#newOrderDate").value = presetDate || state.today;
  const now = new Date();
  const hh = String(now.getHours()).padStart(2, "0");
  const mm = String(now.getMinutes()).padStart(2, "0");
  const timeVal = presetTime || `${hh}:${mm}`;
  $("#newOrderTime").value = timeVal;

  $("#newOrderMaster").value = state.operator || "worker";

  state.newOrderWorks = [];
  $("#newOrderQuickWorks").innerHTML = getQuickWorks().map(
    (p, idx) => `<button type="button" class="chip-btn" data-new-work-idx="${idx}">+ ${esc(p.title)} (${p.price} €)</button>`
  ).join("");

  if (clientOnly) {
    $("#newOrderClientId").value = clientOnly.client_id || "";
    $("#newOrderLastName").value = clientOnly.last_name || "";
    $("#newOrderFirstName").value = clientOnly.first_name || "";
    $("#newOrderPhone").value = clientOnly.phone || "";
    $("#plateLookupHint").textContent = "Valitud olemasolev klient — sisesta uue auto number";
  }

  if (vehicle) {
    $("#newOrderPlate").value = vehicle.plate || "";
    $("#newOrderMake").value = vehicle.make_model || "";
    $("#newOrderLastName").value = vehicle.last_name || "";
    $("#newOrderFirstName").value = vehicle.first_name || "";
    $("#newOrderPhone").value = vehicle.phone || "";
    $("#newOrderVin").value = vehicle.vin || "";
    $("#plateLookupHint").textContent = "Andmed täideti andmebaasist";
    if (vehicle.next_visit_notes) {
      $("#newOrderNextVisitAlert").innerHTML = `<strong>Eelmise korra soovitus:</strong> ${esc(vehicle.next_visit_notes)}`;
      $("#newOrderNextVisitAlert").hidden = false;
    }
  }
  openModal("newOrderModal");
  loadBusySlotsForNewOrder();
}

async function refreshAll() {
  await loadKpiStrip();
  await loadOrders();
  await updatePartsBadge();
  const activeTab = $(".tab.active")?.dataset.tab;
  if (activeTab === "vehicles") await loadVehicles();
  if (activeTab === "parts") await loadPartsBoard();
  if (activeTab === "reports") await loadReports();
}

function bindEvents() {
  // Help modal
  $("#btnOpenHelp").addEventListener("click", () => {
    openModal("helpModal");
  });

  // Theme toggle
  $("#btnThemeToggle").addEventListener("click", () => {
    state.theme = state.theme === "light" ? "dark" : "light";
    localStorage.setItem("sto_theme", state.theme);
    applyTheme();
  });

  // Statistics modal
  $("#btnOpenStats").addEventListener("click", () => {
    $$("#statsPeriodToggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.days === "7"));
    openStatsModal(7);
  });

  $("#statsPeriodToggle").addEventListener("click", (e) => {
    const btn = e.target.closest(".seg-btn");
    if (!btn) return;
    $$("#statsPeriodToggle .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    openStatsModal(Number(btn.dataset.days));
  });

  // Operator switch: the role is enforced by the server session (PIN is verified there, never in the browser).
  $("#operatorToggle").addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-op]");
    if (!btn || btn.dataset.op === state.operator) return;
    if (btn.dataset.op === "owner") {
      if (!(await askOwnerPin())) return;
      await syncRole();
    } else {
      await api("/api/logout", { method: "POST", body: "{}" });
      state.operator = "worker";
      state.pinIsDefault = false;
    }
    state.settings = await api("/api/settings");
    fillSettingsForm();
    applyOperatorMode();
    updateShiftHint();
    await refreshAll();
  });

  // Tabs
  $("#mainTabs").addEventListener("click", async (e) => {
    const btn = e.target.closest(".tab");
    if (!btn) return;
    const tab = btn.dataset.tab;
    $$(".tab").forEach((t) => t.classList.toggle("active", t === btn));
    $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tab}`));
    if (tab === "orders") await loadOrders();
    if (tab === "vehicles") await loadVehicles();
    if (tab === "parts") await loadPartsBoard();
    if (tab === "reports") await loadReports();
  });

  // Orders view toggle
  $("#ordersViewToggle").addEventListener("click", async (e) => {
    const btn = e.target.closest(".seg-btn");
    if (!btn) return;
    state.ordersView = btn.dataset.view;
    state.archiveLimit = 24;
    $$("#ordersViewToggle .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    $("#dateFilterWrap").hidden = state.ordersView !== "date";
    $("#archiveFilterWrap").hidden = state.ordersView !== "all";
    await loadOrders();
  });

  $("#filterDate").addEventListener("change", async (e) => {
    state.ordersDate = e.target.value;
    await loadOrders();
  });

  let archiveTimer;
  $("#archiveSearch").addEventListener("input", (e) => {
    clearTimeout(archiveTimer);
    state.archiveQuery = e.target.value;
    state.archiveLimit = 24;
    archiveTimer = setTimeout(loadOrders, 180);
  });

  $("#archiveMonth").addEventListener("change", (e) => {
    state.archiveMonth = e.target.value;
    state.archiveLimit = 24;
    loadOrders();
  });

  // New order button
  $("#btnNewOrder").addEventListener("click", () => openNewOrderModalPrefilled());

  // Auto-format plate (e.g. 123abc -> 123 ABC) when leaving plate inputs
  document.addEventListener(
    "blur",
    (e) => {
      if (e.target && e.target.classList && e.target.classList.contains("plate-input")) {
        e.target.value = formatPlateInput(e.target.value);
      }
    },
    true
  );

  // Plate auto-lookup
  let plateTimer;
  $("#newOrderPlate").addEventListener("input", (e) => {
    clearTimeout(plateTimer);
    const val = e.target.value.trim();
    if (val.length < 3) {
      $("#plateLookupHint").textContent = "";
      $("#newOrderNextVisitAlert").hidden = true;
      return;
    }
    plateTimer = setTimeout(async () => {
      const matches = await api(`/api/vehicles?q=${encodeURIComponent(val)}`);
      const exact = matches.find((m) => m.plate_normalized === val.toUpperCase().replace(/\s+/g, ""));
      if (exact) {
        $("#newOrderMake").value = exact.make_model || "";
        $("#newOrderLastName").value = exact.last_name || "";
        $("#newOrderFirstName").value = exact.first_name || "";
        $("#newOrderPhone").value = exact.phone || "";
        $("#newOrderVin").value = exact.vin || "";
        $("#plateLookupHint").textContent = "Auto leiti andmebaasist — andmed täidetud";
        if (exact.next_visit_notes) {
          $("#newOrderNextVisitAlert").innerHTML = `<strong>Eelmise korra soovitus:</strong> ${esc(exact.next_visit_notes)}`;
          $("#newOrderNextVisitAlert").hidden = false;
        } else {
          $("#newOrderNextVisitAlert").hidden = true;
        }
      } else {
        $("#plateLookupHint").textContent = "Uus auto — lisatakse andmebaasi";
        $("#newOrderNextVisitAlert").hidden = true;
      }
    }, 250);
  });

  // Client lookup when typing name or phone for a new car
  let clientTimer;
  const triggerClientLookup = () => {
    clearTimeout(clientTimer);
    if ($("#newOrderClientId").value) return;
    const q = ($("#newOrderPhone").value || $("#newOrderLastName").value || $("#newOrderFirstName").value).trim();
    if (q.length < 3) {
      $("#clientMatchHint").hidden = true;
      return;
    }
    clientTimer = setTimeout(async () => {
      const clients = await api(`/api/clients?q=${encodeURIComponent(q)}`);
      if (!clients.length) {
        $("#clientMatchHint").hidden = true;
        return;
      }
      const c = clients[0];
      const name = [c.last_name, c.first_name].filter(Boolean).join(" ") || "Klient";
      $("#clientMatchHint").innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <span>👤 Leitud klient: <strong>${esc(name)}</strong> ${c.phone ? `(${esc(c.phone)})` : ""} ${c.plates ? `• Autod: ${esc(c.plates)}` : ""}</span>
          <button type="button" class="btn btn-secondary btn-sm" id="btnUseMatchedClient">Seo kliendiga</button>
        </div>
      `;
      $("#clientMatchHint").hidden = false;
      $("#btnUseMatchedClient").onclick = () => {
        $("#newOrderClientId").value = c.id;
        $("#newOrderLastName").value = c.last_name || "";
        $("#newOrderFirstName").value = c.first_name || "";
        $("#newOrderPhone").value = c.phone || "";
        $("#clientMatchHint").hidden = true;
        showToast(`Seotud kliendiga: ${name}`);
      };
    }, 280);
  };
  $("#newOrderLastName").addEventListener("input", triggerClientLookup);
  $("#newOrderPhone").addEventListener("input", triggerClientLookup);

  $("#newOrderDate").addEventListener("change", () => {
    loadBusySlotsForNewOrder();
  });

  $("#newOrderTime").addEventListener("change", () => {
    loadBusySlotsForNewOrder();
  });

  $("#newOrderDuration").addEventListener("change", () => {
    loadBusySlotsForNewOrder();
  });

  $("#newOrderQuickWorks").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-new-work-idx]");
    if (!btn) return;
    const idx = Number(btn.dataset.newWorkIdx);
    const preset = getQuickWorks()[idx];
    if (!preset) return;
    const complaintEl = $("#newOrderForm").elements["complaint"];
    const parts = complaintEl.value
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    const existingIdx = state.newOrderWorks.findIndex((w) => w.title === preset.title);
    if (existingIdx >= 0) {
      state.newOrderWorks.splice(existingIdx, 1);
      btn.classList.remove("active");
      complaintEl.value = parts.filter((p) => p !== preset.title).join(", ");
    } else {
      state.newOrderWorks.push(preset);
      btn.classList.add("active");
      if (!parts.includes(preset.title)) parts.push(preset.title);
      complaintEl.value = parts.join(", ");
    }
  });

  $("#newOrderForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = Object.fromEntries(fd.entries());
    // Initial works travel with the order so it is created atomically (all or nothing).
    payload.works = state.newOrderWorks.map((w) => ({
      title: w.title,
      price: w.price,
      master_role: payload.master_role || state.operator,
      done: false,
    }));
    const created = await api("/api/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    closeModal("newOrderModal");
    showToast(`Broneering loodud: ${created.plate}`);
    await refreshAll();
  });

  // Vehicle search
  let vehTimer;
  $("#vehicleSearchInput").addEventListener("input", () => {
    clearTimeout(vehTimer);
    vehTimer = setTimeout(loadVehicles, 200);
  });

  // Parts filter
  $("#partsFilterToggle").addEventListener("click", async (e) => {
    const btn = e.target.closest(".seg-btn");
    if (!btn) return;
    state.partsFilter = btn.dataset.status;
    $$("#partsFilterToggle .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    await loadPartsBoard();
  });

  // Report presets
  $("#reportPresetToggle").addEventListener("click", async (e) => {
    const btn = e.target.closest(".seg-btn");
    if (!btn) return;
    state.reportPreset = btn.dataset.preset;
    $$("#reportPresetToggle .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    $("#reportCustomDates").hidden = state.reportPreset !== "custom";
    if (state.reportPreset !== "custom") {
      await loadReports();
    }
  });

  $("#btnLoadReport").addEventListener("click", loadReports);

  // Settings form
  $("#settingsForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    state.settings = await api("/api/settings", {
      method: "PUT",
      body: JSON.stringify(Object.fromEntries(fd.entries())),
    });
    $("#serviceTitle").textContent = state.settings.service_name || "Autoteenindus (1 tõstuk)";
    applyOperatorMode();
    updateShiftHint();
    showToast("Seaded salvestatud");
    await refreshAll();
  });

  $("#btnResetDb").addEventListener("click", async () => {
    if (!confirm("Kas kustutada KÕIK tellimused, autod, kliendid ja fotod? Seaded jäävad alles.")) return;
    await api("/api/reset", { method: "POST", body: "{}" });
    showToast("Andmebaas puhastatud");
    await refreshAll();
  });

  $("#addQuickWorkForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const title = String(fd.get("title") || "").trim();
    const price = Number(fd.get("price") || 0);
    if (!title) return;
    const list = [...getQuickWorks(), { title, price }];
    state.settings = await api("/api/settings", {
      method: "PUT",
      body: JSON.stringify({ quick_works: JSON.stringify(list) }),
    });
    e.target.reset();
    renderSettingsQuickWorks();
    showToast("Standardtöö mall lisatud");
  });

  // Global delegated clicks
  document.addEventListener("click", async (e) => {
    const closeBtn = e.target.closest("[data-close]");
    if (closeBtn) {
      closeModal(closeBtn.dataset.close);
      return;
    }
    if (e.target.classList.contains("modal-backdrop")) {
      e.target.hidden = true;
      return;
    }
    if (e.target.closest("a.phone-link")) return; // let the browser dial, do not open the order card
    if (e.target.closest("[data-new-order]")) {
      openNewOrderModalPrefilled();
      return;
    }

    const partsBtn = e.target.closest("[data-parts-plate]");
    if (partsBtn) {
      await openPartsSearch(partsBtn.dataset.partsPlate, partsBtn.dataset.partsVin || "");
      return;
    }

    const mntBtn = e.target.closest("[data-mnt-plate]");
    if (mntBtn) {
      await openMntLookup(mntBtn.dataset.mntPlate);
      return;
    }

    const quickWorkBtn = e.target.closest("[data-quick-work]");
    if (quickWorkBtn) {
      await api(`/api/orders/${state.currentOrderId}/works`, {
        method: "POST",
        body: JSON.stringify({
          title: quickWorkBtn.dataset.quickWork,
          price: Number(quickWorkBtn.dataset.quickPrice || 0),
          master_role: state.operator,
          done: false,
        }),
      });
      await openOrderDetail(state.currentOrderId);
      await refreshAll();
      return;
    }

    const cancelBookingBtn = e.target.closest("[data-cancel-booking]");
    if (cancelBookingBtn) {
      const plate = cancelBookingBtn.dataset.cancelPlate || "";
      if (!confirm(`Kas tühistada broneering ${plate} ja vabastada aeg graafikus? (Auto jääb andmebaasi alles.)`)) return;
      await api(`/api/orders/${cancelBookingBtn.dataset.cancelBooking}`, { method: "DELETE" });
      showToast(`Broneering ${plate} tühistatud — aeg on vaba`);
      await refreshAll();
      return;
    }

    const quickStatusBtn = e.target.closest("[data-quick-status]");
    if (quickStatusBtn) {
      const orderId = Number(quickStatusBtn.dataset.quickStatus);
      const nextStatus = quickStatusBtn.dataset.next;
      if (nextStatus === "completed") {
        await openCheckoutModal(orderId, false);
        return;
      }
      const updated = await api(`/api/orders/${orderId}`, {
        method: "PUT",
        body: JSON.stringify({ status: nextStatus }),
      });
      showToast(`Staatus uuendatud: ${ORDER_STATUS_LABELS[updated.status] || updated.status}`);
      await refreshAll();
      return;
    }

    const acceptPayBtn = e.target.closest("[data-accept-payment]");
    if (acceptPayBtn) {
      await openCheckoutModal(Number(acceptPayBtn.dataset.acceptPayment), true);
      return;
    }

    const notifyBtn = e.target.closest("[data-notify-order]");
    if (notifyBtn) {
      await openNotifyModal(Number(notifyBtn.dataset.notifyOrder));
      return;
    }

    const viewPhotoEl = e.target.closest("[data-view-photo]");
    if (viewPhotoEl) {
      $("#photoViewerImg").src = viewPhotoEl.dataset.viewPhoto;
      openModal("photoViewerModal");
      return;
    }

    const delPhotoBtn = e.target.closest("[data-del-photo]");
    if (delPhotoBtn) {
      await api(`/api/photos/${delPhotoBtn.dataset.delPhoto}`, { method: "DELETE" });
      showToast("Foto kustutatud");
      await openOrderDetail(state.currentOrderId);
      await refreshAll();
      return;
    }

    const openOrderEl = e.target.closest("[data-open-order]");
    if (openOrderEl) {
      await openOrderDetail(Number(openOrderEl.dataset.openOrder));
      return;
    }

    const openOrderVehEl = e.target.closest("[data-open-order-from-veh]");
    if (openOrderVehEl) {
      closeModal("vehicleDetailModal");
      await openOrderDetail(Number(openOrderVehEl.dataset.openOrderFromVeh));
      return;
    }

    const openVehEl = e.target.closest("[data-open-vehicle]");
    if (openVehEl) {
      await openVehicleDetail(Number(openVehEl.dataset.openVehicle));
      return;
    }

    const bookDateBtn = e.target.closest("[data-book-date]");
    if (bookDateBtn) {
      openNewOrderModalPrefilled(null, bookDateBtn.dataset.bookDate, null, bookDateBtn.dataset.bookTime || null);
      return;
    }

    const bookVehBtn = e.target.closest("[data-book-vehicle]");
    if (bookVehBtn) {
      const v = await api(`/api/vehicles/${bookVehBtn.dataset.bookVehicle}`);
      openNewOrderModalPrefilled(v);
      return;
    }

    const advancePartBtn = e.target.closest("[data-advance-part]");
    if (advancePartBtn) {
      await api(`/api/parts/${advancePartBtn.dataset.advancePart}`, {
        method: "PUT",
        body: JSON.stringify({ status: advancePartBtn.dataset.next }),
      });
      showToast("Varuosa staatus uuendatud");
      await refreshAll();
      return;
    }

    const delQuickWorkBtn = e.target.closest("[data-del-quick-work]");
    if (delQuickWorkBtn) {
      const idx = Number(delQuickWorkBtn.dataset.delQuickWork);
      const list = getQuickWorks().filter((_, i) => i !== idx);
      state.settings = await api("/api/settings", {
        method: "PUT",
        body: JSON.stringify({ quick_works: JSON.stringify(list) }),
      });
      renderSettingsQuickWorks();
      showToast("Mall eemaldatud");
      return;
    }

    const delWorkBtn = e.target.closest("[data-del-work]");
    if (delWorkBtn) {
      await api(`/api/works/${delWorkBtn.dataset.delWork}`, { method: "DELETE" });
      await openOrderDetail(state.currentOrderId);
      await refreshAll();
      return;
    }

    const delPartBtn = e.target.closest("[data-del-part]");
    if (delPartBtn) {
      await api(`/api/parts/${delPartBtn.dataset.delPart}`, { method: "DELETE" });
      await openOrderDetail(state.currentOrderId);
      await refreshAll();
      return;
    }
  });

  document.addEventListener("change", async (e) => {
    if (e.target.matches("[data-toggle-work]")) {
      await api(`/api/works/${e.target.dataset.toggleWork}`, {
        method: "PUT",
        body: JSON.stringify({ done: e.target.checked }),
      });
      await openOrderDetail(state.currentOrderId);
      await refreshAll();
      return;
    }
    if (e.target.matches("[data-work-role]")) {
      await api(`/api/works/${e.target.dataset.workRole}`, {
        method: "PUT",
        body: JSON.stringify({ master_role: e.target.value }),
      });
      await openOrderDetail(state.currentOrderId);
      await refreshAll();
      return;
    }
    if (e.target.matches("[data-work-price]")) {
      await api(`/api/works/${e.target.dataset.workPrice}`, {
        method: "PUT",
        body: JSON.stringify({ price: Number(e.target.value || 0) }),
      });
      await openOrderDetail(state.currentOrderId);
      await refreshAll();
      return;
    }
    if (e.target.matches("[data-part-status]")) {
      await api(`/api/parts/${e.target.dataset.partStatus}`, {
        method: "PUT",
        body: JSON.stringify({ status: e.target.value }),
      });
      await openOrderDetail(state.currentOrderId);
      await refreshAll();
    }
  });
}

async function openStatsModal(days = 7) {
  openModal("statsModal");
  $("#statsModalBody").innerHTML = `<div class="muted">Laeme statistikat...</div>`;
  const s = await api(`/api/stats?days=${encodeURIComponent(days)}`);
  const maxRev = Math.max(1, ...s.daily.map((d) => d.revenue));
  const maxWorkSum = Math.max(1, ...s.top_works.map((w) => w.sum));

  $("#statsModalBody").innerHTML = `
    <div class="stats-grid">
      <div class="stat-box">
        <div class="stat-label">Tellimusi</div>
        <div class="stat-val">${s.orders_total}</div>
        <div class="stat-sub">Väljastatud: ${s.orders_completed}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Keskmine arve</div>
        <div class="stat-val">${money(s.avg_check)}</div>
        <div class="stat-sub">Ühe auto kohta</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Kogukäive</div>
        <div class="stat-val">${money(s.total_revenue)}</div>
        <div class="stat-sub">Tööd + varuosad</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Omaniku tulem</div>
        <div class="stat-val" style="color:var(--success);">${money(s.owner_net)}</div>
        <div class="stat-sub">${s.unpaid_total > 0 ? `Võlgu: ${money(s.unpaid_total)}` : "Võlgu pole"}</div>
      </div>
    </div>

    <div class="detail-section">
      <h4>Päevane käive (viimased ${s.daily.length} päeva)</h4>
      <div class="bar-chart">
        ${s.daily
          .map((d) => {
            const hPct = d.revenue > 0 ? Math.max(6, Math.round((d.revenue / maxRev) * 100)) : 2;
            return `
              <div class="bar-col" title="${esc(fmtDate(d.date))}: ${money(d.revenue)} (${d.orders} autot)">
                <div class="bar-val">${d.revenue > 0 ? Math.round(d.revenue) + "€" : ""}</div>
                <div class="bar-track">
                  <div class="bar-fill" style="height:${hPct}%"></div>
                </div>
                <div class="bar-label">${esc(fmtDate(d.date).slice(0, 5))}</div>
              </div>
            `;
          })
          .join("")}
      </div>
    </div>

    <div class="detail-section">
      <h4>Top 5 populaarseimat tööd</h4>
      ${
        s.top_works.length
          ? `<div class="item-list">
              ${s.top_works
                .map((w) => {
                  const pct = Math.round((w.sum / maxWorkSum) * 100);
                  return `
                    <div class="item-row" style="flex-direction:column;align-items:stretch;gap:6px;">
                      <div style="display:flex;justify-content:space-between;gap:8px;">
                        <strong>${esc(w.title)}</strong>
                        <span>${w.count}x • <strong>${money(w.sum)}</strong></span>
                      </div>
                      <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
                    </div>
                  `;
                })
                .join("")}
            </div>`
          : `<div class="muted">Selles vahemikus pole veel töid.</div>`
      }
    </div>
  `;
}

async function openNotifyModal(orderId, overrideTotal = null) {
  const o = await api(`/api/orders/${orderId}`);
  if (overrideTotal !== null) {
    o.grand_total = overrideTotal;
  }
  const clientName = [o.last_name, o.first_name].filter(Boolean).join(" ") || "Klient";
  const digits = normalizePhoneForWa(o.phone);
  $("#notifySubtitle").textContent = `${o.plate} • ${clientName} (${o.phone || "telefon puudub"})`;
  $("#notifyMessageText").value = buildClientMessage(o);

  const getMsg = () => $("#notifyMessageText").value.trim();

  $("#btnNotifyWa").onclick = async () => {
    const txt = getMsg();
    await copyText(txt);
    window.open(`https://wa.me/${digits}?text=${encodeURIComponent(txt)}`, "_blank", "noopener");
  };
  $("#btnNotifyViber").onclick = async () => {
    const txt = getMsg();
    await copyText(txt);
    showToast("Tekst kopeeritud — kleepige Viberisse");
    window.location.href = `viber://chat?number=%2B${digits}`;
  };
  $("#btnNotifyTg").onclick = async () => {
    const txt = getMsg();
    await copyText(txt);
    showToast("Tekst kopeeritud — kleepige Telegrami");
    window.open(`https://t.me/+${digits}`, "_blank", "noopener");
  };
  $("#btnNotifySms").onclick = () => {
    const txt = getMsg();
    window.location.href = `sms:${o.phone}?body=${encodeURIComponent(txt)}`;
  };
  $("#btnNotifyCopy").onclick = async () => {
    await copyText(getMsg());
    showToast("Sõnum kopeeritud lõikelauale");
  };

  openModal("notifyModal");
}

async function openCheckoutModal(orderId, isDebtSettlement = false) {
  const o = await api(`/api/orders/${orderId}`);
  const workerName = state.settings.worker_name || "Töötaja";
  const ownerName = state.settings.owner_name || "Omanik";
  const clientName = [o.last_name, o.first_name].filter(Boolean).join(" ") || "Klient märkimata";

  $("#checkoutSubtitle").textContent = `${o.plate} • ${o.make_model || "Auto"} • ${clientName}`;
  const worksLines = (o.works || []).map((w) => `${esc(w.title)} (${money(w.price)})`).join(", ");
  $("#checkoutBreakdown").innerHTML = `
    <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;font-size:13px;">
      <span>Töid: <strong>${(o.works || []).length}</strong> (praegu: ${money(o.works_total)})</span>
      <span>Varuosad kliendile: <strong>${money(o.parts_sell_total)}</strong></span>
    </div>
    ${o.complaint ? `<div class="muted" style="margin-top:6px;"><strong>Mure / dikteeritud:</strong> ${esc(o.complaint)}</div>` : ""}
    ${worksLines ? `<div class="muted" style="margin-top:4px;"><strong>Tööd:</strong> ${worksLines}</div>` : ""}
  `;

  $("#checkoutMasterRole").innerHTML = `
    <option value="worker" ${o.master_role === "worker" ? "selected" : ""}>${esc(workerName)}</option>
    <option value="owner" ${o.master_role === "owner" ? "selected" : ""}>${esc(ownerName)}</option>
  `;
  $("#checkoutWorksAmount").value = o.works_total;
  $("#checkoutPaymentMethod").value = isDebtSettlement ? "cash" : (o.payment_method || "cash");

  const updateTotal = () => {
    const worksVal = Math.max(0, Number($("#checkoutWorksAmount").value || 0));
    const total = worksVal + Number(o.parts_sell_total || 0);
    $("#checkoutGrandTotal").textContent = money(total);
  };
  $("#checkoutWorksAmount").oninput = updateTotal;
  updateTotal();

  $("#btnCheckoutNotify").onclick = () => {
    const worksVal = Math.max(0, Number($("#checkoutWorksAmount").value || 0));
    const total = worksVal + Number(o.parts_sell_total || 0);
    openNotifyModal(o.id, total);
  };

  $("#checkoutForm").onsubmit = async (e) => {
    e.preventDefault();
    const targetWorks = Math.max(0, Number($("#checkoutWorksAmount").value || 0));
    const diff = Math.round((targetWorks - Number(o.works_total || 0)) * 100) / 100;
    const adjustmentTitle =
      o.works.length === 0 ? "Remonditööd" : diff > 0 ? "Lisatööd (väljastamisel)" : "Allahindlus / korrigeerimine";

    // One atomic server call: adjust the works total, set the payment and close the order.
    const updated = await api(`/api/orders/${o.id}/checkout`, {
      method: "POST",
      body: JSON.stringify({
        works_amount: targetWorks,
        master_role: $("#checkoutMasterRole").value,
        payment_method: $("#checkoutPaymentMethod").value,
        adjustment_title: adjustmentTitle,
      }),
    });

    closeModal("checkoutModal");
    if (updated.payment_status === "unpaid") {
      showToast(`Auto ${updated.plate} väljastatud VÕLGU: ${money(updated.grand_total)}`);
    } else {
      showToast(`Auto ${updated.plate} makstud ja väljastatud: ${money(updated.grand_total)}`);
    }
    await refreshAll();
  };

  openModal("checkoutModal");
}

applyTheme();
bindEvents();
loadBootstrap().catch((err) => {
  showToast(err.message);
});

// Reflect an expired owner session without waiting for the next click. /api/me does not renew the session.
setInterval(() => {
  if (state.operator !== "owner") return;
  syncRole().then((changed) => changed && refreshAll()).catch(() => {});
}, 30000);
