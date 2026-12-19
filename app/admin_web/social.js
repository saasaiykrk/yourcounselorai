// YourCounselor web admin: Social (schedule posts to the owner's LinkedIn, Facebook Page and Instagram).
// Uses admin.js and billing.js helpers (el, put, api, empty, skeletons, toast, busy, when, field, check).
// Shown only when the server has SOCIAL_ENABLED=1. Accounts and posts are shared by every admin.
// Files go straight to the private bucket with a short-lived signed link. Tokens never reach this page.
"use strict";

const NETWORK = { linkedin: "LinkedIn", facebook: "Facebook Page", instagram: "Instagram" };
const POST_STATUS = { draft: ["Draft", "grey"], scheduled: ["Scheduled", ""], publishing: ["Publishing", "check"],
  done: ["Posted", "ok"], partial: ["Partly posted", "check"], failed: ["Failed", "crisis"], cancelled: ["Cancelled", "grey"] };
const LIMIT = { linkedin: 3000, facebook: 5000, instagram: 2200 };
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

let socialState = null;
let socialMonth = null;          // "YYYY-MM" shown in the calendar
let composer = null;             // { editing, media: [{id, kind, filename, url}] }

function pad2(n) { return String(n).padStart(2, "0"); }
function localToday() { const d = new Date(); return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`; }

async function loadSocialSwitch() {
  try {
    const d = await api("GET", "/v1/admin/social");
    $("tab-social").hidden = !d.enabled;
  } catch { $("tab-social").hidden = true; }
}

async function loadSocial() {
  const box = $("social-body");
  box.replaceChildren(...skeletons(3));
  try { socialState = await api("GET", "/v1/admin/social"); }
  catch (e) { if (e.message !== "signed-out") put(box, empty("Couldn't load Social. Try Refresh.", "warn")); return; }
  if (!socialState.enabled) { put(box, empty("The social scheduler is switched off on the server (SOCIAL_ENABLED).")); return; }
  if (!socialMonth) socialMonth = localToday().slice(0, 7);
  if (!composer) composer = { editing: null, media: [] };
  put(box, accountsPanel(), composerPanel(), bulkPanel(), el("section", { class: "panel", id: "social-cal" }));
  loadCalendar();
}

// --- accounts ---------------------------------------------------------------------------------------------------
function accountsPanel() {
  const s = socialState;
  const rows = s.accounts.map((a) => el("div", { class: "row-item social-acct" },
    el("span", { class: "pill", text: NETWORK[a.provider] }),
    el("b", { text: a.name }),
    a.expired ? el("span", { class: "pill crisis", text: "Sign-in expired: reconnect" })
      : a.expiring_soon ? el("span", { class: "pill check", text: `Reconnect within ${a.days_left} days` })
      : a.days_left != null ? el("span", { class: "muted small", text: `Sign-in valid ${a.days_left} more days` }) : null,
    el("button", { type: "button", class: "btn link small", text: "Disconnect", onclick: () => disconnect(a) })));
  const connectBtn = (flow, label) => {
    const b = el("button", { type: "button", class: "btn primary small", text: label, onclick: (e) => connect(flow, e.currentTarget) });
    b.disabled = !(s.ready[flow] && s.can_store_tokens);
    return b;
  };
  const warn = [];
  if (!s.can_store_tokens) warn.push("Tokens can't be stored until BYOK_ENCRYPTION_KEY is set on the server.");
  if (!s.ready.linkedin) warn.push("LinkedIn app keys are not set on the server (LINKEDIN_CLIENT_ID / LINKEDIN_CLIENT_SECRET).");
  if (!s.ready.meta) warn.push("Meta app keys are not set on the server (META_APP_ID / META_APP_SECRET).");
  if (!s.scheduler_ready) warn.push("CRON_TOKEN is not set, so Cloud Scheduler can't publish yet.");
  return el("section", { class: "panel" },
    el("div", { class: "panel-head" }, el("h2", { text: "Connected accounts" }),
      el("div", { class: "chips" }, connectBtn("linkedin", "Connect LinkedIn"), connectBtn("meta", "Connect Facebook + Instagram"))),
    rows.length ? el("div", { class: "list" }, ...rows) : empty("No accounts yet. Connect LinkedIn first."),
    ...warn.map((w) => el("p", { class: "error small", text: w })),
    el("p", { class: "muted small", text: "Every admin sees and uses these accounts and the schedule below. Signing out changes nothing." }),
    el("details", {}, el("summary", { class: "muted small", text: "Redirect URLs for the developer apps" }),
      el("p", { class: "mono small", text: "LinkedIn: " + s.redirect_uris.linkedin }),
      el("p", { class: "mono small", text: "Meta: " + s.redirect_uris.meta })));
}

async function connect(flow, btn) {
  await busy(btn, async () => {
    try { const d = await api("GET", "/v1/admin/social/connect/" + flow); window.location.assign(d.url); }
    catch (e) { if (e.message !== "signed-out") toast(e.message); }
  });
}

async function disconnect(a) {
  if (!window.confirm(`Disconnect ${a.name}? Scheduled posts for it will fail until you connect it again.`)) return;
  try { await api("DELETE", "/v1/admin/social/accounts/" + a.id); toast("Disconnected"); loadSocial(); }
  catch (e) { if (e.message !== "signed-out") toast(e.message); }
}

function accountChecks(prefix, picked) {
  return socialState.accounts.map((a) => {
    const c = check(`${a.name}`, picked ? picked.includes(a.id) : true, NETWORK[a.provider]);
    c.box.dataset.account = a.id;
    c.box.dataset.provider = a.provider;
    c.box.name = prefix;
    return c;
  });
}

function pickedAccounts(checks) { return checks.filter((c) => c.box.checked).map((c) => c.box.dataset.account); }

// --- composer ---------------------------------------------------------------------------------------------------
function composerPanel() {
  const p = composer.editing;
  const text = el("textarea", { rows: "7", maxlength: "5000", placeholder: "Write the post…" });
  text.value = p ? p.text : "";
  const counter = el("p", { class: "muted small" });
  const checks = accountChecks("compose-acct", p ? p.account_ids : null);
  const updateCount = () => {
    const nets = [...new Set(checks.filter((c) => c.box.checked).map((c) => c.box.dataset.provider))];
    const lim = nets.length ? Math.min(...nets.map((n) => LIMIT[n])) : 3000;
    counter.textContent = `${text.value.length} / ${lim} characters` + (text.value.length > lim ? " (too long)" : "");
  };
  text.addEventListener("input", updateCount);
  checks.forEach((c) => c.box.addEventListener("change", updateCount));
  updateCount();

  const [d0, t0] = p ? p.local.split(" ") : [localToday(), "10:00"];
  const date = el("input", { type: "date", value: d0 });
  const time = el("input", { type: "time", value: t0, step: "300" });
  const files = el("input", { type: "file", accept: "image/jpeg,image/png,video/mp4,video/quicktime", multiple: "" });
  const mediaBox = el("div", { class: "social-media" });
  const err = el("p", { class: "error" });
  const drawMedia = () => put(mediaBox, ...composer.media.map((m, i) => el("div", { class: "social-thumb" },
    m.kind === "image" && m.url && !m.url.startsWith("memory://") ? el("img", { src: m.url, alt: m.filename || "image" })
      : el("span", { class: "pill grey", text: m.kind === "video" ? "Video" : "Image" }),
    el("span", { class: "muted small", text: m.filename || "" }),
    el("button", { type: "button", class: "btn link small", text: "Remove",
      onclick: () => { composer.media.splice(i, 1); drawMedia(); } }))));
  drawMedia();
  files.addEventListener("change", async () => {
    err.textContent = "";
    for (const f of files.files) {
      try { composer.media.push(await uploadFile(f)); drawMedia(); }
      catch (e) { if (e.message !== "signed-out") err.textContent = `${f.name}: ${e.message}`; }
    }
    files.value = "";
  });

  const send = (mode) => async (e) => {
    const btn = e.currentTarget;
    err.textContent = "";
    await busy(btn, async () => {
      const body = { text: text.value, account_ids: pickedAccounts(checks), media_ids: composer.media.map((m) => m.id),
        date: date.value, time: time.value, mode };
      try {
        if (composer.editing) await api("PUT", "/v1/admin/social/posts/" + composer.editing.id, body);
        else await api("POST", "/v1/admin/social/posts", body);
        toast(mode === "now" ? "Queued: goes out within 15 minutes" : mode === "draft" ? "Draft saved" : "Scheduled");
        composer = { editing: null, media: [] };
        loadSocial();
      } catch (e2) {
        if (e2.message === "signed-out") return;
        err.textContent = e2.data && e2.data.problems ? e2.data.problems.join(" · ") : e2.message;
      }
    });
  };

  return el("section", { class: "panel", id: "social-compose" },
    el("div", { class: "panel-head" }, el("h2", { text: p ? "Edit post" : "New post" }),
      p ? el("button", { type: "button", class: "btn link small", text: "Stop editing",
        onclick: () => { composer = { editing: null, media: [] }; loadSocial(); } }) : null),
    field("Text", text), counter,
    el("div", { class: "field" }, el("label", { text: "Post to" }), el("div", { class: "checks" }, ...checks.map((c) => c.node))),
    field("Images or video", files, "JPEG/PNG up to 8 MB, or one MP4/MOV video up to 500 MB. Instagram needs at least one."),
    mediaBox,
    el("div", { class: "form-grid" }, field(`Date (${socialState.timezone})`, date), field("Time", time)),
    err,
    el("div", { class: "chips" },
      el("button", { type: "button", class: "btn primary", text: p ? "Save and schedule" : "Schedule", onclick: send("schedule") }),
      el("button", { type: "button", class: "btn ghost", text: "Save as draft", onclick: send("draft") }),
      el("button", { type: "button", class: "btn ghost", text: "Post now", onclick: send("now") })));
}

async function uploadFile(f) {
  const up = await api("POST", "/v1/admin/social/media", { content_type: f.type, filename: f.name });
  if (f.size > up.max_bytes) throw new Error(`too large (max ${Math.round(up.max_bytes / 1048576)} MB)`);
  if (!up.upload_url.startsWith("memory://")) {
    const r = await fetch(up.upload_url, { method: "PUT", headers: { "Content-Type": up.content_type }, body: f });
    if (!r.ok) throw new Error("upload failed (" + r.status + ")");
    return await api("POST", `/v1/admin/social/media/${up.media.id}/done`);
  }
  return { ...up.media, url: "" };      // dev mode: nothing is stored
}

// --- bulk import ------------------------------------------------------------------------------------------------
function parseCsv(src) {
  const rows = []; let row = []; let cell = ""; let q = false;
  for (let i = 0; i < src.length; i++) {
    const ch = src[i];
    if (q) {
      if (ch === '"' && src[i + 1] === '"') { cell += '"'; i++; }
      else if (ch === '"') q = false;
      else cell += ch;
    } else if (ch === '"') q = true;
    else if (ch === ",") { row.push(cell); cell = ""; }
    else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && src[i + 1] === "\n") i++;
      row.push(cell); rows.push(row); row = []; cell = "";
    } else cell += ch;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows.filter((r) => r.some((c) => c.trim()));
}

// JSON (array of strings or {text, date, time}), CSV (a text/content/post column; optional date, time), or plain
// text with posts separated by a line of three dashes (---).
function parsePosts(src, name) {
  const s = src.replace(/^\uFEFF/, "").trim();
  if (!s) return [];
  const textOf = (o) => (typeof o === "string" ? o : o.text || o.content || o.post || o.body || "");
  if (/\.json$/i.test(name) || s.startsWith("[") || s.startsWith("{")) {
    let d = JSON.parse(s);
    if (!Array.isArray(d)) d = d.posts || [];
    return d.map((o) => ({ text: String(textOf(o)).trim(), date: o.date || "", time: o.time || "" })).filter((p) => p.text);
  }
  if (/\.csv$/i.test(name)) {
    const rows = parseCsv(s);
    const head = rows[0].map((h) => h.trim().toLowerCase());
    const ti = head.findIndex((h) => ["text", "content", "post", "body"].includes(h));
    if (ti < 0) throw new Error("The CSV needs a column named text (or content / post).");
    const di = head.indexOf("date"), hi = head.indexOf("time");
    return rows.slice(1).map((r) => ({ text: (r[ti] || "").trim(), date: di >= 0 ? (r[di] || "").trim() : "",
      time: hi >= 0 ? (r[hi] || "").trim() : "" })).filter((p) => p.text);
  }
  return s.split(/\n\s*---+\s*\n/).map((t) => ({ text: t.trim(), date: "", time: "" })).filter((p) => p.text);
}

function bulkPanel() {
  const files = el("input", { type: "file", accept: ".csv,.json,.txt,.md", multiple: "" });
  const paste = el("textarea", { rows: "4", placeholder: "Or paste posts here, separated by a line with ---" });
  const start = el("input", { type: "date", value: localToday() });
  const times = el("input", { value: "09:30, 13:00, 18:30", placeholder: "e.g. 09:30, 18:30" });
  const skips = WEEKDAYS.map((d) => check(d, false));
  const checks = accountChecks("bulk-acct", socialState.accounts.filter((a) => a.provider === "linkedin").map((a) => a.id));
  const out = el("div", {});
  let posts = [];
  let label = "";

  const read = async () => {
    posts = []; label = "";
    for (const f of files.files) { posts.push(...parsePosts(await f.text(), f.name)); label = label || f.name; }
    if (paste.value.trim()) posts.push(...parsePosts(paste.value, "pasted.txt"));
    if (!posts.length) throw new Error("No posts found. Check the file format.");
  };
  const body = (dry) => ({ posts, account_ids: pickedAccounts(checks), start_date: start.value,
    times: times.value.split(",").map((t) => t.trim()).filter(Boolean),
    skip_days: skips.map((c, i) => (c.box.checked ? i : -1)).filter((i) => i >= 0),
    source: label ? "Import: " + label.slice(0, 60) : "", dry_run: dry });

  const preview = async (e) => busy(e.currentTarget, async () => {
    put(out);
    try {
      await read();
      const d = await api("POST", "/v1/admin/social/bulk", body(true));
      const sample = [...d.first, ...(d.last.length ? [{ row: "…", local: "", text: "" }] : []), ...d.last];
      put(out,
        el("p", {}, el("b", { text: `${d.count} posts` }), ` from ${sample[0] ? sample[0].local : ""} to ${d.ends || ""}.`),
        table(["#", "When", "Starts with"], sample.map((r) => [r.row, r.local, r.text])),
        d.problem_count ? el("div", {}, el("p", { class: "error", text: `${d.problem_count} problems. Fix them before importing:` }),
          table(["Row", "Problem"], d.problems.map((p) => [p.row, p.problem]))) : null,
        d.problem_count ? null : el("button", { type: "button", class: "btn primary", text: `Import ${d.count} posts`,
          onclick: (e2) => busy(e2.currentTarget, async () => {
            try {
              const r = await api("POST", "/v1/admin/social/bulk", body(false));
              toast(`${r.created} posts scheduled`); loadSocial();
            } catch (e3) { if (e3.message !== "signed-out") put(out, el("p", { class: "error", text: e3.message })); }
          }) }));
    } catch (err) { if (err.message !== "signed-out") put(out, el("p", { class: "error", text: err.message })); }
  });

  return el("section", { class: "panel" },
    el("div", { class: "panel-head" }, el("h2", { text: "Bulk import" })),
    el("p", { class: "muted small", text: "CSV with a text column (optional date YYYY-MM-DD and time HH:MM), JSON, or text files with " +
      "posts separated by ---. Posts without their own date are spread over the days and times below. Text only; add " +
      "images later with Edit." }),
    field("Files", files), field("Paste", paste),
    el("div", { class: "form-grid" }, field("Start on", start), field("Times each day", times, "Up to 6, 24-hour clock")),
    el("div", { class: "field" }, el("label", { text: "Skip these days" }), el("div", { class: "checks" }, ...skips.map((c) => c.node))),
    el("div", { class: "field" }, el("label", { text: "Post to" }), el("div", { class: "checks" }, ...checks.map((c) => c.node))),
    el("button", { type: "button", class: "btn ghost", text: "Preview", onclick: preview }), out);
}

// --- calendar ---------------------------------------------------------------------------------------------------
function shiftMonth(m, by) {
  const [y, mo] = m.split("-").map(Number);
  const d = new Date(y, mo - 1 + by, 1);
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}`;
}

