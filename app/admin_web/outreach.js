// YourCounselor web admin: Outreach (message new LinkedIn connections by hand; remember who got what).
// Uses admin.js, billing.js and social.js helpers (el, put, api, empty, skeletons, toast, busy, icon, field, formDialog, quiet).
// Shown only when the server has OUTREACH_ENABLED=1. This page never reads LinkedIn or sends anything there: it reads
// the file the admin downloaded, copies a message and opens a profile in a new tab. Emails in the file are dropped here.
// Every top-level name starts with "outreach": all admin scripts share one global scope.
"use strict";

const OUTREACH_FILE_PAGE = "https://www.linkedin.com/mypreferences/d/download-my-data";
const OUTREACH_SEARCH_PAGE = "https://www.linkedin.com/search/results/people/?keywords=psychologist";
const OUTREACH_STATUS = { check: ["Please check", "check"], todo: ["To message", ""], active: ["Waiting for reply", "grey"],
  replied: ["Replied", "ok"], booked: ["Demo booked", "ok"], not_interested: ["Not interested", "grey"],
  skipped: ["Not a psychologist", "grey"], finished: ["Finished, no reply", "grey"] };
const OUTREACH_STEP = { 1: "First message", 2: "Follow-up 1", 3: "Follow-up 2 (last)" };
const OUTREACH_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

let outreachState = null;
let outreachTab = null;          // message | follow | check | all | connect | settings
let outreachCopied = null;       // the person whose message was copied last
let outreachFilter = "";
let outreachSearch = "";
let outreachUpload = null;       // { rows, hasTitles, preview } while an upload waits for "Save"

