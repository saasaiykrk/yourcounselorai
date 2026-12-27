// The YourCounselor Support portal (owner, 27 Dec 2026). For admins and the support team an admin adds; it opens
// nothing else of the admin. Talks only to this backend (/v1/support-desk/*) and to Supabase Auth for the email code.
// No third-party scripts. Everything is shown with textContent, never as HTML. The session lives in sessionStorage.
"use strict";

const KEY = "yc_support_session";
const $ = (id) => document.getElementById(id);
let config = { supabase_url: "", supabase_publishable_key: "", dev_mode: false };
let pendingEmail = "";
let me = { email: "", is_admin: false };
let status = "pending";
let rows = [];
let selected = null;
let memorySession = null;
let searchTimer = null;

const STATUS = { open: "Open", in_progress: "In progress", resolved: "Resolved" };
const PRIORITY = { normal: "Normal", high: "High", urgent: "Urgent" };

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const c of children) if (c != null) node.append(c);
  return node;
}
function put(node, ...children) { node.replaceChildren(...children.filter((c) => c != null)); }
function when(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
let toastTimer = null;
function toast(text) {
  const t = $("toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 3000);
}
function show(view) { for (const id of ["view-sign-in", "view-denied", "view-desk"]) $(id).hidden = id !== view; }

// --- session and sign-in (the same email code as the admin) ----------------------------------------------------
function session() {
  if (memorySession) return memorySession;
  try { return JSON.parse(sessionStorage.getItem(KEY) || "null"); } catch { return null; }
}
function saveSession(s) {
  memorySession = s;
  try { sessionStorage.setItem(KEY, JSON.stringify(s)); } catch { /* private mode: this page only */ }
}
function signOut(message) {
  const s = session();
  memorySession = null;
  try { sessionStorage.removeItem(KEY); } catch { /* ignore */ }
  if (s && s.refresh_token && config.supabase_url) {
    fetch(config.supabase_url + "/auth/v1/logout", {
      method: "POST", headers: { apikey: config.supabase_publishable_key, Authorization: "Bearer " + s.access_token },
    }).catch(() => {});
  }
  $("ticket-list").replaceChildren();
  $("ticket-detail").replaceChildren();
  $("ticket-detail").hidden = true;
  resetSignIn();
  $("sign-in-error").textContent = message || "";
  show("view-sign-in");
}
async function supabaseAuth(path, body, query = "") {
  const r = await fetch(config.supabase_url + "/auth/v1/" + path + query, {
    method: "POST", headers: { apikey: config.supabase_publishable_key, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const code = data.error_code || data.code || r.status;
    throw new Error({
      otp_disabled: "No account uses this email.", signup_disabled: "No account uses this email.",
      over_email_send_rate_limit: "Too many code requests. Wait a few minutes.",
      otp_expired: "That code is wrong or has expired.",
    }[code] || "Sign-in failed (" + code + ").");
  }
  return data;
}
async function refreshSession() {
  const s = session();
  if (!s || !s.refresh_token) throw new Error("expired");
  const d = await supabaseAuth("token", { refresh_token: s.refresh_token }, "?grant_type=refresh_token");
  saveSession({ access_token: d.access_token, refresh_token: d.refresh_token,
                expires_at: Date.now() + (d.expires_in || 3600) * 1000, email: s.email });
}
async function api(method, path, body) {
  let s = session();
  if (!s) throw new Error("signed-out");
  if (s.refresh_token && Date.now() > s.expires_at - 60_000) { await refreshSession(); s = session(); }
  const r = await fetch(path, {
    method,
    headers: { Authorization: "Bearer " + s.access_token, ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (r.status === 401) { signOut("Your session ended. Please sign in again."); throw new Error("signed-out"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const err = new Error(typeof data.detail === "string" ? data.detail
      : (data.detail && data.detail.message) || "Something went wrong. Try again.");
    err.status = r.status;
    throw err;
  }
  return data;
}
function resetSignIn() {
  $("form-email").hidden = config.dev_mode;
  $("form-dev").hidden = !config.dev_mode;
  $("form-code").hidden = true;
  $("code").value = "";
}
async function busy(button, fn) {
  button.disabled = true;
  try { return await fn(); } finally { button.disabled = false; }
}
function wireSignIn() {
  $("form-email").addEventListener("submit", (e) => {
    e.preventDefault();
    busy(e.submitter || $("form-email").querySelector("button"), async () => {
      $("sign-in-error").textContent = "";
      pendingEmail = $("email").value.trim();
      try {
        await supabaseAuth("otp", { email: pendingEmail, create_user: false });   // never creates accounts
        $("form-email").hidden = true;
        $("form-code").hidden = false;
        $("code").focus();
      } catch (err) { $("sign-in-error").textContent = err.message; }
    });
  });
  $("form-code").addEventListener("submit", (e) => {
    e.preventDefault();
    busy(e.submitter || $("form-code").querySelector("button"), async () => {
      $("sign-in-error").textContent = "";
      try {
        const d = await supabaseAuth("verify", { type: "email", email: pendingEmail, token: $("code").value.trim() });
        saveSession({ access_token: d.access_token, refresh_token: d.refresh_token,
                      expires_at: Date.now() + (d.expires_in || 3600) * 1000, email: pendingEmail });
        await enter();
      } catch (err) { $("sign-in-error").textContent = err.message; }
    });
  });
  $("change-email").addEventListener("click", resetSignIn);
  $("form-dev").addEventListener("submit", (e) => {
    e.preventDefault();
    saveSession({ access_token: $("dev-token").value.trim(), refresh_token: null,
                  expires_at: Number.MAX_SAFE_INTEGER, email: "dev" });
    enter();
  });
  $("sign-out").addEventListener("click", () => signOut());
  $("denied-sign-out").addEventListener("click", () => signOut());
}
async function enter() {
  try {
    me = await api("GET", "/v1/support-desk/me");
  } catch (err) {
    if (err.status === 403) { show("view-denied"); return; }
    if (err.message !== "signed-out") $("sign-in-error").textContent = "Couldn't reach the server. Try again.";
    return;
  }
  $("who-email").textContent = me.email || session().email || "";
  $("nav-team").hidden = !me.is_admin;
  show("view-desk");
  section("tickets");
  const wanted = new URLSearchParams(location.search).get("ticket");      // "Open ticket" from the web admin
  if (wanted) openTicket(wanted);
}

// --- tickets ----------------------------------------------------------------------------------------------------
function setSeg(groupId, value) {
  for (const b of $(groupId).querySelectorAll("button[data-value]")) b.setAttribute("aria-pressed", b.dataset.value === value);
}
function section(name) {
  setSeg("desk-nav", name);
  $("section-tickets").hidden = name !== "tickets";
  $("section-team").hidden = name !== "team";
  if (name === "tickets") loadTickets(); else loadStaff();
}
function pills(t) {
  return el("span", { class: "desk-pills" },
    el("span", { class: "pill " + (t.status === "resolved" ? "ok" : t.status === "in_progress" ? "check" : ""),
                 text: STATUS[t.status] }),
    t.priority !== "normal" ? el("span", { class: "pill crisis", text: PRIORITY[t.priority] }) : null,
    t.source === "auto" ? el("span", { class: "pill grey", text: "Automatic" }) : null);
}
async function loadTickets(keep) {
  const list = $("ticket-list");
  if (!keep) put(list, el("p", { class: "muted", text: "Loading…" }));
  const qs = new URLSearchParams({ status, q: $("search").value.trim(), priority: $("priority-filter").value,
                                   mine: $("mine").checked ? "true" : "false" });
  let d;
  try { d = await api("GET", "/v1/support-desk/tickets?" + qs); }
  catch (e) { if (e.message !== "signed-out") put(list, el("p", { class: "error", text: e.message })); return; }
  for (const k of ["pending", "open", "in_progress", "resolved", "all"]) $("n-" + k).textContent = d.counts[k] ?? "";
  rows = d.tickets;
  renderList();
}
function renderList() {
  const list = $("ticket-list");
  if (!rows.length) {
    put(list, el("div", { class: "empty" }, el("span", { text: status === "pending" ? "No pending tickets. All caught up."
      : "No tickets here." })));
    return;
  }
  put(list, ...rows.map((t) => el("button", {
    type: "button", class: `row-item ${t.priority} ${t.status}${selected === t.id ? " selected" : ""}`,
    onclick: () => openTicket(t.id),
  },
  el("span", { class: "desk-row-top" }, el("strong", { text: t.name || t.email || "Unknown" }), pills(t)),
  el("span", { class: "desk-row-sub", text: [t.screen, t.error_message || t.note].filter(Boolean).join(" · ") || "—" }),
  el("span", { class: "desk-row-sub", text: when(t.created_at) + (t.assigned_email ? " · " + t.assigned_email : "") }))));
}
function digits(mobile) { return (mobile || "").replace(/[^0-9]/g, ""); }
function contact(t) {
  const subject = encodeURIComponent("Your YourCounselor support request" + (t.screen ? ": " + t.screen : ""));
  const hello = encodeURIComponent(`Hello${t.name ? " " + t.name : ""}, this is YourCounselor support about the ` +
    `problem you reported${t.screen ? " in " + t.screen : ""}.`);
  return el("div", { class: "desk-contact" },
    t.email ? el("a", { class: "btn ghost small", href: `mailto:${t.email}?subject=${subject}&body=${hello}`,
                        text: "Email" }) : null,
    t.mobile ? el("a", { class: "btn ghost small", href: "tel:" + t.mobile, text: "Call" }) : null,
    t.mobile ? el("a", { class: "btn ghost small", href: `https://wa.me/${digits(t.mobile)}?text=${hello}`,
                         target: "_blank", rel: "noopener noreferrer", text: "WhatsApp" }) : null,
    el("button", { type: "button", class: "btn link small", text: "Copy details",
                   onclick: () => copyDetails(t) }));
}
function copyDetails(t) {
  const text = [t.name, t.email, t.mobile].filter(Boolean).join(" · ");
  navigator.clipboard.writeText(text).then(() => toast("Copied")).catch(() => toast(text));
}
async function openTicket(id) {
  selected = id;
  renderList();
  const box = $("ticket-detail");
  box.hidden = false;
  put(box, el("p", { class: "muted", text: "Loading…" }));
  try { renderTicket(await api("GET", "/v1/support-desk/tickets/" + id)); }
  catch (e) { if (e.message !== "signed-out") put(box, el("p", { class: "error", text: e.message })); }
}
async function change(id, body, done) {
  try {
    renderTicket(await api("PUT", "/v1/support-desk/tickets/" + id, body));
    toast(done);
    loadTickets(true);
  } catch (e) { if (e.message !== "signed-out") toast(e.message); }
}
function renderTicket(d) {
  const t = d.ticket;
  const box = $("ticket-detail");
  const mineNow = t.assigned_to && t.assigned_email === me.email;
  const prio = el("select", { "aria-label": "Priority" },
    ...Object.entries(PRIORITY).map(([v, n]) => el("option", { value: v, text: n + " priority" })));
  prio.value = t.priority;
  prio.addEventListener("change", () => change(t.id, { priority: prio.value }, "Priority changed"));
  const note = el("textarea", { maxlength: "1000", placeholder: "Internal note: what you did or found. Only the team " +
    "sees it. Never write client details." });
  const facts = [["Ticket", t.id.slice(0, 8)], ["Reported", when(t.created_at)],
    ["From", t.source === "auto" ? "Automatic (AI safety gate)" : "The app"], ["Screen", t.screen],
    ["Error", [t.error_code, t.error_message].filter(Boolean).join(" · ")], ["Their note", t.note],
    ["App version", t.app_version], ["Phone", t.device], ["Assigned to", t.assigned_email || "Nobody"],
    ["Resolved", when(t.resolved_at)]].filter(([, v]) => v);
  put(box,
    el("h2", { text: t.name || t.email || "Unknown" }), pills(t),
    contact(t),
    el("p", { class: "muted", text: [t.email, t.mobile].filter(Boolean).join(" · ") }),
    el("div", { class: "desk-actions" },
      t.status !== "resolved"
        ? el("button", { type: "button", class: "btn primary small", text: "Resolve",
                         onclick: () => change(t.id, { status: "resolved" }, "Resolved") })
        : el("button", { type: "button", class: "btn ghost small", text: "Reopen",
                         onclick: () => change(t.id, { status: "open" }, "Reopened") }),
      t.status === "open" ? el("button", { type: "button", class: "btn ghost small", text: "Mark in progress",
                                           onclick: () => change(t.id, { status: "in_progress" }, "In progress") }) : null,
      mineNow ? el("button", { type: "button", class: "btn ghost small", text: "Unassign",
                               onclick: () => change(t.id, { assign: "none" }, "Unassigned") })
        : el("button", { type: "button", class: "btn ghost small", text: "Assign to me",
                         onclick: () => change(t.id, { assign: "me" }, "Assigned to you") }),
      prio),
    el("dl", { class: "desk-facts" }, ...facts.flatMap(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })])),
    el("h3", { text: "History" }),
    el("ul", { class: "desk-events" }, ...d.events.map((e) => el("li", { class: e.action === "note" ? "note" : "" },
      el("div", { text: e.detail || e.action }),
      el("div", { class: "when", text: when(e.created_at) + (e.actor_email ? " · " + e.actor_email : "") })))),
    el("form", { class: "desk-note", onsubmit: async (e) => {
      e.preventDefault();
      if (!note.value.trim()) return;
      try {
        renderTicket(await api("POST", `/v1/support-desk/tickets/${t.id}/notes`, { note: note.value.trim() }));
        toast("Note added");
      } catch (err) { if (err.message !== "signed-out") toast(err.message); }
    } }, note, el("button", { type: "submit", class: "btn ghost small", text: "Add note" })),
    d.history.length ? el("h3", { text: `Their other tickets (${d.history.length})` }) : null,
    d.history.length ? el("div", { class: "desk-list" }, ...d.history.map((h) => el("button", {
      type: "button", class: `row-item ${h.priority} ${h.status}`, onclick: () => openTicket(h.id) },
    el("span", { class: "desk-row-top" }, el("strong", { text: h.screen || "App" }), pills(h)),
    el("span", { class: "desk-row-sub", text: when(h.created_at) })))) : null);
}

// --- the team (admins) ------------------------------------------------------------------------------------------
async function loadStaff() {
  const list = $("staff-list");
  put(list, el("p", { class: "muted", text: "Loading…" }));
  try { renderStaff((await api("GET", "/v1/support-desk/staff")).staff); }
  catch (e) { if (e.message !== "signed-out") put(list, el("p", { class: "error", text: e.message })); }
}
function renderStaff(staff) {
  const list = $("staff-list");
  if (!staff.length) { put(list, el("p", { class: "muted", text: "No one yet. Admins can always use this portal." })); return; }
  put(list, ...staff.map((s) => el("div", { class: "desk-staff" },
    el("span", {}, el("strong", { text: s.email }), el("span", { class: "muted", text: " · added " + when(s.created_at) })),
    el("button", { type: "button", class: "btn danger small", text: "Remove", onclick: async () => {
      if (!confirm(`Remove ${s.email} from the support team?`)) return;
      try { renderStaff((await api("DELETE", "/v1/support-desk/staff/" + s.user_id)).staff); toast("Removed"); }
      catch (e) { if (e.message !== "signed-out") toast(e.message); }
    } }))));
}

async function start() {
  try { config = await (await fetch("/admin/config.json")).json(); } catch { /* keep defaults */ }
  wireSignIn();
  $("desk-nav").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-value]");
    if (b) section(b.dataset.value);
  });
  $("status-filter").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-value]");
    if (!b) return;
    status = b.dataset.value;
    setSeg("status-filter", status);
    loadTickets();
  });
  $("search").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => loadTickets(), 300); });
  $("priority-filter").addEventListener("change", () => loadTickets());
  $("mine").addEventListener("change", () => loadTickets());
  $("refresh").addEventListener("click", () => loadTickets());
  $("add-staff").addEventListener("submit", (e) => {
    e.preventDefault();
    busy(e.submitter || $("add-staff").querySelector("button"), async () => {
      $("staff-error").textContent = "";
      try {
        renderStaff((await api("POST", "/v1/support-desk/staff", { email: $("staff-email").value.trim() })).staff);
        $("staff-email").value = "";
        toast("Added to the team");
      } catch (err) { if (err.message !== "signed-out") $("staff-error").textContent = err.message; }
    });
  });
  if (!config.dev_mode && !(config.supabase_url && config.supabase_publishable_key)) {
    resetSignIn();
    show("view-sign-in");
    $("form-email").hidden = true;
    $("sign-in-error").textContent = "Sign-in isn't configured on this server (SUPABASE_PUBLISHABLE_KEY).";
    return;
  }
  resetSignIn();
  if (session()) enter(); else show("view-sign-in");
}

document.addEventListener("DOMContentLoaded", start);
