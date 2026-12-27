// Webinar demo codes (admin; owner, 27 Dec 2026). A new sign-up who types a code gets Growth Studio credits and a demo
// booking page for some hours (app/demo.py). Never the clinical assistant.
"use strict";

const demoDate = (iso) => new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });

// <input type="datetime-local"> wants local "YYYY-MM-DDTHH:MM".
function demoLocal(iso) {
  const d = new Date(iso);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function demoState(c) {
  const now = Date.now();
  if (!c.enabled) return "Off";
  if (now < Date.parse(c.starts_at)) return "Not started";
  if (now >= Date.parse(c.ends_at)) return "Ended";
  if (c.signups >= c.max_signups) return "Full";
  if (c.daily_limit && c.signups_today >= c.daily_limit) return "Full today";
  return "Open";
}

async function loadDemos() {
  const body = $("demos-body");
  put(body, el("p", { class: "muted", text: "Loading…" }));
  let d;
  try { d = await api("GET", "/v1/admin/demos"); }
  catch (e) { if (e.message !== "signed-out") put(body, empty(e.message || "Couldn't load demo codes. Try Refresh.", "warn")); return; }
  const rows = d.codes.map((c) => [
    el("strong", { text: c.code }), c.label || "—", demoState(c),
    `${c.signups} / ${c.max_signups}`, c.daily_limit ? `${c.signups_today} / ${c.daily_limit}` : String(c.signups_today),
    String(c.paid), String(c.running), `${c.credits} credits · ${c.hours} h`,
    `${demoDate(c.starts_at)} → ${demoDate(c.ends_at)}`,
    el("span", {},
      el("button", { type: "button", class: "btn ghost small", text: "Edit", onclick: () => editDemo(c) }),
      el("button", { type: "button", class: "btn ghost small", text: c.enabled ? "Switch off" : "Switch on",
        onclick: () => switchDemo(c) }),
      el("button", { type: "button", class: "btn ghost small", text: "Sign-ups", onclick: () => demoSignups(c) }))]);
  put(body,
    el("div", { class: "card" },
      el("div", { class: "row" }, el("h2", { text: "Demo codes" }),
        el("button", { type: "button", class: "btn primary", text: "New demo code", onclick: () => editDemo(null) })),
      table(["Code", "Label", "State", "Sign-ups", "Today", "Paid", "Running now", "Gives", "When", ""], rows)
        || empty("No demo codes yet. Make one for your next webinar.")),
    el("p", { class: "muted small", text: "Each person gets one demo (one per account and per mobile number). " +
      "Their demo page is hidden from search, takes 5 test bookings and emails only them. When the demo ends " +
      "without a plan the account is kept and waits on \u201cChoose a plan\u201d." }));
}

function editDemo(c) {
  const now = new Date();
  const tonight = new Date(now.getTime() + 12 * 3600 * 1000);
  const code = el("input", { required: "", maxlength: "32", placeholder: "WEBINAR27", value: c ? c.code : "" });
  if (c) code.disabled = true;
  const label = el("input", { maxlength: "80", placeholder: "e.g. Webinar 27 December", value: c ? c.label : "" });
  const max = el("input", { type: "number", min: "1", max: "100000", required: "", value: c ? c.max_signups : "100" });
  const daily = el("input", { type: "number", min: "1", max: "100000", placeholder: "No daily limit",
    value: c && c.daily_limit ? c.daily_limit : "" });
  const starts = el("input", { type: "datetime-local", required: "", value: demoLocal(c ? c.starts_at : now.toISOString()) });
  const ends = el("input", { type: "datetime-local", required: "", value: demoLocal(c ? c.ends_at : tonight.toISOString()) });
  const credits = el("input", { type: "number", min: "0", max: "100", required: "", value: c ? c.credits : "4" });
  const hours = el("input", { type: "number", min: "1", max: "168", required: "", value: c ? c.hours : "24" });
  const on = el("input", { type: "checkbox" });
  on.checked = c ? c.enabled : true;
  formDialog({ title: c ? "Edit demo code · " + c.code : "New demo code", ok: c ? "Save" : "Create code",
    body: [el("div", { class: "form-grid" },
             field("Code", code, "Letters, numbers and dashes. Counsellors type it in the app."), field("Label", label),
             field("Sign-ups in all", max), field("Sign-ups a day", daily, "Optional (India time)"),
             field("Can be used from", starts), field("Until", ends),
             field("Growth Studio credits", credits, "Given once, not daily"), field("Demo lasts (hours)", hours)),
           el("label", { class: "check-row" }, on, el("span", { text: "Switched on" }))],
    onSubmit: async () => {
      if (!starts.value || !ends.value) throw new Error("Choose when the code can be used.");
      const payload = { code: c ? c.code : code.value.trim().toUpperCase(), label: label.value.trim(),
        max_signups: Number(max.value), daily_limit: daily.value ? Number(daily.value) : null,
        starts_at: new Date(starts.value).toISOString(), ends_at: new Date(ends.value).toISOString(),
        credits: Number(credits.value), hours: Number(hours.value), enabled: on.checked };
      if (c) await api("PUT", "/v1/admin/demos/" + encodeURIComponent(c.id), payload);
      else await api("POST", "/v1/admin/demos", payload);
      toast(c ? "Demo code saved" : "Demo code created");
      loadDemos();
    } });
}

async function switchDemo(c) {
  try {
    await api("PUT", "/v1/admin/demos/" + encodeURIComponent(c.id), {
      code: c.code, label: c.label, max_signups: c.max_signups, daily_limit: c.daily_limit, starts_at: c.starts_at,
      ends_at: c.ends_at, credits: c.credits, hours: c.hours, enabled: !c.enabled });
    toast(c.enabled ? "Demo code switched off" : "Demo code switched on");
    loadDemos();
  } catch (e) { if (e.message !== "signed-out") toast(e.message); }
}

async function demoSignups(c) {
  let d;
  try { d = await api("GET", "/v1/admin/demos/" + encodeURIComponent(c.id) + "/signups"); }
  catch (e) { if (e.message !== "signed-out") toast(e.message); return; }
  const now = Date.now();
  formDialog({ title: `Sign-ups · ${c.code} (${d.signups.length})`, ok: "Close",
    body: [table(["Name", "Email", "Mobile", "Signed up", "Demo", "Plan"], d.signups.map((s) => [
      s.name || "—", s.email || "—", s.mobile || "—", demoDate(s.signed_up),
      Date.parse(s.ends_at) > now ? "Running" : "Ended", s.paid ? "Bought" : "—"]))
      || empty("No one has used this code yet.")],
    onSubmit: async () => {} });
}

function wireDemos() {
  $("refresh-demos").addEventListener("click", loadDemos);
}
