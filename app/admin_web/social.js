// YourCounselor web admin: Social (schedule posts to the owner's LinkedIn, Facebook Page and Instagram).
// Uses admin.js and billing.js helpers (el, put, api, empty, skeletons, toast, busy, field, check, table).
// Shown only when the server has SOCIAL_ENABLED=1. Accounts and posts are shared by every admin.
// Files go straight to the private bucket with a short-lived signed link. Tokens never reach this page.
// Layout: four tabs (Calendar, New post, Bulk import, Accounts) so each screen does one job.
"use strict";

const NETWORK = { linkedin: "LinkedIn", facebook: "Facebook Page", instagram: "Instagram" };
const NET_BADGE = { linkedin: "in", facebook: "f", instagram: "IG" };
const POST_STATUS = { draft: ["Draft", "grey"], scheduled: ["Scheduled", ""], publishing: ["Posting now", "check"],
  done: ["Posted", "ok"], partial: ["Partly posted", "check"], failed: ["Failed", "crisis"], cancelled: ["Cancelled", "grey"] };
const LIMIT = { linkedin: 3000, facebook: 5000, instagram: 2200 };
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const TABS = [["calendar", "Calendar"], ["compose", "New post"], ["bulk", "Bulk import"], ["accounts", "Accounts"]];
const FILTERS = [["all", "All"], ["upcoming", "Upcoming"], ["done", "Posted"], ["attention", "Needs attention"]];

let socialState = null;
let socialTab = null;            // one of TABS
let socialMonth = null;          // "YYYY-MM" shown in the calendar
let calView = null;              // "month" | "list"
let calFilter = "all";
let monthPosts = [];
let composer = null;             // { editing, media: [{id, kind, filename, url}], text, accounts, date, time }