async function loadCalendar() {
  const box = $("social-cal");
  if (!box) return;
  const [y, m] = socialMonth.split("-").map(Number);
  const days = new Date(y, m, 0).getDate();
  put(box, ...skeletons(2));
  let d;
  try { d = await api("GET", `/v1/admin/social/posts?start=${socialMonth}-01&days=${days}`); }
  catch (e) { if (e.message !== "signed-out") put(box, empty("Couldn't load the schedule.", "warn")); return; }
  const names = Object.fromEntries(socialState.accounts.map((a) => [a.id, a.name]));
  const byDay = {};
  for (const p of d.posts) (byDay[p.local.slice(0, 10)] ||= []).push(p);
  const title = new Date(y, m - 1, 1).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
  put(box,
    el("div", { class: "panel-head" }, el("h2", { text: `Schedule · ${title}` }),
      el("div", { class: "chips" },
        el("button", { type: "button", class: "btn ghost small", text: "‹ Previous",
          onclick: () => { socialMonth = shiftMonth(socialMonth, -1); loadCalendar(); } }),
        el("button", { type: "button", class: "btn ghost small", text: "This month",
          onclick: () => { socialMonth = localToday().slice(0, 7); loadCalendar(); } }),
        el("button", { type: "button", class: "btn ghost small", text: "Next ›",
          onclick: () => { socialMonth = shiftMonth(socialMonth, 1); loadCalendar(); } }))),
    el("p", { class: "muted small", text: `${d.posts.length} posts this month · times in ${socialState.timezone} · ` +
      "Cloud Scheduler publishes every 15 minutes." }),
    d.posts.length ? el("div", { class: "social-days" }, ...Object.keys(byDay).sort().map((day) => el("div", { class: "social-day" },
      el("h3", { text: new Date(day + "T00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" }) }),
      ...byDay[day].map((p) => postRow(p, names))))) : empty("Nothing scheduled this month."));
}

