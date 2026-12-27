// AI status and the red alerts (owner, 27 Dec 2026; app/ai_gate.py, docs/AI-LIMITS.md). Alerts show at the top of
// every tab until dismissed: what stopped, why, since when, when it restarts. The AI status tab shows each AI feature,
// today's numbers, Test now (one tiny real request, only when pressed), switches, Resume now, stopped accounts and
// the limits.
"use strict";

const AIS_TIME = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "");

async function loadAlerts() {
  let d;
  try { d = await api("GET", "/v1/admin/alerts"); } catch { return; }    // before migration 038: nothing to show
  renderAlerts(d.alerts);
}

function renderAlerts(alerts) {
  put($("admin-alerts"), ...alerts.map((a) => el("div", { class: "admin-alert", role: "alert" },
    icon("warn"),
    el("div", {}, el("strong", { text: a.title }), el("span", { text: a.message }),
      el("span", { class: "when", text: "Since " + AIS_TIME(a.created_at) })),
    el("span", { class: "actions" },
      el("button", { type: "button", class: "btn ghost small", text: "AI status", onclick: () => selectView("aistatus") }),
      el("button", { type: "button", class: "btn ghost small", text: "Dismiss", onclick: async () => {
        try { renderAlerts((await api("POST", `/v1/admin/alerts/${a.id}/dismiss`)).alerts); }
        catch (e) { if (e.message !== "signed-out") toast(e.message); }
      } })))));
}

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

async function aiAct(method, path, payload, done) {
  try {
    const d = await api(method, path, payload);
    renderAiStatus(d);
    if (done) toast(done);
    loadAlerts();
  } catch (e) { if (e.message !== "signed-out") toast(e.message); }
}

function renderAiStatus(d) {
  const body = $("aistatus-body");
  const feats = el("div", { class: "ai-feats" }, ...d.features.map((f) => {
    const out = el("div", { class: "test-out" });
    const state = el("span", { class: "pill " + (f.state === "Working" ? "ok" : "crisis"), text: f.state });
    return el("div", { class: "ai-feat " + f.state.toLowerCase() },
      el("div", { class: "ai-feat-head" }, el("strong", { text: f.name }), state),
      f.reason ? el("span", { text: f.reason + (f.until ? " · restarts " + AIS_TIME(f.until) : "") }) : null,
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
        el("button", { type: "button", class: "btn small " + (f.on ? "danger" : "primary"),
                       text: f.on ? "Switch off for everyone" : "Switch on", onclick: () => {
          if (f.on && !confirm(`Switch ${f.name} off for every counsellor?`)) return;
          aiAct("PUT", "/v1/admin/ai-status/features", { feature: f.id, on: !f.on },
                `${f.name} switched ${f.on ? "off" : "on"}`);
        } })),
      out);
  }));

  const spend = el("p", { class: "muted",
    text: `Today's estimated AI spend on our key: ${d.spend_today_inr == null ? "—" : "₹" + d.spend_today_inr.toLocaleString("en-IN")}` +
          (d.limits.daily_spend_inr ? ` of the ₹${d.limits.daily_spend_inr.toLocaleString("en-IN")} ceiling.` : " (no ceiling).") +
          " Counsellors' own keys aren't counted." });

  const pause = d.pause ? el("div", { class: "admin-alert" }, icon("warn"),
    el("div", {}, el("strong", { text: d.pause.reason === "spend" ? "AI writing paused: daily spending ceiling reached"
      : "AI writing paused for everyone: too many failures" }),
    el("span", { text: "Restarts by itself at " + AIS_TIME(d.pause.until) + "." })),
    el("button", { type: "button", class: "btn primary small", text: "Resume now",
                   onclick: () => aiAct("POST", "/v1/admin/ai-status/resume", null, "AI writing resumed") })) : null;

  const stopped = el("div", { class: "card" }, el("h2", { text: "Stopped accounts" }),
    d.stopped.length ? null : el("p", { class: "muted", text: "None. Every account's AI is on." }),
    ...d.stopped.map((s) => el("div", { class: "ai-stopped" },
      el("span", {}, el("strong", { text: s.name || s.email || s.clinician_id.slice(0, 8) }),
        el("span", { class: "muted", text: (s.email ? " · " + s.email : "") + " · " +
          (s.reason === "misuse" ? "very many requests: off until switched back on"
            : "repeated failures: until " + AIS_TIME(s.until)) })),
      el("button", { type: "button", class: "btn ghost small", text: "Switch back on",
                     onclick: () => aiAct("POST", "/v1/admin/ai-status/unblock", { clinician_id: s.clinician_id },
                                          "Switched back on") }))));

  const inputs = {};
  const limits = el("div", { class: "ai-limits" }, ...Object.entries(d.limits).flatMap(([k, v]) => {
    const id = "limit-" + k;
    inputs[k] = el("input", { id, type: "number", min: "0", step: "1", value: String(v) });
    return [el("label", { for: id, text: d.limit_names[k] || k }), inputs[k]];
  }));
  const save = el("button", { type: "button", class: "btn primary", text: "Save limits", onclick: () => {
    const changed = {};
    for (const [k, input] of Object.entries(inputs)) {
      const n = Number(input.value);
      if (n !== d.limits[k]) changed[k] = n;
    }
    if (!Object.keys(changed).length) { toast("Nothing changed"); return; }
    aiAct("PUT", "/v1/admin/ai-status/limits", { limits: changed }, "Limits saved");
  } });

  put(body, pause, spend, feats, stopped,
    el("div", { class: "card" }, el("h2", { text: "Limits" }),
      el("p", { class: "muted", text: "Genuine counsellors never come near these. They stop runaway errors and misuse." }),
      limits, el("div", { class: "actions" }, save)));
}

function wireAiStatus() {
  $("refresh-aistatus").addEventListener("click", loadAiStatus);
  setInterval(() => { if (!$("view-admin").hidden) loadAlerts(); }, 60_000);    // new alerts without a reload
}