function pad2(n) { return String(n).padStart(2, "0"); }
function isoDay(d) { return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`; }
function localToday() { return isoDay(new Date()); }
function addDays(day, n) { const d = new Date(day + "T00:00"); d.setDate(d.getDate() + n); return isoDay(d); }
function nowLocal() { const d = new Date(); return `${isoDay(d)} ${pad2(d.getHours())}:${pad2(d.getMinutes())}`; }
function niceTime(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return `${((h + 11) % 12) + 1}:${pad2(m)} ${h < 12 ? "AM" : "PM"}`;
}
function niceDay(day, opts = { weekday: "short", day: "numeric", month: "short" }) {
  if (day === localToday()) return "Today";
  if (day === addDays(localToday(), 1)) return "Tomorrow";
  return new Date(day + "T00:00").toLocaleDateString("en-IN", opts);
}
function niceWhen(local) { return `${niceDay(local.slice(0, 10))}, ${niceTime(local.slice(11, 16))}`; }
function newComposer(extra = {}) { return { editing: null, media: [], text: "", accounts: null, date: "", time: "", ...extra }; }
function quiet(e) { return e && e.message === "signed-out"; }

function badge(provider) { return el("span", { class: "net net-" + provider, title: NETWORK[provider], text: NET_BADGE[provider] }); }
function accountById(id) { return socialState.accounts.find((a) => a.id === id); }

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
  catch (e) { if (!quiet(e)) put(box, empty("Couldn't load Social. Try Refresh.", "warn")); return; }
  if (!socialState.enabled) { put(box, empty("The social scheduler is switched off on the server (SOCIAL_ENABLED).")); return; }
  if (!socialMonth) socialMonth = localToday().slice(0, 7);
  if (!calView) calView = window.matchMedia("(max-width: 700px)").matches ? "list" : "month";
  if (!composer) composer = newComposer();
  if (!socialTab) socialTab = socialState.accounts.length ? "calendar" : "accounts";
  drawSocial();
}

function goTab(tab) { socialTab = tab; drawSocial(); window.scrollTo({ top: 0, behavior: "smooth" }); }

function drawSocial() {
  const s = socialState;
  const sum = s.summary || { scheduled: 0, failed: 0 };
  const expired = s.accounts.filter((a) => a.expired || a.expiring_soon);
  const tabs = el("div", { class: "seg social-tabs", role: "tablist" }, ...TABS.map(([id, label]) => el("button", {
    type: "button", role: "tab", "aria-pressed": String(socialTab === id), text: label, onclick: () => goTab(id) })));
  const stat = (num, label, tone, onclick) => el(onclick ? "button" : "div",
    { class: "social-stat" + (tone ? " " + tone : ""), ...(onclick ? { type: "button", onclick } : {}) },
    el("b", { text: String(num) }), el("span", { text: label }));
  const strip = el("div", { class: "social-stats" },
    stat(sum.scheduled, "scheduled", "", () => { calFilter = "upcoming"; calView = "list"; goTab("calendar"); }),
    stat(sum.failed, sum.failed === 1 ? "needs attention" : "need attention", sum.failed ? "bad" : "",
      sum.failed ? () => { calFilter = "attention"; calView = "list"; goTab("calendar"); } : null),
    stat(s.accounts.length, s.accounts.length === 1 ? "account connected" : "accounts connected", "", () => goTab("accounts")));
  const alerts = expired.map((a) => el("div", { class: "social-alert" + (a.expired ? " bad" : "") },
    badge(a.provider),
    el("span", { text: a.expired ? `${a.name}: the sign-in has expired. Reconnect to keep posting.`
      : `${a.name}: reconnect within ${a.days_left} days to keep posting.` }),
    el("button", { type: "button", class: "btn small primary", text: "Reconnect",
      onclick: (e) => connect(a.provider === "linkedin" ? "linkedin" : "meta", e.currentTarget) })));
  const view = { calendar: calendarView, compose: composerView, bulk: bulkView, accounts: accountsView }[socialTab]();
  put($("social-body"), el("div", { class: "social-top" }, tabs, socialTab === "compose" ? null :
    el("button", { type: "button", class: "btn primary", onclick: () => { composer = newComposer(); goTab("compose"); } },
      el("span", { text: "+ New post" }))), strip, ...alerts, view);
}

// --- accounts ---------------------------------------------------------------------------------------------------
function accountsView() {
  const s = socialState;
  const can = (flow) => s.ready[flow] && s.can_store_tokens;
  const connectCard = (flow, title, text, nets) => {
    const b = el("button", { type: "button", class: "btn primary", text: "Connect", onclick: (e) => connect(flow, e.currentTarget) });
    b.disabled = !can(flow);
    return el("div", { class: "social-connect" }, el("div", { class: "nets" }, ...nets.map(badge)),
      el("div", {}, el("b", { text: title }), el("p", { class: "muted small", text })), b);
  };
  const cards = s.accounts.map((a) => el("div", { class: "social-acct" + (a.expired ? " bad" : "") },
    badge(a.provider),
    el("div", { class: "grow" }, el("b", { text: a.name }), el("p", { class: "muted small", text: NETWORK[a.provider] })),
    a.expired ? el("span", { class: "pill crisis", text: "Expired" })
      : a.expiring_soon ? el("span", { class: "pill check", text: `${a.days_left} days left` })
      : el("span", { class: "pill ok", text: "Ready" }),
    el("button", { type: "button", class: "btn link small", text: "Disconnect", onclick: () => disconnect(a) })));
  const warn = [];
  if (!s.can_store_tokens) warn.push("Tokens can't be stored until BYOK_ENCRYPTION_KEY is set on the server.");
  if (!s.ready.linkedin) warn.push("LinkedIn app keys are not set (LINKEDIN_CLIENT_ID / LINKEDIN_CLIENT_SECRET).");
  if (!s.ready.meta) warn.push("Meta app keys are not set (META_APP_ID / META_APP_SECRET).");
  if (!s.scheduler_ready) warn.push("CRON_TOKEN is not set, so scheduled posts can't go out yet.");
  return el("div", { class: "social-stack" },
    el("section", { class: "panel" },
      el("div", { class: "panel-head" }, el("h2", { text: "Your accounts" })),
      cards.length ? el("div", { class: "social-accts" }, ...cards) : empty("No accounts yet. Connect one below to start."),
      el("p", { class: "muted small social-note", text: "Every admin sees and uses these accounts and the schedule. Signing out changes nothing." })),
    el("section", { class: "panel" },
      el("div", { class: "panel-head" }, el("h2", { text: "Add an account" })),
      el("div", { class: "social-connects" },
        connectCard("linkedin", "LinkedIn", "Posts to your personal LinkedIn profile. Reconnect every 60 days.", ["linkedin"]),
        connectCard("meta", "Facebook + Instagram", "Picks up every Facebook Page you manage and the Instagram business account linked to each.", ["facebook", "instagram"])),
      warn.length ? el("div", { class: "social-warn" }, ...warn.map((w) => el("p", { class: "small", text: w }))) : null,
      el("details", { class: "social-dev" }, el("summary", { class: "muted small", text: "For developers: redirect URLs" }),
        el("p", { class: "mono small", text: "LinkedIn: " + s.redirect_uris.linkedin }),
        el("p", { class: "mono small", text: "Meta: " + s.redirect_uris.meta }))));
}

async function connect(flow, btn) {
  await busy(btn, async () => {
    try { const d = await api("GET", "/v1/admin/social/connect/" + flow); window.location.assign(d.url); }
    catch (e) { if (!quiet(e)) toast(e.message); }
  });
}

async function disconnect(a) {
  if (!window.confirm(`Disconnect ${a.name}? Scheduled posts for it will fail until you connect it again.`)) return;
  try { await api("DELETE", "/v1/admin/social/accounts/" + a.id); toast("Disconnected"); loadSocial(); }
  catch (e) { if (!quiet(e)) toast(e.message); }
}

// Account toggles: one pill button per account, pressed = selected.
function accountPicker(picked, onchange) {
  const chosen = new Set(picked ?? socialState.accounts.map((a) => a.id));
  const node = el("div", { class: "social-picks" }, ...socialState.accounts.map((a) => {
    const b = el("button", { type: "button", class: "social-pick", "aria-pressed": String(chosen.has(a.id)),
      onclick: () => {
        if (chosen.has(a.id)) chosen.delete(a.id); else chosen.add(a.id);
        b.setAttribute("aria-pressed", String(chosen.has(a.id)));
        if (onchange) onchange();
      } }, badge(a.provider), el("span", { text: a.name }));
    return b;
  }));
  return { node, ids: () => socialState.accounts.filter((a) => chosen.has(a.id)).map((a) => a.id),
    providers: () => [...new Set(socialState.accounts.filter((a) => chosen.has(a.id)).map((a) => a.provider))] };
}

// --- composer ---------------------------------------------------------------------------------------------------
function composerView() {
  const c = composer;
  const p = c.editing;
  if (!socialState.accounts.length) {
    return el("section", { class: "panel" }, empty("Connect an account first."),
      el("div", { class: "social-center" }, el("button", { type: "button", class: "btn primary", text: "Go to Accounts",
        onclick: () => goTab("accounts") })));
  }
  const text = el("textarea", { rows: "8", maxlength: "5000", placeholder: "What would you like to share?" });
  text.value = c.text;
  const counter = el("span", { class: "muted small" });
  const err = el("p", { class: "error" });
  const previewText = el("p", { class: "social-preview-text" });
  const previewMedia = el("div", { class: "social-preview-media" });
  const previewNets = el("div", { class: "nets" });
  const picker = accountPicker(c.accounts, () => { c.accounts = picker.ids(); refresh(); });

  const refresh = () => {
    c.text = text.value;
    const nets = picker.providers();
    const lim = nets.length ? Math.min(...nets.map((n) => LIMIT[n])) : 3000;
    counter.textContent = `${text.value.length} / ${lim}`;
    counter.className = "small " + (text.value.length > lim ? "error-text" : "muted");
    previewText.textContent = text.value || "Your post will appear here.";
    previewText.classList.toggle("muted", !text.value);
    put(previewNets, ...nets.map(badge));
    put(previewMedia, ...c.media.slice(0, 4).map((m) => thumb(m)));
    put(mediaBox, ...c.media.map((m, i) => el("div", { class: "social-file" }, thumb(m),
      el("span", { class: "small", text: m.filename || (m.kind === "video" ? "Video" : "Image") }),
      el("button", { type: "button", class: "btn link small", text: "Remove",
        onclick: () => { c.media.splice(i, 1); refresh(); } }))));
    updateButton();
  };

  // media: a drop zone wrapping the file input
  const files = el("input", { type: "file", accept: "image/jpeg,image/png,video/mp4,video/quicktime", multiple: "", class: "visually-hidden" });
  const mediaBox = el("div", { class: "social-files" });
  const drop = el("label", { class: "social-drop" }, files,
    el("b", { text: "Add photos or a video" }),
    el("span", { class: "muted small", text: "Drag files here or click. JPEG/PNG up to 8 MB, or one MP4/MOV up to 500 MB." }));
  const addFiles = async (list) => {
    err.textContent = "";
    drop.classList.add("busy");
    for (const f of list) {
      try { c.media.push(await uploadFile(f)); refresh(); }
      catch (e) { if (!quiet(e)) err.textContent = `${f.name}: ${e.message}`; }
    }
    drop.classList.remove("busy");
    files.value = "";
  };
  files.addEventListener("change", () => addFiles([...files.files]));
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); addFiles([...e.dataTransfer.files]); });

  // when: quick picks plus date and time
  const [d0, t0] = p ? p.local.split(" ") : [c.date || addDays(localToday(), 1), c.time || "09:30"];
  const date = el("input", { type: "date", value: d0, min: localToday() });
  const time = el("input", { type: "time", value: t0, step: "300" });
  const quick = [[localToday(), "18:30"], [addDays(localToday(), 1), "09:30"], [addDays(localToday(), 1), "18:30"]]
    .filter(([d, t]) => `${d} ${t}` > nowLocal());
  const quickBox = el("div", { class: "chips social-quick" }, ...quick.map(([d, t]) => el("button", {
    type: "button", class: "btn ghost small", text: `${niceDay(d)} ${niceTime(t)}`,
    onclick: () => { date.value = d; time.value = t; c.date = d; c.time = t; updateButton(); } })));
  const mainBtn = el("button", { type: "button", class: "btn primary big" });
  function updateButton() {
    c.date = date.value; c.time = time.value;
    mainBtn.textContent = date.value && time.value ? `Schedule for ${niceWhen(`${date.value} ${time.value}`)}` : "Schedule";
  }
  date.addEventListener("change", updateButton);
  time.addEventListener("change", updateButton);
  text.addEventListener("input", refresh);

  const send = (mode) => async (e) => {
    err.textContent = "";
    await busy(e.currentTarget, async () => {
      const body = { text: text.value, account_ids: picker.ids(), media_ids: c.media.map((m) => m.id),
        date: date.value, time: time.value, mode };
      try {
        if (c.editing) await api("PUT", "/v1/admin/social/posts/" + c.editing.id, body);
        else await api("POST", "/v1/admin/social/posts", body);
        toast(mode === "now" ? "Queued: goes out within 15 minutes" : mode === "draft" ? "Draft saved"
          : `Scheduled for ${niceWhen(`${date.value} ${time.value}`)}`);
        if (mode !== "draft") socialMonth = (mode === "now" ? localToday() : date.value).slice(0, 7);
        composer = newComposer();
        socialTab = "calendar";
        loadSocial();
      } catch (e2) {
        if (quiet(e2)) return;
        err.textContent = e2.data && e2.data.problems ? e2.data.problems.join(" · ") : e2.message;
      }
    });
  };
  mainBtn.addEventListener("click", send("schedule"));
  refresh();

  const step = (n, title, ...kids) => el("div", { class: "social-step" },
    el("div", { class: "social-step-head" }, el("span", { class: "num", text: String(n) }), el("b", { text: title })), ...kids);

  return el("div", { class: "social-compose", id: "social-compose" },
    el("section", { class: "panel" },
      el("div", { class: "panel-head" }, el("h2", { text: p ? "Edit post" : "New post" }),
        p ? el("button", { type: "button", class: "btn link small", text: "Discard changes",
          onclick: () => { composer = newComposer(); goTab("calendar"); } }) : null),
      step(1, "Where to post", picker.node),
      step(2, "Write your post", text, el("div", { class: "social-under" }, counter), drop, mediaBox),
      step(3, "When", quickBox, el("div", { class: "form-grid" }, field("Date", date), field(`Time (${socialState.timezone})`, time))),
      err,
      el("div", { class: "social-actions" }, mainBtn,
        el("button", { type: "button", class: "btn ghost", text: "Post now", onclick: send("now") }),
        el("button", { type: "button", class: "btn ghost", text: "Save as draft", onclick: send("draft") }))),
    el("aside", { class: "panel social-preview" },
      el("div", { class: "panel-head" }, el("h2", { text: "Preview" }), previewNets),
      el("div", { class: "social-preview-card" },
        el("div", { class: "social-preview-who" }, el("span", { class: "avatar", text: "YC" }),
          el("div", {}, el("b", { text: "Your page" }), el("p", { class: "muted small", text: "Just now" }))),
        previewText, previewMedia),
      el("p", { class: "muted small", text: "Networks show the post in their own style. Instagram needs at least one photo or video." })));
}

function thumb(m) {
  return m.kind === "image" && m.url && !m.url.startsWith("memory://")
    ? el("img", { class: "social-thumb", src: m.url, alt: m.filename || "image" })
    : el("span", { class: "social-thumb ph", text: m.kind === "video" ? "▶" : "🖼" });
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

// Hashtags (a list, or one string split by spaces or commas) go on their own line under the text, each with one #.
function withTags(text, tags) {
  const t = String(text || "").trim();
  const list = (Array.isArray(tags) ? tags : String(tags || "").split(/[\s,]+/))
    .map((x) => String(x).trim().replace(/^#+/, "")).filter(Boolean).map((x) => "#" + x);
  return list.length && t ? `${t}\n\n${list.join(" ")}` : t;
}

const SAMPLE_CSV = 'text,hashtags,date,time\n' +
  '"Therapy is not about fixing you. It is about understanding you, one session at a time.","#therapy #mentalhealth #counselling",2027-01-05,09:30\n' +
  '"5 signs your child may need to talk to a counsellor:\n1. Changes in sleep\n2. Pulling away from friends\n3. Sudden drop in marks\n4. Frequent anger\n5. Losing interest in hobbies","#parenting #childmentalhealth #fabeminds",2027-01-05,18:30\n' +
  '"Burnout is real. Try this 3-step Friday check-in: What drained me? What filled me? What will I change next week?","#burnout #selfcare #worklife",,\n';
const SAMPLE_JSON = JSON.stringify([
  { text: "Therapy is not about fixing you. It is about understanding you, one session at a time.",
    hashtags: ["therapy", "mentalhealth", "counselling"], date: "2027-01-05", time: "09:30" },
  { text: "5 signs your child may need to talk to a counsellor:\n1. Changes in sleep\n2. Pulling away from friends\n3. Sudden drop in marks\n4. Frequent anger\n5. Losing interest in hobbies",
    hashtags: "#parenting #childmentalhealth #fabeminds", date: "2027-01-05", time: "18:30" },
  { text: "Burnout is real. Try this 3-step Friday check-in: What drained me? What filled me? What will I change next week?",
    hashtags: ["burnout", "selfcare", "worklife"] },
], null, 2) + "\n";

function downloadText(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = el("a", { href: url, download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Spreadsheets (Excel in India) often rewrite dates as 05/01/2027 or 5-1-2027 (day first) and times as 9:30 or
// 6:30 PM. Turn those into YYYY-MM-DD and HH:MM; anything else is passed on and the server names the row.
function normDate(v) {
  const t = String(v || "").trim();
  const m = t.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/);
  return m ? `${m[3]}-${pad2(m[2])}-${pad2(m[1])}` : t;
}
function normTime(v) {
  const t = String(v || "").trim();
  const m = t.match(/^(\d{1,2})[:.](\d{2})(?::\d{2})?\s*([AaPp][Mm])?$/);
  if (!m) return t;
  let h = Number(m[1]);
  if (m[3]) h = (h % 12) + (/p/i.test(m[3]) ? 12 : 0);
  return `${pad2(h)}:${m[2]}`;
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
    return d.map((o) => ({ text: withTags(textOf(o), typeof o === "string" ? "" : o.hashtags), date: normDate(o.date),
      time: normTime(o.time) })).filter((p) => p.text);
  }
  if (/\.csv$/i.test(name)) {
    const rows = parseCsv(s);
    const head = rows[0].map((h) => h.trim().toLowerCase());
    const ti = head.findIndex((h) => ["text", "content", "post", "body"].includes(h));
    if (ti < 0) throw new Error("The CSV needs a column named text (or content / post).");
    const di = head.indexOf("date"), hi = head.indexOf("time"), gi = head.indexOf("hashtags");
    return rows.slice(1).map((r) => ({ text: withTags(r[ti], gi >= 0 ? r[gi] : ""), date: di >= 0 ? normDate(r[di]) : "",
      time: hi >= 0 ? normTime(r[hi]) : "" })).filter((p) => p.text);
  }
  return s.split(/\n\s*---+\s*\n/).map((t) => ({ text: t.trim(), date: "", time: "" })).filter((p) => p.text);
}

function bulkView() {
  if (!socialState.accounts.length) {
    return el("section", { class: "panel" }, empty("Connect an account first."),
      el("div", { class: "social-center" }, el("button", { type: "button", class: "btn primary", text: "Go to Accounts",
        onclick: () => goTab("accounts") })));
  }
  const files = el("input", { type: "file", accept: ".csv,.json,.txt,.md", multiple: "", class: "visually-hidden" });
  const fileName = el("span", { class: "muted small", text: "CSV, JSON or text files" });
  const drop = el("label", { class: "social-drop" }, files, el("b", { text: "Choose a file of posts" }), fileName);
  files.addEventListener("change", () => {
    fileName.textContent = files.files.length ? [...files.files].map((f) => f.name).join(", ") : "CSV, JSON or text files";
  });
  const paste = el("textarea", { rows: "4", placeholder: "Or paste posts here. Put a line with --- between posts." });
  const start = el("input", { type: "date", value: addDays(localToday(), 1), min: localToday() });
  const times = el("input", { value: "09:30, 18:30", placeholder: "e.g. 09:30, 18:30" });
  const perDay = el("div", { class: "chips social-quick" }, ...[["Once a day", "09:30"], ["Twice a day", "09:30, 18:30"],
    ["3 times a day", "09:30, 13:00, 18:30"]].map(([label, v]) => el("button", { type: "button", class: "btn ghost small",
    text: label, onclick: () => { times.value = v; } })));
  const skipSet = new Set([6]);
  const skips = el("div", { class: "social-picks" }, ...WEEKDAYS.map((d, i) => {
    const b = el("button", { type: "button", class: "social-pick day", "aria-pressed": String(!skipSet.has(i)), text: d,
      onclick: () => { if (skipSet.has(i)) skipSet.delete(i); else skipSet.add(i); b.setAttribute("aria-pressed", String(!skipSet.has(i))); } });
    return b;
  }));
  const picker = accountPicker(socialState.accounts.filter((a) => a.provider === "linkedin").map((a) => a.id));
  const out = el("div", { class: "social-bulk-out" });
  let posts = [];
  let label = "";

  const read = async () => {
    posts = []; label = "";
    for (const f of files.files) { posts.push(...parsePosts(await f.text(), f.name)); label = label || f.name; }
    if (paste.value.trim()) posts.push(...parsePosts(paste.value, "pasted.txt"));
    if (!posts.length) throw new Error("No posts found. Choose a file or paste some posts first.");
  };
  const body = (dry) => ({ posts, account_ids: picker.ids(), start_date: start.value,
    times: times.value.split(",").map((t) => t.trim()).filter(Boolean),
    skip_days: [...skipSet].sort(), source: label ? "Import: " + label.slice(0, 60) : "", dry_run: dry });

  const preview = async (e) => busy(e.currentTarget, async () => {
    put(out);
    try {
      await read();
      const d = await api("POST", "/v1/admin/social/bulk", body(true));
      const sample = [...d.first, ...(d.last.length ? [{ row: "…", local: "", text: "" }] : []), ...d.last];
      put(out,
        el("div", { class: "social-bulk-sum" }, el("b", { text: `${d.count} posts` }),
          d.starts ? el("span", { text: ` from ${niceWhen(d.starts)} to ${niceWhen(d.ends)}` } ) : null),
        table(["#", "When", "Starts with"], sample.map((r) => [r.row, r.local ? niceWhen(r.local) : "", r.text])),
        d.problem_count ? el("div", {}, el("p", { class: "error", text: `${d.problem_count} problems. Fix them before importing:` }),
          table(["Row", "Problem"], d.problems.map((p) => [p.row, p.problem]))) : null,
        d.problem_count ? null : el("button", { type: "button", class: "btn primary big", text: `Schedule all ${d.count} posts`,
          onclick: (e2) => busy(e2.currentTarget, async () => {
            try {
              const r = await api("POST", "/v1/admin/social/bulk", body(false));
              toast(`${r.created} posts scheduled`);
              socialMonth = start.value.slice(0, 7); socialTab = "calendar"; loadSocial();
            } catch (e3) { if (!quiet(e3)) put(out, el("p", { class: "error", text: e3.message })); }
          }) }));
    } catch (err) { if (!quiet(err)) put(out, el("p", { class: "error", text: err.message })); }
  });

  const step = (n, title, ...kids) => el("div", { class: "social-step" },
    el("div", { class: "social-step-head" }, el("span", { class: "num", text: String(n) }), el("b", { text: title })), ...kids);
  return el("section", { class: "panel social-bulk" },
    el("div", { class: "panel-head" }, el("h2", { text: "Bulk import" })),
    el("p", { class: "muted small", text: "Load many posts at once and spread them over the days you choose. Text only; add photos later with Edit." }),
    step(1, "Add your posts",
      el("div", { class: "social-samples" },
        el("span", { class: "small", text: "Need a template? Fill one in and upload it here." }),
        el("button", { type: "button", class: "btn ghost small", text: "⬇ Download sample CSV",
          onclick: () => downloadText("social-posts-sample.csv", SAMPLE_CSV, "text/csv") }),
        el("button", { type: "button", class: "btn ghost small", text: "⬇ Download sample JSON",
          onclick: () => downloadText("social-posts-sample.json", SAMPLE_JSON, "application/json") })),
      drop, paste,
      el("details", { class: "social-dev" }, el("summary", { class: "muted small", text: "Which file formats work?" }),
        el("p", { class: "small", text: "CSV with a column named text, plus optional hashtags, date (YYYY-MM-DD) and " +
          "time (HH:MM, 24-hour) columns. JSON: a list of {text, hashtags, date, time}. Or a text file with --- on its " +
          "own line between posts. Posts with their own date and time keep them; the rest fill the slots below. " +
          "Hashtags go on a new line at the end of the post." })),
),
    step(2, "Where to post", picker.node),
    step(3, "When", el("div", { class: "form-grid" }, field("Start on", start), field("Times each day", times, "24-hour clock, up to 6")),
      perDay, el("label", { text: "Post on these days" }), skips),
    el("div", { class: "social-actions" }, el("button", { type: "button", class: "btn primary big", text: "Preview the schedule", onclick: preview })),
    out);
}

// --- calendar ---------------------------------------------------------------------------------------------------
function shiftMonth(m, by) {
  const [y, mo] = m.split("-").map(Number);
  const d = new Date(y, mo - 1 + by, 1);
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}`;
}

