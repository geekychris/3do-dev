"use strict";
const $ = id => document.getElementById(id);
let proj = null, lines = [], sel = null, nextAddr = null;
const hx = a => a.toString(16).padStart(8, "0");
const q = new URLSearchParams(location.search);

async function api(path, opt) {
  const r = await fetch(path, opt);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function esc(s) { return String(s).replace(/[&<>]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c])); }

async function load(addr, append) {
  const t = $("trace").checked ? "" : "&use_trace=false";
  try {
    const d = await api(`/api/disasm/range?project=${proj}&addr=${encodeURIComponent(addr)}&count=256${t}`);
    $("warn").textContent = d.warnings.join(" | ");
    const s = d.stats;
    $("stats").textContent = `${s.code_words} code / ${s.words} words, ${s.labels} labels`;
    lines = append ? lines.concat(d.lines) : d.lines;
    nextAddr = d.lines.length ? d.lines[d.lines.length - 1].addr + d.lines[d.lines.length - 1].size : addr;
    render();
  } catch (e) { $("list").textContent = e.message; }
}

function render() {
  const out = [];
  for (const l of lines) {
    let text = esc(l.text);
    if (l.target != null) text = text.replace(/(L_[0-9A-F]{8}|[A-Za-z_]\w*)$/, m => `<a class="x" data-a="${l.target}">${m}</a>`);
    out.push(`<div class="row ${l.kind} ${l.class}${sel === l.addr ? " sel" : ""}" data-a="${l.addr}">` +
      `<span class="a"><a class="x" data-a="${l.addr}">${hx(l.addr)}</a></span><span class="b">${l.bytes}</span>` +
      `<span class="l">${l.label ? esc(l.label) + (l.xrefs ? " ·" + l.xrefs : "") : ""}</span>` +
      `<span class="t">${text}</span><span class="c">${l.comment ? "; " + esc(l.comment) : ""}</span></div>`);
  }
  $("list").innerHTML = out.join("");
}

async function pick(a) {
  sel = a; render();
  const x = await api(`/api/disasm/xrefs?project=${proj}&addr=${a}`);
  $("xr").innerHTML = `<div>${hx(a)} ${esc(x.label || "")}</div>` + (x.xrefs.length ? x.xrefs.map(r =>
    `<div><a class="x" data-jump="${r.from}">${hx(r.from)}</a> ${r.kind} ${esc(r.label || "")}</div>`).join("") : "<i>none</i>");
  const l = lines.find(l => l.addr === a);
  $("alabel").value = l && l.label && !/^L_/.test(l.label) ? l.label : "";
  $("acomment").value = l && l.comment || "";
}

$("list").addEventListener("click", e => {
  const t = e.target.closest("a.x");
  if (!t) { const r = e.target.closest(".row"); if (r) pick(+r.dataset.a); return; }
  const a = +t.dataset.a;
  const here = lines.find(l => l.addr === a);
  if (here) { pick(a); document.querySelector(`.row[data-a="${a}"]`).scrollIntoView({block: "center"}); }
  else load("0x" + a.toString(16)).then(() => pick(a));
});
$("xr").addEventListener("click", e => {
  const t = e.target.closest("[data-jump]");
  if (t) load("0x" + (+t.dataset.jump).toString(16)).then(() => pick(+t.dataset.jump));
});
$("go").onclick = () => load($("goto").value || "entry");
$("goto").onkeydown = e => { if (e.key === "Enter") $("go").click(); };
$("more").onclick = () => load("0x" + nextAddr.toString(16), true);
$("proj").onchange = () => { proj = $("proj").value; load("entry"); };
$("trace").onchange = () => load("entry");
$("save").onclick = async () => {
  if (sel == null) return;
  const body = {project: proj, addr: sel, label: $("alabel").value, comment: $("acomment").value};
  if ($("rtype").value && $("rend").value) body.region = {start: sel, end: $("rend").value, type: $("rtype").value};
  try { await api("/api/disasm/annotate", {method: "POST", body: JSON.stringify(body)}); $("msg").textContent = "saved"; load("0x" + hx(lines[0].addr)); }
  catch (e) { $("msg").textContent = e.message; }
};
$("exp").onclick = async () => {
  const d = await api(`/api/disasm/export?project=${proj}`);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([d.text], {type: "text/plain"}));
  a.download = `${proj}.s`; a.click();
  $("msg").textContent = d.roundtrip_ok ? "round trip OK" : "ROUND TRIP FAILED";
};
(async () => {
  const ps = (await api("/api/projects")).projects.filter(p => p.built);
  $("proj").innerHTML = ps.map(p => `<option>${p.name}</option>`).join("");
  proj = q.get("project") || (ps[0] && ps[0].name);
  if (proj) $("proj").value = proj;
  if (proj) load(q.get("addr") || "entry");
})();
