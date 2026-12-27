// System health and AI status (owner, 27 Dec 2026; app/ai_gate.py, docs/AI-LIMITS.md).
// System health sits at the top of every tab: green "All working", or a red card for everything that is stopped
// (what, why, since when, and the button that fixes it), amber at 80% of a ceiling, and earlier alerts in grey.
// The AI status tab is the control panel: each AI feature, today's spend and video minutes, stopped accounts with
// how long they've waited, the limits, and the server limits set by the deploy.
"use strict";

const AIS_TIME = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "");
const AIS_INR = (n) => "₹" + Math.round(n).toLocaleString("en-IN");

function aisWaited(iso) {
  if (!iso) return "";
  const mins = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));
  return mins < 60 ? `${mins} min` : `${Math.floor(mins / 60)} h ${mins % 60} min`;
}

// --- one place for every fix button --------------------------------------------------------------------------------
async function aisDo(action) {
  const calls = {
    resume: ["POST", "/v1/admin/ai-status/resume", { scope: action.scope }, "Resumed for everyone"],
    unblock: ["POST", "/v1/admin/ai-status/unblock", { clinician_id: action.clinician_id, scope: action.scope },
              "Switched back on. Their ticket is resolved and they've been emailed."],
    override: ["POST", "/v1/admin/ai-status/allow-today", { what: action.what }, "Allowed for the rest of today"],
    feature: ["PUT", "/v1/admin/ai-status/features", { feature: action.feature, on: action.on }, "Switched on"],
  };
  if (action.do === "limits") { selectView("aistatus"); setTimeout(() => $("limit-daily_spend_inr")?.focus(), 400); return; }
  if (action.do === "ticket") { window.open("/support?ticket=" + encodeURIComponent(action.ticket_id), "_blank", "noopener"); return; }
  const c = calls[action.do];
  if (!c) return;
  try {
    const d = await api(c[0], c[1], c[2]);
    toast(c[3]);
    if (!$("panel-aistatus").hidden) renderAiStatus(d);
    loadAlerts();
  } catch (e) { if (e.message !== "signed-out") toast(e.message); }
}

function aisButton(action, cls) {
  return action ? el("button", { type: "button", class: "btn small " + cls, text: action.label, onclick: (e) => {
    e.currentTarget.disabled = true;
    aisDo(action);
  } }) : null;
}

// --- System health (every tab) -------------------------------------------------------------------------------------
async function loadAlerts() {
  let d;
  try { d = await api("GET", "/v1/admin/health"); } catch { return; }    // before migration 039: nothing to show
  renderHealth(d);
}

function renderHealth(d) {
  const box = $("admin-alerts");
  const cards = d.items.map((h) => el("div", { class: "admin-alert " + h.level, ...(h.level === "red" ? { role: "alert" } : {}) },
    icon("warn"),
    el("div", {}, el("strong", { text: h.title }), el("span", { text: h.message }),
      h.since ? el("span", { class: "when", text: `Since ${AIS_TIME(h.since)} (${aisWaited(h.since)} ago)` }) : null),
    el("span", { class: "actions" }, aisButton(h.action, "primary"), aisButton(h.action2, "ghost"))));
  const head = el("div", { class: "health-head " + (d.items.some((h) => h.level === "red") ? "red"
                                                   : d.items.length ? "amber" : "green") },
    el("strong", { text: "System health" }),
    el("span", { text: d.items.length ? `${d.items.length} need${d.items.length === 1 ? "s" : ""} attention`
                                      : "All working" }),
    el("button", { type: "button", class: "btn ghost small", text: "AI status", onclick: () => selectView("aistatus") }));
  const earlier = d.earlier.length ? el("details", { class: "health-earlier" },
    el("summary", { text: `Earlier today (${d.earlier.length})` }),
    ...d.earlier.map((a) => el("div", { class: "earlier-item" },
      el("span", {}, el("strong", { text: a.title }), el("span", { class: "muted", text: " · " + AIS_TIME(a.created_at) })),
      el("button", { type: "button", class: "btn ghost small", text: "Dismiss", onclick: async () => {
        try { await api("POST", `/v1/admin/alerts/${a.id}/dismiss`); loadAlerts(); }
        catch (e) { if (e.message !== "signed-out") toast(e.message); }
      } })))) : null;
  put(box, head, ...cards, earlier);
}