function matchesFilter(p) {
  if (calFilter === "upcoming") return ["scheduled", "publishing"].includes(p.status) && p.local >= nowLocal().slice(0, 16);
  if (calFilter === "done") return p.status === "done";
  if (calFilter === "attention") return ["failed", "partial"].includes(p.status);
  return true;
}

function calendarView() {
  const box = el("section", { class: "panel social-cal", id: "social-cal" });
  loadCalendar(box);
  return box;
}

async function loadCalendar(box = $("social-cal")) {
  if (!box) return;
  const [y, m] = socialMonth.split("-").map(Number);
  const days = new Date(y, m, 0).getDate();
  put(box, ...skeletons(2));
  let d;
  try { d = await api("GET", `/v1/admin/social/posts?start=${socialMonth}-01&days=${days}`); }
  catch (e) { if (!quiet(e)) put(box, empty("Couldn't load the schedule.", "warn")); return; }
  monthPosts = d.posts;
  const title = new Date(y, m - 1, 1).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
  const seg = (items, cur, set) => el("div", { class: "seg" }, ...items.map(([id, label]) => el("button", {
    type: "button", "aria-pressed": String(cur === id), text: label, onclick: () => { set(id); loadCalendar(); } })));
  const posts = monthPosts.filter(matchesFilter);
  put(box,
    el("div", { class: "social-cal-head" },
      el("div", { class: "social-month" },
        el("button", { type: "button", class: "btn ghost small", "aria-label": "Previous month", text: "‹",
          onclick: () => { socialMonth = shiftMonth(socialMonth, -1); loadCalendar(); } }),
        el("h2", { text: title }),
        el("button", { type: "button", class: "btn ghost small", "aria-label": "Next month", text: "›",
          onclick: () => { socialMonth = shiftMonth(socialMonth, 1); loadCalendar(); } }),
        socialMonth !== localToday().slice(0, 7) ? el("button", { type: "button", class: "btn link small", text: "Today",
          onclick: () => { socialMonth = localToday().slice(0, 7); loadCalendar(); } }) : null),
      el("div", { class: "social-cal-tools" },
        seg(FILTERS, calFilter, (v) => { calFilter = v; }),
        seg([["month", "Month"], ["list", "List"]], calView, (v) => { calView = v; }))),
    calView === "month" ? monthGrid(y, m, posts) : listView(posts),
    el("p", { class: "muted small social-note", text: `Times in ${socialState.timezone}. Posts go out within 15 minutes of their time.` }));
}