function postRow(p, names) {
  const [label, tone] = POST_STATUS[p.status] || [p.status, "grey"];
  const results = p.account_ids.map((a) => {
    const r = p.results[a] || {};
    const n = names[a] || "Disconnected account";
    if (r.status === "done") return r.url ? el("a", { href: r.url, target: "_blank", rel: "noopener noreferrer", text: n + " ✓" })
      : el("span", { text: n + " ✓" });
    if (r.error) return el("span", { class: "error small", text: `${n}: ${r.error}` });
    if (r.status === "processing") return el("span", { class: "muted small", text: `${n}: Instagram is processing the video` });
    return el("span", { class: "muted small", text: n });
  });
  const act = (text, fn, cls = "btn link small") => el("button", { type: "button", class: cls, text, onclick: fn });
  const call = (method, path, msg) => async () => {
    try { await api(method, path); toast(msg); loadSocial(); } catch (e) { if (e.message !== "signed-out") toast(e.message); }
  };
  const canEdit = ["draft", "scheduled", "failed", "partial", "cancelled"].includes(p.status);
  return el("div", { class: "row-item social-post" },
    el("div", { class: "social-post-head" }, el("b", { text: p.local.slice(11) }), el("span", { class: "pill " + tone, text: label }),
      p.media.length ? el("span", { class: "pill grey", text: p.media.length === 1 ? "1 file" : `${p.media.length} files` }) : null,
      p.source ? el("span", { class: "muted small", text: p.source }) : null),
    el("p", { class: "social-text", text: p.text.length > 280 ? p.text.slice(0, 280) + "…" : p.text }),
    el("div", { class: "chips" }, ...results),
    el("div", { class: "chips" },
      canEdit ? act("Edit", () => {
        composer = { editing: p, media: p.media.map((m) => ({ ...m })) };
        loadSocial().then(() => $("social-compose")?.scrollIntoView({ behavior: "smooth" }));
      }) : null,
      ["draft", "scheduled"].includes(p.status) ? act("Cancel", call("POST", `/v1/admin/social/posts/${p.id}/cancel`, "Cancelled")) : null,
      ["failed", "partial"].includes(p.status) ? act("Retry", call("POST", `/v1/admin/social/posts/${p.id}/retry`, "Will retry within 15 minutes")) : null,
      p.status !== "publishing" ? act("Delete", async () => {
        if (window.confirm("Delete this post from the schedule? Posts already published stay on the networks.")) {
          await call("DELETE", `/v1/admin/social/posts/${p.id}`, "Deleted")();
        }
      }) : null));
}

function wireSocial() {
  $("refresh-social").addEventListener("click", () => { loadSocial(); });
}

// After LinkedIn / Facebook send the admin back: /admin/?social=ok|error&msg=…
function socialReturn() {
  const q = new URLSearchParams(window.location.search);
  if (!q.has("social")) return false;
  const msg = q.get("msg") || "";
  history.replaceState(null, "", window.location.pathname);
  if (msg) toast(msg);
  return true;
}
