"use strict";
const $ = id => document.getElementById(id);
const q = new URLSearchParams(location.search);
const sess = q.get("session");
let cur = {file: null, line: null}, selLine = null, haveSource = false;

async function cmd(name, args) {
  const qs = sess ? `?session=${sess}` : "";
  const r = await fetch(`/api/cmd/${name}${qs}`, {method: "POST", body: JSON.stringify(args || {})});
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j.result !== undefined ? j.result : j;
}
const esc = s => String(s).replace(/[&<>]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]));
function say(t, bad) { $("msg").textContent = t || ""; $("msg").style.color = bad ? "#e57373" : ""; }
async function act(name, args) {
  try { const r = await cmd(name, args); say(r && r.reason ? `${r.reason} @ ${r.where || r.pc}` : ""); await refresh(); return r; }
  catch (e) { say(e.message, true); }
}

async function refresh() {
  let st;
  try { st = await cmd("debug_state"); }
  catch (e) { $("status").textContent = e.message; $("status").className = "pill"; return; }
  $("status").textContent = st.halted ? `halted @ ${st.regs.pc}` : "running";
  $("status").className = "pill " + (st.halted ? "halted" : "running");
  $("regs").innerHTML = Object.entries(st.regs).map(([k, v]) => `<span><span class="k">${k}</span> ${v}</span>`).join("");
  $("frames").innerHTML = st.frames.map((f, i) => `<div class="row"><span class="k">#${i}</span>${f.pc}` +
    ` ${esc(f.symbol || "")}${f.line ? ` ${esc(f.line[0])}:${f.line[1]}` : ""} <span class="k">${f.confidence}</span></div>`).join("");
  $("stack").innerHTML = st.stack.slice(0, 12).map(w => `<div class="row"><span class="k">${w.addr}</span>${w.value} ${esc(w.symbol || "")}</div>`).join("");
  $("watch").innerHTML = st.watch_exprs.map(w => `<div class="row">${esc(w.expr)} = ${w.error ? "<i>" + esc(w.error) + "</i>" : w.value + " (0x" + (w.value >>> 0).toString(16) + ")"}` +
    ` <span class="x" data-w="${esc(w.expr)}">&times;</span></div>`).join("");
  $("bps").innerHTML = st.breakpoints.map(b => `<div class="row">${b.addr} ${esc(b.where || "")} ${b.cond ? "if " + esc(b.cond) : ""}` +
    ` <span class="x" data-b="${b.addr}">&times;</span></div>`).join("") +
    st.watchpoints.map(w => `<div class="row">watch ${w.kind} 0x${w.addr.toString(16)} len ${w.len}${w.value != null ? " == " + w.value : ""}` +
    ` <span class="x" data-wp="${w.addr}:${w.len}:${w.kind}">&times;</span></div>`).join("");
  haveSource = st.source;
  if (st.halted) {
    const f = st.frames[0];
    cur = {file: st.line ? st.line[0] : null, line: st.line ? st.line[1] : null};
    if (st.source && st.line) await showSource(st.line[0], st.line[1]); else $("srcBody").textContent = st.source ? "no line info at pc" : "no DWARF for this program: use the disassembly below";
    try { const d = await cmd("disasm_range", {addr: f.pc, count: 10}); $("asm").textContent = d.lines.map(l => `${l.addr === parseInt(f.pc) ? "=> " : "   "}${l.addr.toString(16).padStart(8, "0")}  ${l.bytes}  ${l.text}`).join("\n"); } catch (e) { $("asm").textContent = e.message; }
  }
}

async function showSource(file, line) {
  try {
    const s = await cmd("source_view", {file, line, context: 40});
    $("srcTitle").textContent = `${s.path}:${line}`;
    const bps = new Set((window._bpLines || []));
    $("srcBody").innerHTML = s.lines.map(l => `<div class="ln${l.n === line ? " cur" : ""}${l.n === selLine ? " sel" : ""}${bps.has(l.n) ? " bp" : ""}" data-n="${l.n}">` +
      `<span class="g" data-g="${l.n}">${l.n}</span><span class="c">${esc(l.text)}</span></div>`).join("");
    $("srcBody").dataset.file = file;
    const el = $("srcBody").querySelector(".cur"); if (el) el.scrollIntoView({block: "center"});
  } catch (e) { $("srcBody").textContent = e.message; }
}

$("srcBody").addEventListener("click", async e => {
  const g = e.target.closest("[data-g]"), row = e.target.closest(".ln");
  const file = $("srcBody").dataset.file;
  if (g) {
    try { await cmd("break_line", {file, line: +g.dataset.g}); (window._bpLines = window._bpLines || []).push(+g.dataset.g); say("breakpoint set"); }
    catch (err) { say(err.message, true); }
    await refresh();
  } else if (row) { selLine = +row.dataset.n; document.querySelectorAll(".ln.sel").forEach(x => x.classList.remove("sel")); row.classList.add("sel"); }
});
$("bps").addEventListener("click", async e => {
  if (e.target.dataset.b) await act("delete", {addr: e.target.dataset.b});
  if (e.target.dataset.wp) { const [a, l, k] = e.target.dataset.wp.split(":"); await act("unwatch", {addr: +a, length: +l, kind: k}); }
});
$("watch").addEventListener("click", async e => { if (e.target.dataset.w) await act("watch_expr", {expr: e.target.dataset.w, remove: true}); });
$("bRun").onclick = () => act("continue", {max_frames: 0});
$("bPause").onclick = () => act("halt");
$("bStep").onclick = () => act("stepi");
$("bOver").onclick = () => act("step_over");
$("bOut").onclick = () => act("step_out");
$("bLine").onclick = () => act("step_line", {mode: "over"});
$("bLineIn").onclick = () => act("step_line", {mode: "into"});
$("bCursor").onclick = () => selLine ? act("run_to", {file: $("srcBody").dataset.file, line: selLine}) : say("click a source line first", true);
$("bRewEn").onclick = () => act("rewind_enable", {});
$("bBack").onclick = () => act("rewind", {unit: "frame", count: 1});
$("bBackI").onclick = () => act("rewind", {unit: "insn", count: 1});
$("wAdd").onclick = () => $("wExpr").value && act("watch_expr", {expr: $("wExpr").value});
$("bAdd").onclick = () => $("bAddr").value && act("break_if", {addr: $("bAddr").value, cond: $("bCond").value});
$("wpAdd").onclick = () => $("wpAddr").value && act("watch_ex", {addr: $("wpAddr").value, mode: $("wpKind").value, value: $("wpVal").value});
$("mGo").onclick = async () => { try { $("mem").textContent = (await cmd("read_mem", {addr: $("mAddr").value, length: 128})).hex; } catch (e) { $("mem").textContent = e.message; } };
$("hwGo").onclick = async () => { try { $("hw").textContent = JSON.stringify(await cmd("hw_inspect", {chip: $("hwChip").value}), null, 1); } catch (e) { $("hw").textContent = e.message; } };
$("dis").href = "/disasm" + (q.get("project") ? `?project=${q.get("project")}` : "");
refresh();
setInterval(() => { if ($("status").classList.contains("running")) refresh(); }, 1500);