function monthGrid(y, m, posts) {
  const byDay = {};
  for (const p of posts) (byDay[p.local.slice(0, 10)] ||= []).push(p);
  const first = new Date(y, m - 1, 1);
  const lead = (first.getDay() + 6) % 7;            // Monday first
  const days = new Date(y, m, 0).getDate();
  const today = localToday();
  const cells = [];
  for (let i = 0; i < lead; i++) cells.push(el("div", { class: "social-cell out" }));
  for (let n = 1; n <= days; n++) {
    const day = `${y}-${pad2(m)}-${pad2(n)}`;
    const list = byDay[day] || [];
    const past = day < today;
    const cell = el("div", { class: "social-cell" + (day === today ? " today" : "") + (past ? " past" : "") },
      el("div", { class: "social-cell-head" }, el("span", { class: "d", text: String(n) }),
        past ? null : el("button", { type: "button", class: "social-add", title: "New post on this day", "aria-label": `New post on ${n}`,
          text: "+", onclick: () => { composer = newComposer({ date: day }); goTab("compose"); } })),
      ...list.slice(0, 3).map((p) => postChip(p)),
      list.length > 3 ? el("button", { type: "button", class: "social-more", text: `+${list.length - 3} more`,
        onclick: () => dayDialog(day, list) }) : null);
    cells.push(cell);
  }
  while (cells.length % 7) cells.push(el("div", { class: "social-cell out" }));
  return el("div", { class: "social-grid" }, ...WEEKDAYS.map((w) => el("div", { class: "social-wd", text: w })), ...cells);
}

