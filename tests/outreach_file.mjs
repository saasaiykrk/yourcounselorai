// Reads sample LinkedIn files with the functions in app/admin_web/outreach.js (run by tests/test_outreach.py).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import zlib from "node:zlib";

const ctx = vm.createContext({ TextDecoder, DataView, Uint8Array, Response, DecompressionStream, console });
vm.runInContext(readFileSync(process.argv[2], "utf8"), ctx);
const plain = (x) => JSON.parse(JSON.stringify(x));

const NOTES = 'Notes:\n"When exporting your connection data, you may notice that some of the email addresses are missing, ""why""?"\n\n';
const OLD = NOTES + "First Name,Last Name,URL,Email Address,Company,Position,Connected On\n" +
  'Priya,"Sharma, PhD",https://www.linkedin.com/in/priya,priya@secret.test,"Mind ""Care""\nClinic",Counselling Psychologist,24 Dec 2026\r\n' +
  "Ravi,K,https://www.linkedin.com/in/ravi,,,,03 Jan 2026\n";
const old = plain(ctx.outreachRows("\uFEFF" + OLD));
assert.equal(old.hasTitles, true);
assert.deepEqual(old.rows[0], { first_name: "Priya", last_name: "Sharma, PhD", url: "https://www.linkedin.com/in/priya",
  title: "Counselling Psychologist", company: 'Mind "Care"\nClinic', connected_on: "2026-12-24" });
assert.equal(old.rows.length, 2);
assert.ok(!JSON.stringify(old).includes("secret.test"), "emails never leave the browser");

// Since 20 December 2026 the file has only names, links and dates. An empty Position column means the same.
const NEW = "First Name,Last Name,URL,Connected On\nPriya,Sharma,https://www.linkedin.com/in/priya,24 Dec 2026\n";
assert.equal(ctx.outreachRows(NEW).hasTitles, false);
assert.equal(ctx.outreachRows(NEW).rows.length, 1);
assert.equal(ctx.outreachRows("First Name,Last Name,URL,Position,Connected On\nA,B,u,,24 Dec 2026").hasTitles, false);

for (const [raw, want] of [["24 Dec 2026", "2026-12-24"], ["Dec 4, 2026", "2026-12-04"], ["2026-12-24", "2026-12-24"], ["4 September 2026", "2026-09-04"], ["soon", ""], ["40 Dec 2026", ""], ["4 Foo 2026", ""]]) {
  assert.equal(ctx.outreachDay(raw), want, raw);
}
assert.throws(() => ctx.outreachRows("a,b\n1,2"), /isn't the LinkedIn connections file/);
assert.throws(() => ctx.outreachRows("First Name,Last Name,URL,Connected On\n"), /no connections/);

function zip(files, method = 8) {
  const parts = [], dir = []; let at = 0;
  for (const [name, text] of files) {
    const raw = Buffer.from(text), data = method ? zlib.deflateRawSync(raw) : raw, n = Buffer.from(name);
    const h = Buffer.alloc(30); h.writeUInt32LE(0x04034b50, 0); h.writeUInt16LE(method, 8); h.writeUInt32LE(data.length, 18); h.writeUInt32LE(raw.length, 22); h.writeUInt16LE(n.length, 26);
    const d = Buffer.alloc(46); d.writeUInt32LE(0x02014b50, 0); d.writeUInt16LE(method, 10); d.writeUInt32LE(data.length, 20); d.writeUInt32LE(raw.length, 24); d.writeUInt16LE(n.length, 28); d.writeUInt32LE(at, 42);
    parts.push(h, n, data); dir.push(d, n); at += 30 + n.length + data.length;
  }
  const size = dir.reduce((s, b) => s + b.length, 0), e = Buffer.alloc(22);
  e.writeUInt32LE(0x06054b50, 0); e.writeUInt16LE(files.length, 10); e.writeUInt32LE(size, 12); e.writeUInt32LE(at, 16);
  return new Blob([...parts, ...dir, e]);
}
for (const method of [8, 0]) {
  assert.equal(await ctx.outreachUnzip(zip([["messages.csv", "private"], ["Basic/Connections.csv", OLD]], method)), OLD);
}
await assert.rejects(ctx.outreachUnzip(zip([["Profile.csv", "x"]])), /isn't in this ZIP/);
await assert.rejects(ctx.outreachUnzip(new Blob(["PK\x03\x04 broken"])), /can't be read/);
console.log("ok");
