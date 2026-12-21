// One date rule for the Run view: relative under 24 h, else "21 Dec 05:49" in Asia/Bangkok.
const TZ = "Asia/Bangkok";
const _MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];

/** Epoch ms for an ISO string / number / Date; null when missing or malformed. */
export function parseTs(v) {
  if (v === null || v === undefined || v === "") return null;
  let s = v;
  if (typeof s === "string") {
    s = s.trim();
    if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?$/.test(s)) s += "Z"; // naive = UTC
  }
  const t = v instanceof Date ? v.getTime() : typeof s === "number" ? s : Date.parse(s);
  return Number.isFinite(t) ? t : null;
}

function _parts(t) {
  const out = {};
  for (const p of new Intl.DateTimeFormat("en-GB", { timeZone: TZ, day: "2-digit", month: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date(t))) out[p.type] = p.value;
  return out;
}

/** "HH:MM" in Asia/Bangkok; "" when unparseable. */
export function fmtClock(v) {
  const t = parseTs(v);
  if (t === null) return "";
  const p = _parts(t);
  return `${p.hour}:${p.minute}`;
}

/** "5 min ago" / "3 h ago" under 24 h; "21 Dec 05:49" otherwise; "" when unparseable. */
export function fmtDate(v, now = Date.now()) {
  const t = parseTs(v);
  if (t === null) return "";
  const diff = now - t;
  if (diff < 0 || diff < 60000) return "just now";
  if (diff < 3600000) return `${Math.floor(diff / 60000)} min ago`;
  if (diff < 86400000) return `${Math.floor(diff / 3600000)} h ago`;
  const p = _parts(t);
  return `${Number(p.day)} ${_MON[Number(p.month) - 1]} ${p.hour}:${p.minute}`;
}