function postChip(p) {
  const [, tone] = POST_STATUS[p.status] || ["", "grey"];
  const provs = [...new Set(p.account_ids.map((a) => (accountById(a) || {}).provider).filter(Boolean))];
  return el("button", { type: "button", class: "social-chip " + (tone || "sched"), title: p.text.slice(0, 120),
    onclick: () => postDialog(p) },
    el("span", { class: "t", text: niceTime(p.local.slice(11, 16)) }), el("span", { class: "nets" }, ...provs.map(badge)),
    el("span", { class: "x", text: p.text }));
}

function listView(posts) {
  if (!posts.length) {
    return empty(calFilter === "all" ? "Nothing planned this month. Press + New post to add one." : "No posts match this filter this month.");
  }
  const byDay = {};
  for (const p of posts) (byDay[p.local.slice(0, 10)] ||= []).push(p);
  return el("div", { class: "social-list" }, ...Object.keys(byDay).sort().map((day) => el("div", { class: "social-list-day" },
    el("h3", { text: niceDay(day, { weekday: "long", day: "numeric", month: "short" }) }),
    ...byDay[day].map((p) => postRow(p)))));
}

function postRow(p) {
  const [label, tone] = POST_STATUS[p.status] || [p.status, "grey"];
  const provs = p.account_ids.map((a) => accountById(a)).filter(Boolean);
  return el("button", { type: "button", class: "social-row", onclick: () => postDialog(p) },
    el("span", { class: "t", text: niceTime(p.local.slice(11, 16)) }),
    el("span", { class: "nets" }, ...provs.map((a) => badge(a.provider))),
    el("span", { class: "x", text: p.text }),
    p.media.length ? el("span", { class: "pill grey", text: p.media.length === 1 ? "1 file" : `${p.media.length} files` }) : null,
    el("span", { class: "pill " + tone, text: label }));
}

