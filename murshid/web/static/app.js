/* Murshid UI: streams agent events and renders the chat and the reasoning trace. */
const $ = (s, r = document) => r.querySelector(s);
const state = { meta: null, sid: null, engine: null, thread: newThread(), busy: false, qn: 0 };

function newThread() { return Math.random().toString(36).slice(2, 10); }
function esc(s) { return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
function inline(s) {
  return s.replace(/\\\*/g, "&#42;")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\w)/g, "$1<em>$2</em>");
}
function md(text) {
  const lines = String(text || "").replace(/\r/g, "").split("\n");
  let html = "", i = 0;
  const cells = r => r.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => c.trim());
  while (i < lines.length) {
    const l = lines[i];
    if (/^\s*\|/.test(l)) {
      const rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++]);
      const body = rows.filter(r => !/^\s*\|?\s*:?-{2,}/.test(r));
      html += "<table><thead><tr>" + cells(body[0]).map(c => `<th>${inline(esc(c))}</th>`).join("") + "</tr></thead><tbody>" +
        body.slice(1).map(r => "<tr>" + cells(r).map(c => `<td>${inline(esc(c))}</td>`).join("") + "</tr>").join("") + "</tbody></table>";
      continue;
    }
    if (/^\s*[-*•] /.test(l)) {
      const items = [];
      while (i < lines.length && /^\s*[-*•] /.test(lines[i])) items.push(lines[i++].replace(/^\s*[-*•] /, ""));
      html += "<ul>" + items.map(x => `<li>${inline(esc(x))}</li>`).join("") + "</ul>";
      continue;
    }
    if (/^\s*\d+[.)] /.test(l)) {
      const items = [];
      while (i < lines.length && /^\s*\d+[.)] /.test(lines[i])) items.push(lines[i++].replace(/^\s*\d+[.)] /, ""));
      html += "<ol>" + items.map(x => `<li>${inline(esc(x))}</li>`).join("") + "</ol>";
      continue;
    }
    if (/^#{1,4} /.test(l)) { html += `<p><strong>${inline(esc(l.replace(/^#+ /, "")))}</strong></p>`; i++; continue; }
    if (!l.trim()) { i++; continue; }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^\s*(\||[-*•] |\d+[.)] |#{1,4} )/.test(lines[i])) para.push(lines[i++]);
    html += "<p>" + para.map(x => inline(esc(x))).join("<br>") + "</p>";
  }
  return html;
}

async function init() {
  state.meta = await (await fetch("/api/meta")).json();
  const sel = $("#student");
  sel.innerHTML = state.meta.students.map(s => `<option value="${s.student_id}">${esc(s.name)} · ${s.student_id}</option>`).join("");
  sel.onchange = () => selectStudent(sel.value);
  state.engine = state.meta.default_engine;
  renderEngines();
  await selectStudent(state.meta.students[0].student_id);
  $("#ask").onsubmit = e => { e.preventDefault(); const q = $("#q").value.trim(); if (q) ask(q); };
  $("#noteBtn").onclick = writeNote;
  $("#closeModal").onclick = () => $("#modal").classList.add("hidden");
  document.addEventListener("keydown", e => { if (e.key === "/" && document.activeElement !== $("#q")) { e.preventDefault(); $("#q").focus(); } });
}

function renderEngines() {
  $("#engines").innerHTML = state.meta.engines.map(e =>
    `<button type="button" data-k="${e.key}" class="${e.ready ? "ready" : ""} ${e.key === state.engine ? "on" : ""}"
      ${e.ready ? "" : "disabled"} title="${esc(e.ready ? e.label : "Unavailable: " + e.why)}"><span class="dot"></span>${esc(e.label)}</button>`).join("");
  $("#engines").querySelectorAll("button").forEach(b => b.onclick = () => { state.engine = b.dataset.k; state.thread = newThread(); renderEngines(); });
}