// --- reading the file (no DOM here: tests/test_outreach.py runs these in Node) -------------------------------------
function outreachCsv(text) {
  const rows = [];
  let row = [], cell = "", quoted = false;
  const src = text.replace(/^\uFEFF/, "");
  for (let i = 0; i < src.length; i++) {
    const c = src[i];
    if (quoted) {
      if (c === '"' && src[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"' && cell === "") quoted = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && src[i + 1] === "\n") i++;
      row.push(cell); rows.push(row); row = []; cell = "";
    } else cell += c;
  }
  if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
  return rows;
}

function outreachDay(raw) {
  const s = String(raw || "").trim().toLowerCase();
  const iso = (y, m, d) => (m >= 1 && m <= 12 && d >= 1 && d <= 31
    ? `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}` : "");
  let m = /^(\d{4})-(\d{1,2})-(\d{1,2})/.exec(s);
  if (m) return iso(m[1], +m[2], +m[3]);
  m = /^(\d{1,2})[\s-]+([a-z]{3})[a-z]*\.?,?[\s-]+(\d{4})/.exec(s);              // 24 Dec 2026
  if (m) return iso(m[3], OUTREACH_MONTHS.indexOf(m[2]) + 1, +m[1]);
  m = /^([a-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})/.exec(s);                    // Dec 24, 2026
  return m ? iso(m[3], OUTREACH_MONTHS.indexOf(m[1]) + 1, +m[2]) : "";
}

// Connections.csv: note lines above the header are skipped; the email column is never read.
function outreachRows(text) {
  const all = outreachCsv(text);
  const names = (r) => r.map((c) => c.trim().toLowerCase());
  const at = all.slice(0, 50).findIndex((r) => { const n = names(r); return n.includes("first name") && n.includes("url") && n.includes("connected on"); });
  if (at < 0) throw new Error("This isn't the LinkedIn connections file. Choose Connections.csv, or the ZIP file LinkedIn gave you.");
  const head = names(all[at]);
  const col = (r, name) => { const i = head.indexOf(name); return i < 0 ? "" : (r[i] || "").trim(); };
  const rows = all.slice(at + 1).filter((r) => r.some((c) => c.trim())).map((r) => ({
    first_name: col(r, "first name").slice(0, 400), last_name: col(r, "last name").slice(0, 400), url: col(r, "url").slice(0, 1000),
    title: col(r, "position").slice(0, 1000), company: col(r, "company").slice(0, 1000), connected_on: outreachDay(col(r, "connected on")) }));
  if (!rows.length) throw new Error("The file has no connections in it.");
  return { rows, hasTitles: rows.some((r) => r.title) };
}

// Reads only Connections.csv from LinkedIn's ZIP. The rest (messages, contacts...) is never opened.
async function outreachUnzip(file) {
  const bytes = async (from, to) => new DataView(await file.slice(from, to).arrayBuffer());
  const tailAt = Math.max(0, file.size - 65557);
  const tail = await bytes(tailAt, file.size);
  let end = tail.byteLength - 22;
  while (end >= 0 && tail.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error("This ZIP file can't be read. Download it from LinkedIn again.");
  const start = tail.getUint32(end + 16, true);
  const dir = await bytes(start, start + tail.getUint32(end + 12, true));
  for (let i = 0; i + 46 <= dir.byteLength && dir.getUint32(i, true) === 0x02014b50;) {
    const nameLen = dir.getUint16(i + 28, true);
    const name = new TextDecoder().decode(new Uint8Array(dir.buffer, i + 46, nameLen));
    if (/(^|\/)connections\.csv$/i.test(name)) {
      const method = dir.getUint16(i + 10, true), size = dir.getUint32(i + 20, true), at = dir.getUint32(i + 42, true);
      if (dir.getUint32(i + 24, true) > 50e6) throw new Error("The connections file is too large.");
      const local = await bytes(at, at + 30);
      const from = at + 30 + local.getUint16(26, true) + local.getUint16(28, true);
      const part = file.slice(from, from + size);
      if (method === 0) return part.text();
      if (method !== 8) break;
      return new Response(part.stream().pipeThrough(new DecompressionStream("deflate-raw"))).text();
    }
    i += 46 + nameLen + dir.getUint16(i + 30, true) + dir.getUint16(i + 32, true);
  }
  throw new Error("Connections.csv isn't in this ZIP. On LinkedIn, ask for the larger archive, including connections.");
}

// --- small helpers -------------------------------------------------------------------------------------------------
function outreachDate(day) {
  return day ? new Date(day + "T00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "";
}
function outreachButton(text, cls, onclick) { return el("button", { type: "button", class: "btn " + cls, text, onclick }); }
function outreachPill(p) { const [text, cls] = OUTREACH_STATUS[p.status]; return el("span", { class: "pill " + cls, text }); }

// Copies at once, inside the click, so the profile link can open in the same click without a blocked pop-up.
function outreachCopy(text) {
  const box = el("textarea", { class: "outreach-clip", "aria-hidden": "true", tabindex: "-1" });
  box.value = text;
  document.body.append(box);
  box.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch { /* try the newer way below */ }
  box.remove();
  if (!ok && navigator.clipboard) navigator.clipboard.writeText(text).catch(() => toast("Couldn't copy. Open the message and copy it by hand."));
  else if (!ok) toast("Couldn't copy. Open the message and copy it by hand.");
}

async function outreachDo(btn, fn, done) {
  await busy(btn, async () => {
    try { await fn(); if (done) toast(done); } catch (e) {
      if (quiet(e)) return;
      toast(e.message);
      if (!(e.data && (e.data.error === "stale" || e.status === 404))) return;
    }
    await outreachReload();
  });
}

// --- loading -------------------------------------------------------------------------------------------------------
async function loadOutreachSwitch() {
  try { $("tab-outreach").hidden = !(await api("GET", "/v1/admin/outreach")).enabled; }
  catch { $("tab-outreach").hidden = true; }
}

function clearOutreach() {
  $("outreach-body").replaceChildren();
  $("tab-outreach").hidden = true;
  outreachState = outreachTab = outreachCopied = outreachUpload = null;
  outreachFilter = outreachSearch = "";
}

async function outreachReload() {
  outreachState = await api("GET", "/v1/admin/outreach/list");
  drawOutreach();
}

async function loadOutreach() {
  const box = $("outreach-body");
  box.replaceChildren(...skeletons(3));
  try { await outreachReload(); }
  catch (e) { if (!quiet(e)) put(box, empty("Couldn't load Outreach. Try Refresh.", "warn")); return; }
  try {                                                     // demos booked and leads waiting for the CRM
    const s = await api("POST", "/v1/admin/outreach/sync");
    if (s.crm_ready && !s.ok) toast("The sales CRM didn't answer. We'll try again next time.");
    if (s.booked) toast(s.booked === 1 ? "1 new demo booked" : `${s.booked} new demos booked`);
    if ((s.booked || s.sent) && outreachState && outreachTab !== "settings") await outreachReload();
  } catch { /* the list still works without the CRM */ }
}

// --- screen --------------------------------------------------------------------------------------------------------
function outreachGo(tab) { outreachTab = tab; drawOutreach(); window.scrollTo({ top: 0, behavior: "smooth" }); }

function drawOutreach() {
  const s = outreachState, people = s.people;
  const message = people.filter((p) => p.step === 1), follow = people.filter((p) => p.step > 1), check = people.filter((p) => p.status === "check");
  const count = (status) => people.filter((p) => p.status === status).length;
  if (outreachTab === "check" && !check.length) outreachTab = "message";
  if (!outreachTab) outreachTab = !s.ready ? "settings" : !people.length ? "connect" : !message.length && follow.length ? "follow" : "message";
  const tabs = [["message", `To message ${message.length}`], ["follow", `Follow up ${follow.length}`],
    ...(check.length ? [["check", `Please check ${check.length}`]] : []), ["all", "Everyone"], ["connect", "Get connections"], ["settings", "Settings"]];
  const stat = (num, label, status) => el("button", { type: "button", class: "social-stat",
    onclick: () => { outreachFilter = status; outreachSearch = ""; outreachGo("all"); } }, el("b", { text: String(num) }), el("span", { text: label }));
  const full = s.sent_today >= s.daily_limit;
  const view = { message: () => outreachCards(message, "Nobody is waiting for a first message. Upload your newest connections to add people."),
    follow: () => outreachCards(follow, "No follow-ups are due today."), check: () => outreachChecks(check),
    all: outreachEveryone, connect: outreachConnect, settings: outreachSettings }[outreachTab]();
  put($("outreach-body"),
    el("div", { class: "social-top" },
      el("div", { class: "seg outreach-tabs", role: "tablist" }, ...tabs.map(([id, label]) => el("button", {
        type: "button", role: "tab", "aria-pressed": String(outreachTab === id), text: label, onclick: () => outreachGo(id) }))),
      outreachTab === "connect" ? null : outreachButton("Upload connections", "primary", () => outreachGo("connect"))),
    el("div", { class: "social-stats outreach-stats" },
      el("div", { class: "social-stat" + (full ? " bad" : "") }, el("b", { text: `${s.sent_today} of ${s.daily_limit}` }), el("span", { text: "sent today" })),
      stat(count("active"), "waiting for reply", "active"), stat(count("replied"), "replied", "replied"), stat(count("booked"), "demos booked", "booked")),
    ["message", "follow"].includes(outreachTab) && s.blocked ? el("div", { class: "social-alert" }, el("span", { text: s.blocked }),
      s.ready ? null : outreachButton("Open Settings", "small primary", () => outreachGo("settings"))) : null,
    view);
}

function outreachWho(p, extra) {
  return el("div", { class: "outreach-who" }, el("span", { class: "avatar", text: initials(p.name.split(",")[0]) }),
    el("div", { class: "grow" }, el("b", { text: p.name }), p.likely ? el("span", { class: "pill ok", text: "Psychologist" }) : null,
      el("p", { class: "muted small", text: [p.title, p.company, "connected " + outreachDate(p.connected_on), ...extra].filter(Boolean).join(" · ") })));
}

function outreachOpen(p, label) {     // a real link, so phones open the LinkedIn app and nothing is blocked
  if (!p.message) { const b = outreachButton(label, "primary"); b.disabled = true; return b; }
  return el("a", { class: "btn primary", href: p.profile_url, target: "_blank", rel: "noopener noreferrer", text: label,
    onclick: () => { outreachCopy(p.message); outreachCopied = p.id; setTimeout(drawOutreach, 0); } });
}

function outreachSetStatus(p, status, done) {
  return (e) => outreachDo(e.currentTarget, () => api("POST", `/v1/admin/outreach/people/${p.id}/status`, { status }), done);
}

function outreachCards(list, none) {
  if (!list.length) return el("section", { class: "panel" }, empty(none));
  return el("div", { class: "outreach-cards" },
    outreachTab === "follow" ? el("p", { class: "muted small", text: "The profile opens on LinkedIn. If you see they already answered you, click Replied instead of sending." }) : null,
    ...list.slice(0, 100).map((p) => {
      const copied = outreachCopied === p.id;
      const sent = outreachButton("Sent", copied ? "primary" : "ghost", (e) => outreachMarkSent(p, e.currentTarget));
      return el("section", { class: "panel outreach-card" + (copied ? " on" : "") },
        outreachWho(p, p.step > 1 ? [`${OUTREACH_STEP[p.step]}, last message ${outreachDate(p.last_sent_on)}`] : []),
        p.message ? el("details", { class: "outreach-text" }, el("summary", { text: p.message.split("\n")[0] }), el("p", { text: p.message.split("\n").slice(1).join("\n").trim() })) : null,
        copied ? el("p", { class: "outreach-next", text: "Copied. Paste it on LinkedIn, press Send there, then click Sent here." }) : null,
        el("div", { class: "outreach-actions" }, outreachOpen(p, copied ? "Copy again" : "Copy message & open profile"), sent,
          ...(p.step === 1
            ? [outreachButton("Not a psychologist", "ghost", outreachSetStatus(p, "skipped", "Removed from the list"))]
            : [outreachButton("Replied", "ghost", outreachSetStatus(p, "replied", "Marked as replied")),
              outreachButton("Booked", "ghost", () => outreachBookedDialog(p)),
              outreachButton("Not interested", "ghost", outreachSetStatus(p, "not_interested", "No more messages to them"))])));
    }), list.length > 100 ? el("p", { class: "muted small", text: `Showing 100 of ${list.length}.` }) : null);
}

async function outreachMarkSent(p, btn) {
  const send = (over) => api("POST", `/v1/admin/outreach/people/${p.id}/sent`, { step: p.step, over_limit: over });
  await outreachDo(btn, async () => {
    try { await send(false); } catch (e) {
      if (!(e.data && e.data.error === "limit")) throw e;
      if (!window.confirm(`${e.message} Did you already send this message on LinkedIn? OK records it, so they don't get it twice.`)) return;
      await send(true);
    }
    if (outreachCopied === p.id) outreachCopied = null;
    toast(p.step < 3 ? `Recorded: ${OUTREACH_STEP[p.step].toLowerCase()}` : "Recorded. That was the last message to them.");
  });
}

function outreachChecks(list) {
  return el("div", { class: "outreach-cards" },
    el("p", { class: "muted small", text: "We couldn't tell from the job title. Add the ones you want to message." }),
    ...list.slice(0, 100).map((p) => el("section", { class: "panel outreach-card" }, outreachWho(p, []),
      el("div", { class: "outreach-actions" }, outreachButton("Add", "primary", outreachSetStatus(p, "open", "Added to To message")),
        outreachButton("Skip", "ghost", outreachSetStatus(p, "skipped", "Skipped")),
        el("a", { class: "btn link", href: p.profile_url, target: "_blank", rel: "noopener noreferrer", text: "Open profile" })))));
}

function outreachBookedDialog(p) {
  const phone = el("input", { type: "tel", inputmode: "numeric", maxlength: "16", placeholder: "10-digit mobile number", autocomplete: "off" });
  formDialog({ title: `${p.name} booked a demo`, ok: "Mark as booked", body: [
    el("p", { class: "muted", text: "Demos booked through the link in your message are marked by themselves. Use this if they booked another way." }),
    outreachState.crm_ready ? field("Phone number (optional)", phone, "Adds them to the sales CRM under your account, or joins the lead that already has this number. It isn't kept here.") : null],
  onSubmit: async () => {
    const digits = phone.value.replace(/\D/g, "").replace(/^(91|0)(?=\d{10}$)/, "");
    if (digits && !/^[6-9]\d{9}$/.test(digits)) throw new Error("Enter a 10-digit Indian mobile number, or leave it empty.");
    await api("POST", `/v1/admin/outreach/people/${p.id}/status`, { status: "booked", phone: digits });
    toast("Marked as booked");
    await outreachReload();
  } });
}

// --- everyone ------------------------------------------------------------------------------------------------------
function outreachEveryone() {
  const search = el("input", { type: "search", placeholder: "Search by name, job title or company", "aria-label": "Search people" });
  search.value = outreachSearch;
  const pick = el("select", { "aria-label": "Status" }, el("option", { value: "", text: "All statuses" }),
    ...Object.entries(OUTREACH_STATUS).map(([k, [label]]) => el("option", { value: k, text: label })));
  pick.value = outreachFilter;
  const list = el("div", { class: "outreach-rows" });
  const draw = () => {
    const q = outreachSearch.trim().toLowerCase();
    const found = outreachState.people.filter((p) => (!outreachFilter || p.status === outreachFilter)
      && (!q || `${p.name} ${p.title} ${p.company}`.toLowerCase().includes(q)));
    put(list, ...(found.length ? found.slice(0, 200).map(outreachRow) : [empty("Nobody here yet.")]),
      found.length > 200 ? el("p", { class: "muted small", text: `Showing 200 of ${found.length}. Search to find someone.` }) : null);
  };
  search.addEventListener("input", () => { outreachSearch = search.value; draw(); });
  pick.addEventListener("change", () => { outreachFilter = pick.value; draw(); });
  draw();
  return el("section", { class: "panel" }, el("div", { class: "outreach-tools" }, search, pick), list);
}

function outreachRow(p) {
  const post = (path, done) => (e) => outreachDo(e.currentTarget, () => api("POST", `/v1/admin/outreach/people/${p.id}/${path}`), done);
  const small = (text, fn) => outreachButton(text, "ghost small", fn);
  const acts = [];
  if (["active", "finished", "replied"].includes(p.status)) {
    if (p.status === "replied") acts.push(outreachOpen(p, outreachCopied === p.id ? "Copied. Copy again" : "Copy demo invite & open profile"));
    else acts.push(small("Replied", outreachSetStatus(p, "replied", "Marked as replied")));
    acts.push(small("Booked", () => outreachBookedDialog(p)), small("Not interested", outreachSetStatus(p, "not_interested", "No more messages to them")));
    if (p.status !== "replied") acts.push(small("Undo last Sent", post("undo", "Undone")));
  }
  if (["replied", "booked", "not_interested", "skipped"].includes(p.status)) acts.push(small("Put back", outreachSetStatus(p, "open", "Put back")));
  acts.push(outreachButton("Delete", "link small", (e) => {
    if (window.confirm(`Delete ${p.name} from this list? If they are in the next file you upload, they are added again. To stop messages, use "Not interested".`)) {
      outreachDo(e.currentTarget, () => api("DELETE", `/v1/admin/outreach/people/${p.id}`), "Deleted");
    }
  }));
  const notes = [p.steps ? `${p.steps} of 3 messages, last ${outreachDate(p.last_sent_on)}` : "", p.due_on ? `next ${outreachDate(p.due_on)}` : "",
    p.demo_on ? `demo on ${outreachDate(p.demo_on)}` : "", p.crm === "sent" ? "in the sales CRM" : p.crm === "pending" ? "waiting for the sales CRM" : ""];
  const open = acts.filter((a) => a.tagName === "A" || a.classList.contains("primary"));
  for (const a of open) a.classList.add("small");
  return el("div", { class: "outreach-row" }, outreachWho(p, notes), outreachPill(p), el("div", { class: "outreach-actions" }, ...acts));
}

// --- get connections -----------------------------------------------------------------------------------------------
function outreachConnect() {
  const s = outreachState;
  const step = (n, title, ...body) => el("div", { class: "social-step" },
    el("div", { class: "social-step-head" }, el("span", { class: "num", text: String(n) }), el("b", { text: title })), ...body);
  const link = (href, text) => el("a", { class: "btn ghost", href, target: "_blank", rel: "noopener noreferrer", text });
  const input = el("input", { type: "file", accept: ".csv,.zip,text/csv,application/zip", hidden: "" });
  const out = el("div", { class: "outreach-out", role: "status" });
  const drop = el("label", { class: "social-drop" }, el("b", { text: "Choose the file, or drop it here" }),
    el("span", { class: "muted small", text: "The ZIP from LinkedIn, or Connections.csv. Nothing else in the ZIP is opened." }), input);
  const read = async (file) => {
    if (!file) return;
    outreachUpload = null;
    drop.classList.add("busy");
    put(out, el("p", { class: "muted", text: "Reading the file…" }));
    try {
      const zip = new DataView(await file.slice(0, 4).arrayBuffer());
      const isZip = zip.byteLength === 4 && zip.getUint32(0, true) === 0x04034b50;
      const { rows, hasTitles } = outreachRows(isZip ? await outreachUnzip(file) : await file.text());
      const preview = await api("POST", "/v1/admin/outreach/import", { rows, has_titles: hasTitles, dry_run: true });
      outreachUpload = { rows, hasTitles, preview };
      put(out, outreachPreview());
    } catch (e) { if (!quiet(e)) put(out, el("p", { class: "error", text: e.message })); }
    drop.classList.remove("busy");
    input.value = "";
  };
  input.addEventListener("change", () => read(input.files[0]));
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); read(e.dataTransfer.files[0]); });
  if (outreachUpload) put(out, outreachPreview());
  return el("section", { class: "panel" },
    step(1, "Invite psychologists on LinkedIn", el("p", { class: "muted small", text: "Invite only psychologists: LinkedIn's file no longer shows job titles, so this keeps your list clean. A few invitations a day is safest." }),
      el("div", { class: "outreach-actions" }, link(OUTREACH_SEARCH_PAGE, "Search psychologists on LinkedIn"),
        s.settings.connect_note ? outreachButton("Copy invitation note", "ghost", () => { outreachCopy(s.settings.connect_note); toast("Note copied"); }) : null),
      s.settings.connect_note ? el("p", { class: "outreach-quote small", text: s.settings.connect_note }) : null),
    step(2, "Once a week, ask LinkedIn for your file", el("p", { class: "muted small", text: "On the page that opens, choose the larger archive, including connections, and click Request archive. LinkedIn emails you when it's ready, usually within 1 to 2 days." }),
      el("div", { class: "outreach-actions" }, link(OUTREACH_FILE_PAGE, "Get my LinkedIn file"))),
    step(3, "Upload it here", drop, out));
}

function outreachPreview() {
  const { preview: r, rows, hasTitles } = outreachUpload;
  const fresh = r.ready + r.check;
  const line = (n, text) => (n ? el("li", {}, el("b", { text: String(n) }), " " + text) : null);
  const save = outreachButton(fresh === 1 ? "Add 1 person" : `Add ${fresh} people`, "primary", (e) => busy(e.currentTarget, async () => {
    try {
      const d = await api("POST", "/v1/admin/outreach/import", { rows, has_titles: hasTitles, dry_run: false });
      outreachUpload = null;
      toast(d.added === 1 ? "1 person added" : `${d.added} people added`);
      outreachTab = d.ready ? "message" : "check";
      await outreachReload();
    } catch (err) { if (!quiet(err)) toast(err.message); }
  }));
  const list = el("ul", {});
  put(list, line(r.ready, "new, ready to message" + (r.likely ? ` (${r.likely} marked as psychologist)` : "")), line(r.check, "to check: the job title is unclear"),
    line(r.already, "already in your list, nothing changes for them"), line(r.older, `connected more than ${r.window_days} days ago, left out`),
    line(r.other, "with another job, not stored"), line(r.unreadable, "without a usable name, link or date, left out"));
  return el("div", { class: "outreach-preview" }, el("b", { text: fresh ? "Check before adding" : "Nobody new in this file" }), list,
    fresh ? el("div", { class: "outreach-actions" }, save, outreachButton("Cancel", "ghost", () => { outreachUpload = null; drawOutreach(); })) : null);
}

// --- settings ------------------------------------------------------------------------------------------------------
function outreachSettings() {
  const s = outreachState.settings;
  const text = (v, props = {}) => { const i = el("input", { type: "text", ...props }); i.value = v; return i; };
  const area = (v, rows) => { const a = el("textarea", { rows: String(rows), maxlength: "4000" }); a.value = v; return a; };
  const num = (v, max) => { const i = el("input", { type: "number", min: "1", max: String(max), required: "" }); i.value = v; return i; };
  const f = { my_name: text(s.my_name, { maxlength: "80", placeholder: "How you sign your messages" }), demo_link: text(s.demo_link, { inputmode: "url", maxlength: "300" }),
    first_message: area(s.first_message, 9), follow_up_1: area(s.follow_up_1, 6), follow_up_2: area(s.follow_up_2, 6), demo_invite: area(s.demo_invite, 5), connect_note: area(s.connect_note, 3),
    title_words: text(s.title_words.join(", "), { maxlength: "2000" }), window_days: num(s.window_days, 3650), follow_up_1_days: num(s.follow_up_1_days, 90),
    follow_up_2_days: num(s.follow_up_2_days, 90), daily_limit: num(s.daily_limit, 50) };
  f.connect_note.maxLength = 300;
  const error = el("p", { class: "error", role: "alert" });
  const form = el("form", { class: "social-stack" },
    el("section", { class: "panel" }, el("h2", { text: "You" }), el("div", { class: "outreach-grid" },
      field("Your name", f.my_name), field("Demo link", f.demo_link, "Each person gets this link with their own code at the end, so a booking is matched to them."))),
    el("section", { class: "panel" }, el("h2", { text: "Messages" }),
      el("p", { class: "muted small", text: "[Name], [demo link] and [Your name] are filled in for you." }),
      field("First message", f.first_message),
      outreachButton("Use the detailed version with all features", "link small", () => { f.first_message.value = outreachState.detailed_message; f.first_message.rows = 18; }),
      field("Follow-up 1", f.follow_up_1), field("Follow-up 2 (the last one)", f.follow_up_2),
      field("Demo invite, for people who replied", f.demo_invite),
      field("Invitation note", f.connect_note, "LinkedIn allows about 200 characters on free accounts and 300 on Premium.")),
    el("section", { class: "panel" }, el("h2", { text: "Rules" }), el("div", { class: "outreach-grid" },
      field("Messages a day, at most", f.daily_limit, "First messages and follow-ups together, India time."),
      field("Add people connected in the last (days)", f.window_days), field("Follow-up 1 after (days)", f.follow_up_1_days),
      field("Follow-up 2 after another (days)", f.follow_up_2_days)),
      field("Job-title words that mean psychologist", f.title_words, "Separated by commas. Used when the file or the name shows a job title.")),
    error, el("div", { class: "outreach-actions" }, el("button", { type: "submit", class: "btn primary", text: "Save settings" })),
    el("section", { class: "panel" }, el("h2", { text: "Sales CRM" }), el("p", { class: "muted", text: outreachState.crm_ready
      ? "Connected. People who reply or book become leads under the owner's account."
      : "Not connected yet. People who reply wait here and go to the CRM once it is connected (docs/OUTREACH.md)." })),
    el("section", { class: "panel" }, el("h2", { text: "Delete everyone" }),
      el("p", { class: "muted small", text: "Removes every person and their history from this list. Leads already in the sales CRM stay there." }),
      outreachButton("Delete everyone", "danger", (e) => {
        if (window.confirm(`Delete all ${outreachState.people.length} people from this list? This can't be undone, and we won't know who already got a message.`)) {
          outreachDo(e.currentTarget, () => api("DELETE", "/v1/admin/outreach/people"), "Everyone was deleted");
        }
      })));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const body = { ...s };
    for (const [k, i] of Object.entries(f)) body[k] = i.type === "number" ? Number(i.value) : k === "title_words" ? i.value.split(",") : i.value;
    busy(e.submitter || form.querySelector("[type=submit]"), async () => {
      error.textContent = "";
      try {
        await api("PUT", "/v1/admin/outreach/settings", body);
        toast("Settings saved");
        if (!s.my_name) outreachTab = null;                 // first time: move on to the next step
        await outreachReload();
      } catch (err) { if (!quiet(err)) error.textContent = err.message; }
    });
  });
  return form;
}

function wireOutreach() { $("refresh-outreach").addEventListener("click", () => loadOutreach()); }