function socialDialog() {
  let d = $("social-dialog");
  if (!d) {
    d = el("dialog", { id: "social-dialog", class: "social-dialog" });
    d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
    document.body.append(d);
  }
  return d;
}

function dayDialog(day, list) {
  const d = socialDialog();
  put(d, el("div", { class: "panel-head" }, el("h2", { text: niceDay(day, { weekday: "long", day: "numeric", month: "long" }) }),
    el("button", { type: "button", class: "btn link small", text: "Close", onclick: () => d.close() })),
  el("div", { class: "social-list" }, ...list.map((p) => postRow(p))));
  if (!d.open) d.showModal();
}

function postDialog(p) {
  const d = socialDialog();
  const [label, tone] = POST_STATUS[p.status] || [p.status, "grey"];
  const results = p.account_ids.map((a) => {
    const acct = accountById(a);
    const r = p.results[a] || {};
    const name = acct ? acct.name : "Disconnected account";
    const state = r.status === "done" ? (r.url ? el("a", { href: r.url, target: "_blank", rel: "noopener noreferrer", text: "View post ↗" })
      : el("span", { class: "pill ok", text: "Posted" }))
      : r.error ? el("span", { class: "error-text small", text: r.error })
      : r.status === "processing" ? el("span", { class: "muted small", text: "Instagram is processing the video" })
      : el("span", { class: "muted small", text: p.status === "draft" ? "Draft" : "Waiting" });
    return el("div", { class: "social-result" }, acct ? badge(acct.provider) : el("span", { class: "net" , text: "?" }),
      el("b", { text: name }), state);
  });
  const close = () => d.close();
  const call = (method, path, msg) => async (e) => busy(e.currentTarget, async () => {
    try { await api(method, path); toast(msg); close(); loadSocial(); } catch (e2) { if (!quiet(e2)) toast(e2.message); }
  });
  const canEdit = ["draft", "scheduled", "failed", "partial", "cancelled"].includes(p.status);
  const media = p.media.map((m) => ({ ...m }));
  put(d,
    el("div", { class: "panel-head" },
      el("div", {}, el("h2", { text: niceWhen(p.local) }), el("span", { class: "pill " + tone, text: label })),
      el("button", { type: "button", class: "btn link small", text: "Close", onclick: close })),
    el("p", { class: "social-dialog-text", text: p.text }),
    p.media.length ? el("div", { class: "social-files" }, ...p.media.map((m) => thumb(m))) : null,
    el("div", { class: "social-results" }, ...results),
    p.source ? el("p", { class: "muted small", text: p.source }) : null,
    el("div", { class: "social-actions" },
      canEdit ? el("button", { type: "button", class: "btn primary", text: "Edit", onclick: () => {
        composer = newComposer({ editing: p, media, accounts: p.account_ids, text: p.text });
        close(); goTab("compose");
      } }) : null,
      el("button", { type: "button", class: "btn ghost", text: "Duplicate", onclick: () => {
        composer = newComposer({ media, accounts: p.account_ids, text: p.text });
        close(); goTab("compose"); toast("Copied into a new post");
      } }),
      ["failed", "partial"].includes(p.status) ? el("button", { type: "button", class: "btn ghost", text: "Try again",
        onclick: call("POST", `/v1/admin/social/posts/${p.id}/retry`, "Will try again within 15 minutes") }) : null,
      ["draft", "scheduled"].includes(p.status) ? el("button", { type: "button", class: "btn ghost", text: "Cancel post",
        onclick: call("POST", `/v1/admin/social/posts/${p.id}/cancel`, "Cancelled") }) : null,
      p.status !== "publishing" ? el("button", { type: "button", class: "btn danger", text: "Delete", onclick: (e) => {
        if (window.confirm("Delete this post from the schedule? Posts already published stay on the networks.")) {
          call("DELETE", `/v1/admin/social/posts/${p.id}`, "Deleted")(e);
        }
      } }) : null));
  if (!d.open) d.showModal();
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
  socialTab = "accounts";
  return true;
}