async function selectStudent(sid) {
  state.sid = sid; state.thread = newThread(); state.qn = 0;
  $("#thread").innerHTML = `<div class="empty"><div class="empty-title">Ask anything about your studies.</div>
    <div class="empty-sub">Every number comes from a tool call. Watch the agent think on the right.</div></div>`;
  $("#trace").innerHTML = ""; $("#stats").textContent = ""; $("#engineLabel").textContent = "";
  const p = await (await fetch(`/api/student/${sid}`)).json();
  renderCard(p);
  $("#chips").innerHTML = (state.meta.suggestions[sid] || []).map(q => `<button class="chip">${esc(q)}</button>`).join("");
  $("#chips").querySelectorAll(".chip").forEach(c => c.onclick = () => ask(c.textContent));
}

function renderCard(p) {
  const st = p.standing, cls = st.on_warning ? "bad" : st.status.includes("risk") ? "risk" : "ok";
  const color = { ok: "#35E0C2", risk: "#FFB454", bad: "#FF6B6B" }[cls];
  const pt = v => { const t = Math.PI * (1 - v); return [100 + 80 * Math.cos(t), 100 - 80 * Math.sin(t)]; };
  const [x, y] = pt(Math.min(p.cgpa / 5, 0.999));
  const tick = (v, r1, r2) => { const t = Math.PI * (1 - v); return [100 + r1 * Math.cos(t), 100 - r1 * Math.sin(t), 100 + r2 * Math.cos(t), 100 - r2 * Math.sin(t)]; };
  const [tx, ty, ix, iy] = tick(0.4, 93, 67);
  const earned = 100 * p.earned_credits / p.required_credits, prog = 100 * p.in_progress_credits / p.required_credits;
  $("#card").innerHTML = `
    <div class="who"><b>${esc(p.name)}</b><span>${p.student_id} · semester ${p.semester_number}</span></div>
    <div class="gauge"><svg viewBox="0 0 200 110" aria-label="Cumulative GPA ${p.cgpa} of 5">
      <path d="M20 100 A80 80 0 0 1 180 100" fill="none" stroke="rgba(255,255,255,.08)" stroke-width="12" stroke-linecap="round"/>
      <path d="M20 100 A80 80 0 0 1 ${x.toFixed(1)} ${y.toFixed(1)}" fill="none" stroke="${color}" stroke-width="12" stroke-linecap="round"/>
      <line x1="${tx.toFixed(1)}" y1="${ty.toFixed(1)}" x2="${ix.toFixed(1)}" y2="${iy.toFixed(1)}" stroke="#FF6B6B" stroke-width="3" stroke-linecap="round"/>
    </svg><div class="big" style="color:${color}">${p.cgpa.toFixed(2)}</div></div><div class="gauge-cap">cumulative GPA out of 5.00 · red tick = 2.00 warning line</div>
    <span class="badge ${cls}">${esc(st.status)}</span>
    <div class="kv"><span>Credits earned</span><b>${p.earned_credits} / ${p.required_credits}</b></div>
    <div class="meter"><i style="width:${earned}%;background:#35E0C2"></i><i style="width:${prog}%;background:#9B7BFF"></i></div>
    <div class="kv"><span>Rating</span><b>${esc(p.rating)}</b></div>
    <div class="kv"><span>Max load next term</span><b>${p.max_load_next_term} cr</b></div>
    <div class="kv"><span>In progress (${p.in_progress_credits} cr)</span></div>
    <div class="ip">${p.in_progress.map(c => `<span title="${esc(c.title)}">${esc(c.code)}</span>`).join("")}</div>`;
}

function traceItem(cls, html, id) {
  const li = document.createElement("li");
  li.className = cls; li.innerHTML = html; if (id) li.dataset.id = id;
  $("#trace").appendChild(li); li.scrollIntoView({ block: "end", behavior: "smooth" });
  return li;
}
function moduleClass(m) { return /M3/.test(m) ? "m3" : /M2/.test(m) ? "m2" : "m1"; }

function addMsg(role, html) {
  const empty = $(".empty"); if (empty) empty.remove();
  const d = document.createElement("div");
  d.className = `msg ${role}`;
  d.innerHTML = role === "user" ? esc(html) : `<div class="avatar">M</div><div class="bubble">${html}</div>`;
  $("#thread").appendChild(d); $("#thread").scrollTop = $("#thread").scrollHeight;
  return d;
}

