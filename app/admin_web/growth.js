// Growth Studio usage (admin). Counts and estimated costs only — no content.
"use strict";

const growthRupees = (n) => "₹" + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: Number(n) < 10 ? 2 : 0 });

function growthTile(label, t) {
  return el("div", { class: "stat" },
    el("span", { class: "num", text: growthRupees(t.cost_inr) }),
    el("span", { class: "lbl", text: label }),
    el("span", { class: "muted small",
      text: `${t.scripts} scripts · ${t.guides} guides · ${t.ai_calls} AI calls · ${t.failed} failed` }));
}

function growthSection(title, node, none) {
  return el("div", { class: "card" }, el("h2", { text: title }), node || empty(none));
}

async function loadGrowthUsage() {
  const body = $("growth-body");
  put(body, el("p", { class: "muted", text: "Loading…" }));
  let d;
  try { d = await api("GET", "/v1/admin/growth/usage?days=30"); }
  catch (e) { if (e.message !== "signed-out") put(body, empty("Couldn't load usage. Try Refresh.", "warn")); return; }
  const t = d.totals;
  put(body,
    el("div", { class: "stats", id: "growth-stats" },
      growthTile("Today", t.today), growthTile("Last 7 days", t.week), growthTile("Last 30 days", t.month)),
    growthSection("By counsellor (30 days)", table(
      ["Counsellor", "Email", "Scripts", "Guides", "AI calls", "Failed", "Est. cost", "Last used", "Free today",
       "Credits left", ""],
      d.counsellors.map((c) => [c.name || "—", c.email || "—", c.scripts, c.guides, c.ai_calls, c.failed,
        growthRupees(c.cost_inr), c.last_used ? when(c.last_used) : "—", c.free_today_used ? "Used" : "—",
        c.credits_left ? `${c.credits_left} (till ${new Date(c.credits_expire).toLocaleDateString("en-IN")})` : "0",
        el("button", { type: "button", class: "btn ghost small", text: "Add credits",
          onclick: () => addGrowthCredits(c) })])), "No one has used Growth Studio yet."),
    el("div", { class: "card", id: "growth-activity" }),
    growthSection("Day by day", table(["Day", "Scripts", "Guides", "AI calls", "Est. cost"],
      d.daily.filter((r) => r.ai_calls || r.scripts || r.guides).reverse()
        .map((r) => [r.day, r.scripts, r.guides, r.ai_calls, growthRupees(r.cost_inr)])), "No activity in the last 30 days."),
    growthSection("Recent failed AI calls", table(["When", "Step", "Model", "Counsellor"],
      d.failures.map((f) => [when(f.at), f.skill, f.model, f.name || "—"])), "No failures."),
    growthSection("Recent activity (last 50 AI calls)", table(
      ["When", "Counsellor", "Step", "Model", "Tokens in / out", "Est. cost", "Result"],
      d.recent.map((r) => [when(r.at), r.name || "—", r.skill, r.model,
        `${r.input_tokens.toLocaleString("en-IN")} / ${r.output_tokens.toLocaleString("en-IN")}`, growthRupees(r.cost_inr),
        r.ok ? "OK" : "Failed"])), "No AI calls yet."),
    el("p", { class: "muted small", text: "Full server logs: Google Cloud Logging (yourcounselor-beta). " +
      "This page never shows script or guide text." }),
    el("p", { class: "muted small", text: d.prices.note || "Costs are estimates from token counts." }));
  loadGrowthActivity(7);
}

// Every script, free guide and video edit (owner, 26 Dec 2026): who, what and when. Never any text.
const GROWTH_KIND = { script: "Script", guide: "Free guide PDF", video: "Video edit" };

function growthActivityRow(r) {
  const what = r.kind === "script" ? (r.own ? "Own script" : "AI script") : GROWTH_KIND[r.kind] || r.kind;
  const detail = r.kind === "script" ? [r.status === "approved" ? "Approved" : "Draft", r.guide ? "PDF made" : ""]
    : r.kind === "guide" ? [r.pages ? `${r.pages} pages` : ""]
    : [r.mode === "full" ? "Full video" : "Edited", r.status || ""];
  return [when(r.at), r.name || "—", r.email || "—", what, (r.language || "").toUpperCase() || "—",
    detail.filter(Boolean).join(" · ") || "—"];
}

async function loadGrowthActivity(days) {
  const box = $("growth-activity");
  if (!box) return;
  const pick = el("select", { "aria-label": "Period" },
    ...[[1, "Last 24 hours"], [7, "Last 7 days"], [30, "Last 30 days"], [90, "Last 90 days"]].map(([v, t]) =>
      el("option", { value: String(v), text: t, ...(v === days ? { selected: "selected" } : {}) })));
  pick.addEventListener("change", () => loadGrowthActivity(Number(pick.value)));
  const head = el("div", { class: "card-head" }, el("h2", { text: "Every script, guide and video" }), pick);
  put(box, head, el("p", { class: "muted", text: "Loading…" }));
  let d;
  try { d = await api("GET", "/v1/admin/growth/activity?days=" + days); }
  catch (e) { if (e.message !== "signed-out") put(box, head, empty("Couldn't load the list. Try Refresh.", "warn")); return; }
  const c = d.counts;
  put(box, head,
    el("p", { class: "muted small", text: `${c.script} scripts (${c.script - c.own_scripts} AI, ${c.own_scripts} own) · ` +
      `${c.guide} free guide PDFs · ${c.video} video edits. Newest first, up to 500. No script or guide text.` }),
    d.rows.length ? table(["When", "Counsellor", "Email", "What", "Language", "Details"], d.rows.map(growthActivityRow))
      : empty("Nothing made in this period."));
}

function addGrowthCredits(c) {
  const credits = el("input", { type: "number", min: "1", max: "10000", value: "50" });
  const days = el("input", { type: "number", min: "1", max: "400", placeholder: "Empty = 12 months" });
  const reason = reasonInput("e.g. Goodwill after a failed guide");
  formDialog({ title: "Add Growth Studio credits · " + (c.name || c.email), ok: "Add credits",
    body: [el("div", { class: "form-grid" }, field("Credits", credits), field("Days valid", days)),
           el("p", { class: "muted small", text: "No payment is taken. Each script or remade guide uses 1 credit." }),
           field("Reason", reason)],
    onSubmit: async () => {
      const r = needReason(reason);
      if (!credits.value) throw new Error("Say how many credits to give.");
      await api("POST", "/v1/admin/billing/users/" + encodeURIComponent(c.clinician_id) + "/grant", {
        plan: "growth_pack", credits: Number(credits.value), days: days.value ? Number(days.value) : null, reason: r });
      toast("Credits added");
      loadGrowthUsage();
    } });
}

function wireGrowth() {
  $("refresh-growth").addEventListener("click", loadGrowthUsage);
}