// --- AI status (the control panel) ---------------------------------------------------------------------------------
async function loadAiStatus() {
  const body = $("aistatus-body");
  put(body, ...skeletons(3));
  let d;
  try { d = await api("GET", "/v1/admin/ai-status"); }
  catch (e) {
    if (e.message !== "signed-out") put(body, empty(e.message || "Couldn't load AI status. Try Refresh.", "warn"));
    return;
  }
  renderAiStatus(d);
}

function aisBar(label, used, cap, fmt, note) {
  const pct = cap ? Math.min(100, Math.round((used / cap) * 100)) : 0;
  const level = !cap ? "" : pct >= 100 ? "red" : pct >= 80 ? "amber" : "green";
  return el("div", { class: "ais-bar-wrap" },
    el("div", { class: "ais-bar-label" }, el("strong", { text: label }),
      el("span", { text: cap ? `${fmt(used)} of ${fmt(cap)} (${pct}%)` : `${fmt(used)} · no ceiling` })),
    el("div", { class: "ais-bar", role: "progressbar", "aria-valuenow": String(pct), "aria-valuemin": "0",
                "aria-valuemax": "100", "aria-label": label },
      el("span", { class: level, "data-pct": String(pct) })),
    el("span", { class: "muted small", text: note }));
}

function renderAiStatus(d) {
  const body = $("aistatus-body");
  const spendNote = d.overrides.spend === new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" })
    ? "Allowed above the ceiling for the rest of today." : "Scripts, guides and Consult on our key. Own keys aren't counted. Resets at midnight (India time).";
  const minNote = d.overrides.minutes === new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" })
    ? "Allowed above the limit for the rest of today." : "Every counsellor's video edits together. Resets at midnight (India time).";
  const bars = el("div", { class: "card" }, el("h2", { text: "Today" }),
    aisBar("AI spend (estimate)", d.spend_today_inr || 0, d.limits.daily_spend_inr, AIS_INR, spendNote),
    aisBar("Video minutes", d.video_minutes_today || 0, d.limits.video_minutes_per_day, (n) => `${Math.round(n * 10) / 10} min`, minNote),
    el("p", { class: "muted small", text: `Blocked sign-up and booking requests today (usually bots): ${
      Object.values(d.public_blocks_today).reduce((a, b) => a + b, 0)}` }));
  for (const span of bars.querySelectorAll(".ais-bar > span")) span.style.width = span.dataset.pct + "%";

  const feats = el("div", { class: "ai-feats" }, ...d.features.map((f) => {
    const out = el("div", { class: "test-out" });
    const state = el("span", { class: "pill " + (f.state === "Working" ? "ok" : "crisis"), text: f.state });
    const resume = f.state === "Paused" && f.reason === "Too many failures across counsellors"
      ? aisButton({ label: "Resume now", do: "resume", scope: f.scope }, "primary") : null;
    return el("div", { class: "ai-feat " + f.state.toLowerCase() },
      el("div", { class: "ai-feat-head" }, el("strong", { text: f.name }), state),
      f.reason ? el("span", { text: f.reason + (f.since ? ` · since ${AIS_TIME(f.since)}` : "") }) : null,
      el("span", { class: "nums",
                   text: `Today: ${f.today.ok} worked · ${f.today.failed} failed · ${f.today.limited} held by limits` }),
      el("div", { class: "ai-feat-actions" },
        el("button", { type: "button", class: "btn ghost small", text: "Test now", onclick: async (e) => {
          const b = e.currentTarget;
          b.disabled = true;
          out.className = "test-out";
          out.textContent = "Testing…";
          try {
            const r = await api("POST", "/v1/admin/ai-status/test", { feature: f.id });
            out.className = "test-out " + (r.ok === true ? "good" : r.ok === false ? "bad" : "");
            out.textContent = r.message;
          } catch (err) { out.className = "test-out bad"; out.textContent = err.message; }
          finally { b.disabled = false; }
        } }),
        resume,
        el("button", { type: "button", class: "btn small " + (f.on ? "danger" : "primary"),
                       text: f.on ? "Switch off for everyone" : "Switch on", onclick: () => {
          if (f.on && !confirm(`Switch ${f.name} off for every counsellor?`)) return;
          aisDo({ do: "feature", feature: f.id, on: !f.on });
        } })),
      out);
  }));

  const scopeName = { ai: "AI (scripts, guides, Consult)", videos: "Video edits", all: "All AI" };
  const stopped = el("div", { class: "card" }, el("h2", { text: "Stopped accounts" }),
    d.stopped.length ? null : el("p", { class: "muted", text: "None. Every account is working." }),
    ...d.stopped.map((s) => el("div", { class: "ai-stopped" },
      el("span", {}, el("strong", { text: s.name || s.email || s.clinician_id.slice(0, 8) }),
        el("span", { class: "muted", text: (s.email ? " · " + s.email : "") + " · " + (scopeName[s.scope] || "AI") + " · " +
          (s.reason === "misuse" ? "very many requests: off until switched back on"
            : `repeated failures · waiting ${aisWaited(s.since)}${s.reminded ? " · ticket Urgent" : ""}`) })),
      el("span", { class: "actions" },
        s.ticket_id ? aisButton({ label: "Open ticket", do: "ticket", ticket_id: s.ticket_id }, "ghost") : null,
        aisButton({ label: "Switch back on", do: "unblock", clinician_id: s.clinician_id, scope: s.scope }, "primary")))));

  const inputs = {};
  const limits = el("div", { class: "ai-limits" }, ...Object.entries(d.limits).flatMap(([k, v]) => {
    const id = "limit-" + k;
    inputs[k] = el("input", { id, type: "number", min: "0", step: "1", value: String(v) });
    return [el("label", { for: id, text: d.limit_names[k] || k }), inputs[k]];
  }));
  const save = el("button", { type: "button", class: "btn primary", text: "Save limits", onclick: async () => {
    const changed = {};
    for (const [k, input] of Object.entries(inputs)) {
      const n = Number(input.value);
      if (n !== d.limits[k]) changed[k] = n;
    }
    if (!Object.keys(changed).length) { toast("Nothing changed"); return; }
    try { renderAiStatus(await api("PUT", "/v1/admin/ai-status/limits", { limits: changed })); toast("Limits saved"); loadAlerts(); }
    catch (e) { if (e.message !== "signed-out") toast(e.message); }
  } });

  const srv = d.server || {};
  const server = el("div", { class: "card" }, el("h2", { text: "Server limits" }),
    el("p", { text: `Copies of the server at most: ${srv.server_max_instances || "not set by this deploy"}` }),
    el("p", { text: `Videos edited at the same time at most: ${srv.video_max_workers || 3}` }),
    el("p", { class: "muted small", text: "Set by the deploy, not here. Live load and the bill are in Google Cloud (Cloud Run and Billing → Budgets & alerts)." }));

  put(body, bars, feats, stopped,
    el("div", { class: "card" }, el("h2", { text: "Limits" }),
      el("p", { class: "muted", text: "Genuine counsellors never come near these. They stop runaway errors, misuse and runaway costs." }),
      limits, el("div", { class: "actions" }, save)),
    server);
}

function wireAiStatus() {
  $("refresh-aistatus").addEventListener("click", loadAiStatus);
  setInterval(() => { if (!$("view-admin").hidden) loadAlerts(); }, 60_000);    // new problems without a reload
}