async function ask(q) {
  if (state.busy) return;
  state.busy = true; $("#send").disabled = true; $("#q").value = "";
  state.qn += 1;
  addMsg("user", q);
  const bot = addMsg("bot", `<span class="typing"><i></i><i></i><i></i></span>`), bubble = bot.querySelector(".bubble");
  traceItem("q", `Question ${state.qn} · ${esc(q.length > 48 ? q.slice(0, 48) + "…" : q)}`);
  const images = []; let tools = 0, answered = false;
  const flushImages = () => { images.splice(0).forEach(src => { const im = new Image(); im.onload = () => { $("#thread").scrollTop = $("#thread").scrollHeight; }; im.src = src; im.alt = "Chart from Murshid"; bubble.appendChild(im); }); };
  try {
    const res = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: q, student_id: state.sid, engine: state.engine, thread_id: state.thread }) });
    const reader = res.body.getReader(), dec = new TextDecoder(); let buf = "";
    while (true) {
      const { value, done } = await reader.read(); if (done) break;
      buf += dec.decode(value, { stream: true });
      let k;
      while ((k = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, k); buf = buf.slice(k + 2);
        const line = chunk.split("\n").find(x => x.startsWith("data: ")); if (!line) continue;
        const ev = JSON.parse(line.slice(6));
        if (ev.type === "engine") $("#engineLabel").textContent = ev.label;
        else if (ev.type === "plan") traceItem("plan", `🧭 ${esc(ev.text)}`);
        else if (ev.type === "tool_call") {
          tools += 1;
          traceItem(moduleClass(ev.module || ""), `<div class="t-row"><span class="t-name">${esc(ev.name)}</span><span class="t-mod">${esc(ev.module || "")}</span></div>
            <pre class="t-args">${esc(JSON.stringify(ev.args || {}, null, 1)).replace(/\n\s*/g, " ")}</pre>
            <div class="t-res"><span class="spin"></span><span>running…</span></div>`, ev.id);
        } else if (ev.type === "tool_result") {
          const li = [...$("#trace").querySelectorAll("li")].reverse().find(x => x.dataset.id === ev.id) || traceItem("m1", `<span class="t-name">${esc(ev.name)}</span>`);
          const res = li.querySelector(".t-res") || li.appendChild(Object.assign(document.createElement("div"), { className: "t-res" }));
          res.innerHTML = `<span class="ic ${ev.ok ? "ok" : "bad"}">${ev.ok ? "✓" : "!"}</span><span>${esc(ev.summary || "")}</span>${ev.ms != null ? `<span class="ms">${ev.ms} ms</span>` : ""}`;
          if (ev.artifact && ev.artifact.sql) ev.artifact.sql.forEach(sq => li.insertAdjacentHTML("beforeend", `<div class="t-sql">${esc(sq)}</div>`));
          if (ev.artifact && ev.artifact.image) { images.push(ev.artifact.image); if (answered) flushImages(); }
        } else if (ev.type === "answer") {
          answered = true;
          bubble.innerHTML = md(ev.text);
          [...bubble.children].forEach((c, n) => { c.style.animation = `rise .4s ease ${n * 0.09}s both`; });
          flushImages();
          traceItem("answer", `💬 Answer composed from ${tools} tool result${tools === 1 ? "" : "s"}`);
        } else if (ev.type === "error") {
          bubble.innerHTML = `<span class="err">⚠️ ${esc(ev.text)}</span>`;
          traceItem("m3", `<span class="err">Error: ${esc(ev.text)}</span>`);
        } else if (ev.type === "done") {
          $("#stats").textContent = `${tools} tool call${tools === 1 ? "" : "s"} · ${ev.ms} ms`;
        }
        $("#thread").scrollTop = $("#thread").scrollHeight;
      }
    }
  } catch (e) {
    bubble.innerHTML = `<span class="err">⚠️ ${esc(e.message)}</span>`;
  } finally {
    state.busy = false; $("#send").disabled = false; $("#q").focus();
  }
}

async function writeNote() {
  $("#modal").classList.remove("hidden");
  $("#modalHow").textContent = "Writing…"; $("#modalBody").textContent = "";
  const r = await (await fetch("/api/note", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ student_id: state.sid, engine: state.engine }) })).json();
  $("#modalHow").textContent = r.how || ""; $("#modalBody").textContent = r.note || r.error;
}

init();
