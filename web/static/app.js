/* Web demo Knowledge Graph — Society & Events. Không dùng framework; gọi API /api/* của web/app.py. */
"use strict";

// ================================================================== tiện ích
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => (n == null || n === "" ? "—" : typeof n === "number" ? n.toLocaleString("vi-VN") : esc(n));
const pct = (x, d = 1) => (x == null ? "—" : (x * 100).toFixed(d).replace(".", ",") + "%");
const secs = (s) => (s == null ? "" : s < 60 ? `${String(s).replace(".", ",")} s` : `${Math.floor(s / 60)} ph ${Math.round(s % 60)} s`);
const state = { user: null, view: null };

async function api(path, opts = {}) {
  const o = { headers: {}, ...opts };
  if (o.json !== undefined) { o.body = JSON.stringify(o.json); o.headers["Content-Type"] = "application/json"; o.method = o.method || "POST"; }
  const r = await fetch(path, o);
  let data = null;
  try { data = await r.json(); } catch { /* không phải JSON */ }
  if (r.status === 401 && !path.endsWith("/login")) { showLogin(); throw new Error("Chưa đăng nhập"); }
  if (!r.ok) throw new Error((data && data.detail) || `${r.status} ${r.statusText}`);
  return data;
}

let toastTimer;
function toast(msg, bad = false) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), bad ? 7000 : 3500);
}
const fail = (e) => toast(e.message || String(e), true);

// tooltip dùng chung cho thanh biểu đồ
const tip = $("#tooltip");
document.addEventListener("mousemove", (e) => {
  const t = e.target.closest("[data-tip]");
  if (!t) { tip.hidden = true; return; }
  tip.innerHTML = t.dataset.tip; tip.hidden = false;
  const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8), y = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8);
  tip.style.left = x + "px"; tip.style.top = y + "px";
});

// ================================================================== màu node type (slot phân loại theo thứ tự cố định)
const TYPE_SLOT = { Organization: 1, Event: 2, Location: 3, Facility: 4, Award: 5, Project: 6, Person: 7, Company: 8 };
const TYPE_VI = { Organization: "Tổ chức", Event: "Sự kiện", Location: "Địa điểm", Facility: "Cơ sở", Award: "Giải thưởng",
  Project: "Công trình", Person: "Người", Company: "Doanh nghiệp", Category: "Nhóm phân loại" };
const cssVar = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const typeVar = (t) => (TYPE_SLOT[t] ? `--series-${TYPE_SLOT[t]}` : "--series-other");
const typeColor = (t) => cssVar(typeVar(t));
const typeDot = (t) => `<span class="dot" style="background:var(${typeVar(t)})" aria-hidden="true"></span>`;

// ================================================================== biểu đồ thanh ngang (1 chuỗi -> 1 màu, nhãn giá trị trực tiếp)
function bars(el, items, { max, value = fmt, domain } = {}) {
  const m = max ?? Math.max(1, ...items.map((i) => i.value || 0));
  el.innerHTML = items.map((i) => {
    const w = Math.max(0, Math.min(100, ((i.value || 0) / m) * 100));
    const ci = i.ci ? `<span class="ci" style="left:${(i.ci[0] / m) * 100}%;width:${((i.ci[1] - i.ci[0]) / m) * 100}%"></span>` : "";
    return `<div class="bar-row" data-tip="${esc(i.tip || `<b>${esc(i.label)}</b><br>${value(i.value)}`)}">
      <div class="lab" title="${esc(i.label)}">${i.dot || ""} ${esc(i.label)}${i.sub ? `<small>${esc(i.sub)}</small>` : ""}</div>
      <div class="track"><div class="fill" style="width:${w}%"></div>${ci}</div>
      <div class="val">${value(i.value)}</div></div>`;
  }).join("") + (domain ? `<p class="bar-sub">${esc(domain)}</p>` : "");
}

// ================================================================== đăng nhập & điều hướng
function showLogin() {
  state.user = null; $("#app").hidden = true; $("#login").hidden = false;
  $("#login-form [name=password]").focus();
}
function showApp(u) {
  state.user = u;
  document.body.classList.toggle("is-admin", u.role === "admin");
  $("#who-name").textContent = u.display || u.username;
  const r = $("#who-role"); r.textContent = u.role; r.className = "role " + u.role;
  $("#login").hidden = true; $("#app").hidden = false;
  route();
  if (u.role === "admin") Ingest.peek();
}
$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    showApp(await api("/api/login", { json: { username: f.get("username"), password: f.get("password") } }));
    $("#login-error").textContent = "";
  } catch (err) { $("#login-error").textContent = err.message; }
});
$("#logout").addEventListener("click", async () => { await api("/api/logout", { method: "POST" }).catch(() => {}); showLogin(); });

const ADMIN_VIEWS = new Set(["ingest", "trace", "runs", "console"]);
const VIEWS = {};
function route() {
  if (!state.user) return;
  let v = (location.hash || "#overview").slice(1).split("?")[0];
  if (!$(`#view-${v}`) || (ADMIN_VIEWS.has(v) && state.user.role !== "admin")) v = "overview";
  $$(".view").forEach((s) => s.classList.toggle("on", s.id === `view-${v}`));
  $$("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.view === v));
  state.view = v;
  VIEWS[v] && VIEWS[v]();
}
addEventListener("hashchange", route);
function go(view) { if (location.hash === "#" + view) route(); else location.hash = view; }

// ================================================================== TỔNG QUAN
VIEWS.overview = async function () {
  let d;
  try { d = await api("/api/overview"); } catch (e) { return fail(e); }
  const p = d.pipeline, neo = d.neo4j, ev = p.evaluate || {}, ex = p.extract_relations || {};
  const kpis = [
    { v: fmt(neo?.nodes), l: "Node trong Neo4j", s: neo ? `${fmt(neo.node_types.length)} loại node` : d.neo4j_error ? "Neo4j chưa chạy" : "" },
    { v: fmt(neo?.relationships), l: "Cạnh trong Neo4j", s: neo ? `${fmt(neo.relationship_types.length)} kiểu quan hệ` : "" },
    { v: esc(ev.queries_pass || "—"), l: "Câu hỏi mẫu đạt", s: ev.queries_fail?.length ? `chưa đạt: ${ev.queries_fail.join(", ")}` : "" },
    { v: ex.data_nodes_with_relation_pct != null ? String(ex.data_nodes_with_relation_pct).replace(".", ",") + "%" : "—",
      l: "Node dữ liệu có quan hệ", s: ex.residual_l5 != null ? `${fmt(ex.residual_l5)} node còn thiếu quan hệ` : "" },
    { v: p.validate ? fmt(Object.values(p.validate.violations || {}).reduce((a, b) => a + b, 0)) : "—", l: "Vi phạm ràng buộc",
      s: p.validate ? `${fmt(p.validate.relationships_out)} cạnh qua validate` : "" },
  ];
  $("#ov-kpis").innerHTML = kpis.map((k) => `<div class="kpi"><div class="v">${k.v}</div><div class="l">${k.l}</div><div class="s">${esc(k.s)}</div></div>`).join("");

  const sp = p.split_domain || {}, cl = p.clean || {}, mp = p.map_nodes || {}, rs = p.resolve || {}, ig = p.ingest || {};
  const dom = d.target_domain;
  const funnel = [
    { label: "Entity đầu vào", sub: "split_domain", value: sp.input_entities,
      tip: `<b>Đầu vào</b><br>${Object.entries(sp.by_domain || {}).map(([k, v]) => `${esc(k)}: ${fmt(v)}`).join("<br>")}` },
    { label: `Thuộc domain ${dom}`, sub: "split_domain", value: (sp.by_domain || {})[dom] },
    { label: "Sau làm sạch", sub: "clean", value: cl.output, tip: `<b>clean</b><br>gộp bản trùng: ${fmt(cl.merged_away)}<br>loại rác: ${fmt(cl.junk)}` },
    { label: "Có node type", sub: "map_nodes", value: mp.counts?.nodes,
      tip: `<b>map_nodes</b><br>node: ${fmt(mp.counts?.nodes)}<br>chuyển thành cạnh (reify): ${fmt(mp.counts?.reify_pending)}<br>không phải thực thể: ${fmt(mp.counts?.excluded)}` },
    { label: "Sau gộp thực thể", sub: "resolve", value: rs.output_nodes, tip: `<b>resolve</b><br>gộp: ${fmt(rs.merged)}<br>có vị trí: ${String(rs.nodes_with_location_pct ?? "—").replace(".", ",")}%` },
    { label: "Node graph (+ node sinh thêm)", sub: "extract_relations", value: ex.nodes,
      tip: `<b>extract_relations</b><br>${Object.entries(ex.nodes_by_origin || {}).map(([k, v]) => `${esc(k)}: ${fmt(v)}`).join("<br>")}` },
    { label: "Node trong Neo4j", sub: "ingest", value: ig.db_nodes },
  ].filter((x) => x.value != null);
  bars($("#ov-funnel"), funnel, { domain: `Cạnh: ${fmt(ex.relationships)} bóc được → ${fmt(ig.db_relationships)} ghi vào Neo4j` });

  const rp = ev.review_precision || {};
  const METHOD = { L0: "L0 · taxonomy", L1: "L1 · từ tên", L2: "L2 · metadata", L3: "L3 · danh mục hành chính", L4: "L4 · suy luận" };
  const vci = (p.validate && p.validate.review_precision) || {};
  bars($("#ov-precision"), Object.keys(rp).sort().map((k) => ({
    label: METHOD[k] || k, value: rp[k], ci: vci[k]?.ci95,
    tip: `<b>${esc(METHOD[k] || k)}</b><br>precision ${pct(rp[k])}${vci[k] ? `<br>${vci[k].correct}/${vci[k].labeled} đúng · CI95 ${pct(vci[k].ci95[0])}–${pct(vci[k].ci95[1])}` : ""}`,
  })), { max: 1, value: (v) => pct(v), domain: ev.gold ? `Gold set: recall ${pct(ev.gold.gold?.recall)}, precision ≥ ${pct(ev.gold.gold?.precision_lb)} · Holdout: recall ${pct(ev.gold.holdout?.recall)}` : "" });

  if (neo) {
    bars($("#ov-nodes"), neo.node_types.map((t) => ({ label: TYPE_VI[t.type] ? `${TYPE_VI[t.type]}` : t.type, sub: t.type, value: t.total, dot: typeDot(t.type),
      tip: `<b>${esc(t.type)}</b>: ${fmt(t.total)}<br>${Object.entries(t.by_origin).map(([k, v]) => `${esc(k)}: ${fmt(v)}`).join("<br>")}` })));
    bars($("#ov-rels"), neo.relationship_types.map((r) => ({ label: r.t.toLowerCase(), value: r.c })));
  } else {
    $("#ov-nodes").innerHTML = $("#ov-rels").innerHTML = `<p class="error">${esc(d.neo4j_error || "Neo4j chưa chạy")}</p>`;
  }
};

// ================================================================== INGEST
const STAGE_DESC = {
  split_domain: "Chia entity vào 3 domain theo quy tắc taxonomy",
  clean: "Chuẩn hóa tên, loại rác, gộp bản ghi trùng",
  map_nodes: "Gán node type / subtype theo ontology",
  resolve: "Entity resolution: gộp thực thể trùng, gắn vị trí",
  extract_relations: "Bóc quan hệ L0–L4 bằng quy tắc (không dùng LLM)",
  validate: "Kiểm tra ràng buộc ontology, loại cạnh sai",
  stats: "Thống kê chất lượng, so với lần chạy trước",
  ontology_doc: "Sinh docs/ontology.md",
  query_scope: "Sinh docs/query_scope.md",
  ingest: "Ghi vào Neo4j (MERGE theo id, xóa bản cũ)",
  export: "Đọc lại từ Neo4j, xuất graph.json",
  evaluate: "Chạy câu hỏi mẫu + chỉ số đánh giá",
};
function stageMetrics(name, r) {
  if (!r) return "";
  const kv = (o) => Object.entries(o || {}).map(([k, v]) => `${esc(k)} ${fmt(v)}`).join(" · ");
  switch (name) {
    case "split_domain": return `${fmt(r.input_entities)} entity → ${kv(r.by_domain)}` + (r.ids_overridden_by_later_file ? ` · ${fmt(r.ids_overridden_by_later_file)} bản ghi được cập nhật` : "");
    case "clean": return `${fmt(r.input)} → ${fmt(r.output)} (gộp ${fmt(r.merged_away)}, rác ${fmt(r.junk)})`;
    case "map_nodes": return kv(r.counts);
    case "resolve": return `${fmt(r.input_nodes)} → ${fmt(r.output_nodes)} node (gộp ${fmt(r.merged)})`;
    case "extract_relations": return `${fmt(r.nodes)} node · ${fmt(r.relationships)} cạnh · ${kv(r.by_method)}`;
    case "validate": return `${fmt(r.relationships_in)} → ${fmt(r.relationships_out)} cạnh · ${Object.keys(r.violations || {}).length ? "vi phạm: " + kv(r.violations) : "0 vi phạm"}`;
    case "stats": return r.diff_vs_previous_run ? `so với lần trước: mới ${fmt(r.diff_vs_previous_run.new)} · đổi ${fmt(r.diff_vs_previous_run.changed)} · xóa ${fmt(r.diff_vs_previous_run.removed)}` : `${fmt(r.entities)} entity`;
    case "ontology_doc": return `${fmt(r.node_types)} node type · ${fmt(r.relationship_types)} quan hệ`;
    case "query_scope": return `${fmt(r.queries)} câu hỏi · ${fmt(r.multi_hop)} multi-hop`;
    case "ingest": return `DB: ${fmt(r.db_nodes)} node · ${fmt(r.db_relationships)} cạnh · xóa cũ ${fmt(r.stale_nodes_deleted)} node / ${fmt(r.stale_relationships_deleted)} cạnh`;
    case "export": return `${fmt(r.nodes)} node · ${fmt(r.relationships)} cạnh · ${fmt(r.size_mb)} MB` + (r.matches_validated ? " · khớp dữ liệu validate" : "");
    case "evaluate": return `câu hỏi đạt ${esc(r.queries_pass)}` + (r.queries_fail?.length ? ` · chưa đạt ${esc(r.queries_fail.join(", "))}` : "");
    default: return "";
  }
}

const Ingest = {
  cfg: null, next: 0, timer: null, uploads: {}, selected: new Set(), lastState: null,
  async load() {
    try { this.cfg = await api("/api/ingest/config"); } catch (e) { return fail(e); }
    $("#ing-inputs").innerHTML = this.cfg.inputs.map((i) => `<code>${esc(i)}</code>`).join(", ");
    $("#ing-presets").innerHTML = Object.entries(this.cfg.presets).map(([k, p], i) =>
      `<label><input type="radio" name="preset" value="${esc(k)}" ${i === 0 ? "checked" : ""}> ${esc(p.label)}</label>`).join("") +
      `<label><input type="radio" name="preset" value="custom"> Tự chọn</label>`;
    $("#ing-stages").innerHTML = this.cfg.stages.map((s) =>
      `<label title="${esc(STAGE_DESC[s] || "")}"><input type="checkbox" value="${esc(s)}"> ${esc(s)}</label>`).join("");
    this.applyPreset();
    await this.listUploads();
    this.next = 0; $("#ing-log").innerHTML = "";
    await this.poll(true);
  },
  applyPreset() {
    const k = $("input[name=preset]:checked")?.value;
    const p = this.cfg.presets[k];
    if (p) $$("#ing-stages input").forEach((c) => (c.checked = p.stages.includes(c.value)));
    this.hint();
  },
  stages() { return $$("#ing-stages input:checked").map((c) => c.value); },
  hint() {
    const st = this.stages(), h = $("#ing-hint");
    if (this.selected.size && !st.includes("split_domain")) h.textContent = "Có file mới: cần chạy từ split_domain (chọn “Toàn bộ pipeline”).";
    else if (!st.includes("ingest")) h.textContent = "Không có stage ingest: Neo4j sẽ không thay đổi.";
    else h.textContent = `${st.length} stage`;
  },
  async listUploads() {
    const ups = this.cfg.uploads;
    const box = $("#ing-uploads");
    if (!ups.length) { box.innerHTML = ""; return; }
    box.innerHTML = ups.map((u) => `<div class="upload" data-path="${esc(u.path)}"><div class="head">
        <input type="checkbox" class="pick" ${this.selected.has(u.path) ? "checked" : ""} aria-label="Dùng file này">
        <span class="name">${esc(u.name)}</span><span class="muted sm">${fmt(Math.round(u.size / 1024))} KB</span>
        <button class="btn ghost sm del" title="Xóa file">✕</button></div><div class="info muted sm">đang kiểm tra…</div></div>`).join("");
    for (const u of ups) this.inspect(u.path);
  },
  async inspect(path, info) {
    const el = $(`.upload[data-path="${CSS.escape(path)}"] .info`);
    try { info = info || (await api(`/api/ingest/inspect?path=${encodeURIComponent(path)}`)); } catch (e) { el.textContent = e.message; return; }
    this.uploads[path] = info;
    el.classList.remove("muted");
    el.innerHTML = `<span class="badge info">${fmt(info.records)} bản ghi</span> <span class="badge good">${fmt(info.new)} mới</span>
      <span class="badge neutral">${fmt(info.update)} cập nhật</span>
      ${info.n_errors ? `<span class="badge bad">✕ ${fmt(info.n_errors)} lỗi</span><ul class="errs">${info.errors.slice(0, 5).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      <ul>${info.preview.map((r) => `<li>${esc(r.canonical_name)} ${r.update ? '<span class="faint">(cập nhật)</span>' : ""}</li>`).join("")}</ul>`;
  },
  async upload(file) {
    const fd = new FormData(); fd.append("file", file);
    try {
      const info = await api("/api/ingest/upload", { method: "POST", body: fd });
      toast(`Đã tải lên ${info.name}: ${info.records} bản ghi`);
      this.selected.add(info.path);
      this.cfg = await api("/api/ingest/config");
      await this.listUploads();
      $$("input[name=preset]")[0].checked = true; this.applyPreset();
    } catch (e) { fail(e); }
  },
  async run() {
    const stages = this.stages();
    if (!stages.length) return toast("Chọn ít nhất 1 stage", true);
    try {
      const st = await api("/api/ingest/run", { json: { stages, inputs: [...this.selected] } });
      this.next = 0; $("#ing-log").innerHTML = ""; $("#ing-result").innerHTML = "";
      this.render(st); this.schedule();
    } catch (e) { fail(e); }
  },
  async stop() { try { this.render(await api("/api/ingest/stop", { method: "POST" })); } catch (e) { fail(e); } },
  schedule() { clearTimeout(this.timer); this.timer = setTimeout(() => this.poll(), 1000); },
  async peek() {   // gọi khi đăng nhập: có pipeline đang chạy thì hiện nhãn ở sidebar
    try { const s = await api("/api/ingest/status?since=999999999"); this.pill(s); if (s.state === "running") this.schedule(); } catch { /* bỏ qua */ }
  },
  pill(s) {
    const p = $("#pipeline-pill");
    p.hidden = s.state !== "running";
    p.textContent = `⏳ Pipeline đang chạy · ${secs(s.elapsed)}`;
    p.onclick = () => go("ingest");
  },
  async poll(first = false) {
    let s;
    try { s = await api(`/api/ingest/status?since=${this.next}`); } catch { return; }
    this.pill(s);
    if (state.view === "ingest") this.render(s, first);
    else this.next = s.next;
    if (s.state === "running") this.schedule();
    else if (this.lastState === "running" && s.state !== "running") {
      toast(s.state === "done" ? "Pipeline chạy xong" : "Pipeline lỗi — xem log", s.state !== "done");
    }
    this.lastState = s.state;
  },
  render(s, first = false) {
    const log = $("#ing-log");
    const html = s.lines.map((l) => {
      const c = l.startsWith("▶") ? "st" : l.startsWith("✔") ? "ok" : /^(✘|Traceback|\w*Error)/.test(l) ? "er" : "";
      return c ? `<span class="${c}">${esc(l)}</span>` : esc(l);
    }).join("\n");
    if (html) log.insertAdjacentHTML("beforeend", (log.innerHTML ? "\n" : "") + html);
    this.next = s.next;
    if ($("#ing-follow").checked) log.scrollTop = log.scrollHeight;

    const label = { idle: "Chưa chạy trong phiên web này", running: "Đang chạy", done: "Hoàn tất", failed: "Lỗi" }[s.state];
    $("#ing-state").innerHTML = `${label}${s.elapsed ? " · " + secs(s.elapsed) : ""}${s.user ? " · bởi " + esc(s.user) : ""}`;
    $("#ing-run").disabled = s.state === "running"; $("#ing-stop").hidden = s.state !== "running";
    const icon = { pending: "", running: "", done: "✓", failed: "✕", skipped: "–" };
    $("#ing-timeline").innerHTML = s.stages.length ? s.stages.map((st) => `<li class="${st.status}">
        <span class="ic">${icon[st.status]}</span>
        <div><div class="nm">${esc(st.name)}</div><div class="desc">${esc(STAGE_DESC[st.name] || "")}</div>
          ${st.result ? `<div class="metrics">${stageMetrics(st.name, st.result)}</div>` : ""}</div>
        <span class="secs">${st.status === "running" ? "đang chạy" : secs(st.seconds)}</span></li>`).join("")
      : `<li><span></span><span class="muted">Chọn nguồn dữ liệu và stage rồi bấm “Chạy pipeline”.</span></li>`;
    if (s.state === "done" || s.state === "failed") this.result(s);
  },
  result(s) {
    const r = Object.fromEntries(s.stages.map((x) => [x.name, x.result || {}]));
    const diff = r.stats?.diff_vs_previous_run;
    const names = s.inputs.flatMap((p) => (this.uploads[p]?.preview || []).map((x) => x.canonical_name));
    $("#ing-result").innerHTML = s.state === "failed"
      ? `<div class="result-box bad"><b>✕ Pipeline dừng với mã lỗi ${esc(s.returncode)}.</b> Xem log bên dưới. Neo4j chỉ thay đổi nếu stage ingest đã chạy xong.</div>`
      : `<div class="result-box"><b>✓ Hoàn tất${s.run_id ? ` — lần chạy <span class="link" data-run="${esc(s.run_id)}">${esc(s.run_id)}</span>` : ""}</b>
        <div class="kv">
          ${diff ? `<div><b>${fmt(diff.new)}</b>entity mới</div><div><b>${fmt(diff.changed)}</b>thay đổi</div><div><b>${fmt(diff.removed)}</b>bị xóa</div>` : ""}
          ${r.ingest?.db_nodes != null ? `<div><b>${fmt(r.ingest.db_nodes)}</b>node trong Neo4j</div><div><b>${fmt(r.ingest.db_relationships)}</b>cạnh trong Neo4j</div>` : ""}
          ${r.evaluate?.queries_pass ? `<div><b>${esc(r.evaluate.queries_pass)}</b>câu hỏi đạt</div>` : ""}
        </div>
        ${names.length ? `<div class="sm">Xem entity vừa nạp: <span class="chips">${names.map((n) => `<button class="chip" data-explore="${esc(n)}">${esc(n)}</button>`).join("")}</span></div>` : ""}</div>`;
  },
};
VIEWS.ingest = () => Ingest.load();
$("#ing-presets").addEventListener("change", () => Ingest.applyPreset());
$("#ing-stages").addEventListener("change", () => { $("input[name=preset][value=custom]").checked = true; Ingest.hint(); });
$("#ing-run").addEventListener("click", () => Ingest.run());
$("#ing-stop").addEventListener("click", () => Ingest.stop());
$("#ing-file").addEventListener("change", (e) => { if (e.target.files[0]) Ingest.upload(e.target.files[0]); e.target.value = ""; });
const drop = $("#drop");
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => { const f = e.dataTransfer.files[0]; if (f) Ingest.upload(f); });
$("#ing-uploads").addEventListener("click", async (e) => {
  const box = e.target.closest(".upload"); if (!box) return;
  const path = box.dataset.path;
  if (e.target.classList.contains("pick")) {
    e.target.checked ? Ingest.selected.add(path) : Ingest.selected.delete(path);
    if (e.target.checked) { $$("input[name=preset]")[0].checked = true; Ingest.applyPreset(); } else Ingest.hint();
  } else if (e.target.classList.contains("del")) {
    if (!confirm("Xóa file tải lên này?")) return;
    try { await api(`/api/ingest/upload?path=${encodeURIComponent(path)}`, { method: "DELETE" }); Ingest.selected.delete(path);
      Ingest.cfg = await api("/api/ingest/config"); Ingest.listUploads(); } catch (err) { fail(err); }
  }
});

// ================================================================== TRUY VẾT
const TRACE_EXAMPLES = [
  ["0008e2e7-f27b-42f7-814f-0240eea7dce2", "Đi thẳng vào graph"],
  ["001c825b-6eb0-4ca3-a602-059d43c78a07", "Gộp ở entity resolution"],
  ["00237036-46cf-45ea-884e-75b9beb0aed0", "Gộp bản trùng ở clean"],
  ["0017170d-24e1-49fa-a3b2-7603629d8202", "Danh hiệu → cạnh"],
  ["000ddd56-fdf4-42c1-a911-a87e5642c8bb", "Bị loại (không phải thực thể)"],
  ["000099a3-9ce7-408c-99a6-74547d11ca6c", "Thuộc domain khác"],
];
const STAGE_VI = { input: "Đầu vào", split_domain: "split_domain", clean: "clean", map_nodes: "map_nodes", resolve: "resolve",
  extract_relations: "extract_relations", validate: "validate", ingest: "Neo4j" };
const TRACE_ICON = { ok: "✓", merged: "⇢", excluded: "!", stop: "■", missing: "✕", pending: "…" };
VIEWS.trace = () => {
  $("#trace-examples").innerHTML = TRACE_EXAMPLES.map(([id, l]) => `<button class="chip" data-trace="${esc(id)}">${esc(l)}</button>`).join("");
};
async function runTrace(q) {
  q = q.trim(); if (!q) return;
  $("#trace-q").value = q;
  const isId = /^[0-9a-f-]{20,}$|^[a-z]+:/i.test(q);
  $("#trace-out").innerHTML = `<li><span></span><p class="muted">Đang quét các file trung gian…</p></li>`;
  let d;
  try { d = await api(`/api/trace?${isId ? "id" : "name"}=${encodeURIComponent(q)}`); } catch (e) { $("#trace-out").innerHTML = ""; return fail(e); }
  $("#trace-out").innerHTML = d.steps.map((s) => {
    const det = { ...s.detail }; const edges = det.edges; delete det.edges;
    const miss = det.missing_relations; delete det.missing_relations;
    const nodeId = det.node_id; delete det.rel_ids;
    const rows = Object.entries(det).filter(([, v]) => v != null && !(Array.isArray(v) && !v.length))
      .map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(typeof v === "object" ? JSON.stringify(v) : v)}</dd>`).join("");
    const etable = edges && edges.length ? `<table class="table" style="margin-top:8px"><thead><tr><th>Quan hệ</th><th>Node kia</th><th>Tầng</th><th>Quy tắc</th><th>Tin cậy</th></tr></thead><tbody>
      ${edges.map((e) => `<tr><td><code>${e.dir === "out" ? "→" : "←"} ${esc(e.type)}</code>${e.valid_to ? ` <span class="faint sm">(đến ${esc(e.valid_to)})</span>` : ""}</td>
        <td>${esc(e.other || e.other_id)}</td><td>${esc(e.method)}</td><td class="sm">${esc(e.rule)}</td><td class="num">${esc(e.confidence)}</td></tr>`).join("")}</tbody></table>` : "";
    return `<li class="${s.status}"><div class="rail"><span class="ic">${TRACE_ICON[s.status] || "?"}</span><span class="ln"></span></div>
      <div class="body"><div class="stage">${esc(STAGE_VI[s.stage] || s.stage)}</div><div class="title">${esc(s.title)}</div>
        ${rows ? `<dl class="kvs">${rows}</dl>` : ""}${etable}
        ${miss && miss.length ? `<p class="sm muted">Quan hệ kỳ vọng nhưng chưa bóc được: ${esc(miss.join(", "))}</p>` : ""}
        ${s.stage === "ingest" && nodeId && s.status === "ok" ? `<button class="btn sm" data-open="${esc(nodeId)}">Mở trong graph →</button>` : ""}
        ${s.record ? `<details><summary>Bản ghi</summary><pre class="json">${esc(JSON.stringify(s.record, null, 2))}</pre></details>` : ""}</div></li>`;
  }).join("") + `<p class="muted sm">Quét ${fmt(d.ms)} ms.</p>`;
}
$("#trace-form").addEventListener("submit", (e) => { e.preventDefault(); runTrace($("#trace-q").value); });

// ================================================================== LỊCH SỬ CHẠY
VIEWS.runs = async () => {
  let rs;
  try { rs = await api("/api/runs"); } catch (e) { return fail(e); }
  $("#runs-table").innerHTML = `<thead><tr><th>Lần chạy</th><th>Stage</th><th class="num">Thời gian</th><th class="num">Node DB</th><th>Thay đổi</th></tr></thead><tbody>` +
    rs.map((r) => `<tr data-run="${esc(r.run_id)}"><td><code>${esc(r.run_id)}</code>${r.inputs?.length > 1 ? `<div class="sm faint">+${r.inputs.length - 1} file</div>` : ""}</td>
      <td class="sm">${r.stages.length >= 10 ? `<span class="badge info">toàn bộ (${r.stages.length})</span>` : esc(r.stages.join(", "))}</td>
      <td class="num">${secs(r.seconds)}</td><td class="num">${fmt(r.nodes)}</td>
      <td class="sm">${r.diff ? `+${fmt(r.diff.new)} / ~${fmt(r.diff.changed)} / −${fmt(r.diff.removed)}` : ""}</td></tr>`).join("") + "</tbody>";
};
async function showRun(id) {
  $$("#runs-table tr").forEach((t) => t.classList.toggle("sel", t.dataset.run === id));
  let s;
  try { s = await api(`/api/runs/${encodeURIComponent(id)}`); } catch (e) { return fail(e); }
  const st = s.stages || {};
  const el = $("#run-detail"); el.className = "";
  el.innerHTML = `<h3>Lần chạy ${esc(id)}</h3><p class="muted sm">Đầu vào: ${(s.inputs || []).map((i) => `<code>${esc(i)}</code>`).join(", ")}</p>
    <div class="bars" id="run-bars"></div>
    <ol class="timeline">${Object.entries(st).map(([n, r]) => `<li class="done"><span class="ic">✓</span><div><div class="nm">${esc(n)}</div>
      <div class="metrics">${stageMetrics(n, r)}</div></div><span class="secs">${secs(r.seconds)}</span></li>`).join("")}</ol>
    <details><summary>summary.json</summary><pre class="json">${esc(JSON.stringify(s, null, 2))}</pre></details>`;
  bars($("#run-bars"), Object.entries(st).map(([n, r]) => ({ label: n, value: r.seconds || 0 })), { value: (v) => secs(v), domain: "Thời gian chạy từng stage" });
}

// ================================================================== KHÁM PHÁ GRAPH
function cyStyle() {
  return [
    { selector: "node", style: { "background-color": (n) => typeColor(n.data("node_type")), label: "data(short)", "font-size": 10, color: cssVar("--text-primary"),
      "text-valign": "bottom", "text-margin-y": 4, "min-zoomed-font-size": 7, "text-wrap": "ellipsis", "text-max-width": 140, width: 18, height: 18,
      "border-width": 2, "border-color": cssVar("--surface-1"), "text-background-color": cssVar("--surface-1"), "text-background-opacity": 0.75, "text-background-padding": 1 } },
    { selector: "node.center", style: { width: 28, height: 28, "font-weight": 700, "font-size": 11 } },
    { selector: "node:selected", style: { "border-color": cssVar("--text-primary"), "border-width": 3 } },
    { selector: "edge", style: { width: 1.5, "line-color": cssVar("--border"), "target-arrow-color": cssVar("--text-faint"), "target-arrow-shape": "triangle",
      "arrow-scale": 0.8, "curve-style": "bezier", label: "data(label)", "font-size": 8, color: cssVar("--text-secondary"), "text-rotation": "autorotate",
      "text-background-color": cssVar("--surface-1"), "text-background-opacity": 0.85, "text-background-padding": 1, "min-zoomed-font-size": 8 } },
    { selector: "edge.schema", style: { "line-style": "dashed", opacity: 0.6 } },
    { selector: "edge:selected", style: { "line-color": cssVar("--accent"), "target-arrow-color": cssVar("--accent"), width: 2.5 } },
  ];
}
const short = (s) => (s && s.length > 38 ? s.slice(0, 36) + "…" : s || "");
function toElements(nodes, edges, centerId) {
  return [
    ...nodes.map((n) => ({ group: "nodes", data: { id: n.id, name: n.name, short: short(n.name), node_type: n.node_type, raw: n }, classes: n.id === centerId ? "center" : "" })),
    ...edges.map((e) => ({ group: "edges", data: { id: "e:" + e.id, source: e.source, target: e.target, label: e.type.toLowerCase(), raw: e },
      classes: ["INSTANCE_OF", "SUBCATEGORY_OF"].includes(e.type) ? "schema" : "" })),
  ];
}
function legend(el, cy) {
  const types = [...new Set(cy.nodes().map((n) => n.data("node_type")))];
  el.hidden = !types.length;
  el.innerHTML = types.map((t) => `<span>${typeDot(t)} ${esc(TYPE_VI[t] || t)}</span>`).join("");
}

const Explore = {
  cy: null,
  init() {
    if (this.cy) return;
    this.cy = cytoscape({ container: $("#cy"), style: cyStyle(), wheelSensitivity: 0.25, minZoom: 0.1, maxZoom: 3 });
    this.cy.on("tap", "node", (e) => this.detail(e.target.data("raw")));
    this.cy.on("dbltap", "node", (e) => this.expand(e.target.id()));
    this.cy.on("tap", "edge", (e) => this.edgeDetail(e.target.data("raw")));
    api("/api/overview").then((d) => {
      const types = (d.neo4j?.node_types || []).map((t) => t.type);
      $("#ex-type").innerHTML = `<option value="">Mọi loại node</option>` + types.map((t) => `<option value="${esc(t)}">${esc(TYPE_VI[t] || t)} (${esc(t)})</option>`).join("");
    }).catch(() => {});
  },
  async search() {
    const q = $("#ex-q").value.trim(); if (!q) return;
    let rs;
    try { rs = await api(`/api/search?q=${encodeURIComponent(q)}&type=${encodeURIComponent($("#ex-type").value)}&limit=30`); } catch (e) { return fail(e); }
    $("#ex-results").innerHTML = rs.length ? rs.map((r) => `<div class="result" data-open="${esc(r.id)}">${typeDot(r.node_type)}
      <div><div class="n">${esc(r.name)}</div><div class="m">${esc(r.node_type)}${r.subtype ? ":" + esc(r.subtype) : ""} · ${fmt(r.degree)} cạnh${r.origin && r.origin !== "data" ? " · " + esc(r.origin) : ""}</div>
      ${r.aliases?.length ? `<div class="m faint">còn gọi: ${esc(r.aliases.slice(0, 3).join("; "))}</div>` : ""}</div></div>`).join("")
      : `<p class="muted sm">Không tìm thấy.</p>`;
    return rs;
  },
  async open(id, reset = true) {
    this.init();
    if (reset) this.cy.elements().remove();
    await this.expand(id);
  },
  async expand(id) {
    let d;
    try { d = await api(`/api/node/${encodeURIComponent(id)}`); } catch (e) { return fail(e); }
    const cy = this.cy;
    const fresh = toElements(d.nodes, d.edges, d.center.id).filter((el) => !cy.getElementById(el.data.id).length);
    const anchor = cy.getElementById(id);
    const pos = anchor.length ? anchor.position() : { x: 0, y: 0 };
    cy.add(fresh.map((el) => (el.group === "nodes" ? { ...el, position: { x: pos.x + (Math.random() - 0.5) * 80, y: pos.y + (Math.random() - 0.5) * 80 } } : el)));
    cy.nodes().removeClass("center"); cy.getElementById(d.center.id).addClass("center");
    this.layout(!anchor.length);
    $("#ex-empty").hidden = cy.nodes().length > 0;
    legend($("#ex-legend"), cy);
    this.detail(d.center, d);
  },
  layout(randomize = true) {
    this.cy.layout({ name: "cose", animate: false, randomize, nodeRepulsion: () => 9000, idealEdgeLength: () => 90, padding: 30, fit: true }).run();
  },
  async detail(n, d) {
    if (!d) { try { d = await api(`/api/node/${encodeURIComponent(n.id)}?limit=1`); } catch (e) { return fail(e); } }
    const p = { ...(d.center.props || {}) };
    const main = ["id", "node_type", "subtype", "origin", "aliases", "is_series", "year", "edition", "scope", "method", "run_id", "source_ids"];
    const rows = main.filter((k) => p[k] != null && !(Array.isArray(p[k]) && !p[k].length))
      .map((k) => `<dt>${esc(k)}</dt><dd>${esc(Array.isArray(p[k]) ? p[k].join("; ") : p[k])}</dd>`).join("");
    const rest = Object.keys(p).filter((k) => !main.includes(k) && k !== "name");
    $("#ex-detail").innerHTML = `<div class="row gap">${typeDot(d.center.node_type)}<span class="muted sm">${esc(d.center.labels.join(" : "))}</span></div>
      <h3 style="margin-top:6px">${esc(d.center.name)}</h3>
      <dl class="kvs">${rows}${rest.map((k) => `<dt>${esc(k)}</dt><dd>${esc(typeof p[k] === "object" ? JSON.stringify(p[k]) : p[k])}</dd>`).join("")}</dl>
      <h3 style="margin-top:14px">Quan hệ (${fmt(d.degree_total)})</h3>
      <div class="deg">${d.degree.map((g) => `<div><span class="t">${g.outgoing ? "→" : "←"} ${esc(g.type.toLowerCase())}</span><b>${fmt(g.c)}</b></div>`).join("") || '<span class="muted">Không có cạnh.</span>'}</div>
      ${d.degree_total > (d.shown ?? 0) && d.shown > 1 ? `<p class="sm muted">Đang hiển thị ${fmt(d.shown)}/${fmt(d.degree_total)} cạnh (ưu tiên cạnh ngữ nghĩa).</p>` : ""}
      <div class="row gap" style="margin-top:10px"><button class="btn sm" data-expand="${esc(d.center.id)}">Mở rộng lân cận</button>
      ${state.user?.role === "admin" && d.center.props?.origin === "data" ? `<button class="btn sm ghost" data-trace-node="${esc(d.center.id)}">Truy vết pipeline</button>` : ""}</div>`;
  },
  edgeDetail(e) {
    const p = e.props || {};
    $("#ex-detail").innerHTML = `<span class="muted sm">Quan hệ</span><h3><code>${esc(e.type.toLowerCase())}</code></h3>
      <p class="sm">${esc(this.cy.getElementById(e.source).data("name"))} <b>→</b> ${esc(this.cy.getElementById(e.target).data("name"))}</p>
      <dl class="kvs">${Object.entries(p).filter(([, v]) => v != null).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>`;
  },
};
VIEWS.explore = () => { Explore.init(); setTimeout(() => Explore.cy.resize(), 0); };
$("#ex-form").addEventListener("submit", (e) => { e.preventDefault(); Explore.search(); });
let exTimer;
$("#ex-q").addEventListener("input", () => { clearTimeout(exTimer); exTimer = setTimeout(() => Explore.search(), 300); });
$("#ex-type").addEventListener("change", () => Explore.search());
$("#ex-fit").addEventListener("click", () => Explore.cy?.fit(undefined, 30));
$("#ex-relayout").addEventListener("click", () => Explore.cy && Explore.layout(true));
$("#ex-clear").addEventListener("click", () => { Explore.cy?.elements().remove(); $("#ex-empty").hidden = false; $("#ex-legend").hidden = true; });

async function exploreByName(name) {
  go("explore"); Explore.init();
  $("#ex-q").value = name;
  const rs = await Explore.search();
  if (rs && rs.length) Explore.open((rs.find((r) => r.name === name) || rs[0]).id);
}

// ================================================================== CÂU HỎI MẪU
const PRIO = { must: ["good", "bắt buộc"], should: ["info", "nên có"], could: ["neutral", "có thì tốt"] };
const Queries = {
  list: null, cur: null,
  async load() {
    if (!this.list) {
      try { this.list = (await api("/api/queries")).queries; } catch (e) { return fail(e); }
    }
    let g = null, html = "";
    for (const q of this.list) {
      if (q.group !== g) { g = q.group; html += `<div class="q-group">${esc(q.group_label)}</div>`; }
      html += `<div class="q-item ${this.cur === q.id ? "on" : ""}" data-q="${esc(q.id)}"><span class="id">${esc(q.id)}</span><span>${esc(q.question)}</span></div>`;
    }
    $("#q-list").innerHTML = html;
    if (!this.cur && this.list.length) this.show(this.list[0].id);
  },
  show(id) {
    const q = this.list.find((x) => x.id === id); if (!q) return;
    this.cur = id;
    $$(".q-item").forEach((el) => el.classList.toggle("on", el.dataset.q === id));
    const pr = PRIO[q.priority] || ["neutral", q.priority];
    const hops = q.path.length;
    $("#q-detail").innerHTML = `<div class="card">
      <div class="row gap"><code>${esc(q.id)}</code><span class="badge ${pr[0]}">${esc(pr[1])}</span>
        <span class="badge neutral">${hops} bước${q.path.some((p) => /\*/.test(p)) ? "+" : ""}</span><span class="muted sm">${esc(q.group_label)}</span></div>
      <h2 style="margin-top:8px">${esc(q.question)}</h2>
      <div class="path">${q.path.map((p) => `<span>${esc(p)}</span>`).join("<b class='faint'>›</b>")}</div>
      <form id="q-form"><div class="params">${Object.entries(q.params).map(([k, v]) => `<label>${esc(k)}${v.type ? ` <span class="faint">(${esc(v.type)})</span>` : ""}
          <input name="${esc(k)}" value="${esc(v.value ?? "")}"></label>`).join("")}</div>
        <div class="row gap"><button class="btn primary">▶ Chạy</button>
        ${q.expect.length ? `<span class="muted sm">Kỳ vọng có: ${esc(q.expect.join("; "))}</span>` : ""}</div></form>
      <details><summary>Cypher</summary><pre class="json">${esc(q.cypher)}</pre></details>
      ${q.depends_on.length ? `<details><summary>Phụ thuộc</summary><ul class="sm">${q.depends_on.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>` : ""}
      </div><div id="q-result"></div>`;
    $("#q-form").addEventListener("submit", (e) => { e.preventDefault(); this.run(); });
  },
  async run() {
    const params = Object.fromEntries(new FormData($("#q-form")));
    $("#q-result").innerHTML = `<div class="card muted">Đang chạy…</div>`;
    let r;
    try { r = await api(`/api/queries/${this.cur}/run`, { json: { params } }); } catch (e) { $("#q-result").innerHTML = ""; return fail(e); }
    const ST = { pass: ["good", "✓ Đạt — có đủ đáp án kỳ vọng"], fail: ["bad", "✕ Thiếu đáp án kỳ vọng"], rows: ["info", "Có kết quả"], empty: ["warn", "! Không có kết quả"] };
    const s = ST[r.status] || ["neutral", r.status];
    const keys = r.rows.length ? Object.keys(r.rows[0]) : [];
    const cell = (v) => Array.isArray(v) ? (v.length ? v.map((x) => cellOne(x)).join('<span class="faint"> · </span>') : '<span class="faint">—</span>') : cellOne(v);
    $("#q-result").innerHTML = `<div class="card">
      <div class="row gap"><span class="badge ${s[0]}">${s[1]}</span><span class="muted sm">${fmt(r.n_rows)} dòng · ${fmt(r.ms)} ms</span>
        ${r.custom_params ? '<span class="muted sm">(tham số tự nhập: không so đáp án kỳ vọng)</span>' : ""}</div>
      ${r.missing?.length ? `<p class="error sm">Thiếu: ${esc(r.missing.join("; "))}</p>` : ""}
      ${r.renamed?.length ? `<p class="muted sm">Tên nhập được quy về tên chính: ${r.renamed.map(([a, b]) => `${esc(a)} → ${esc(b)}`).join("; ")}</p>` : ""}
      <div class="scroll" style="max-height:60vh;margin-top:8px"><table class="table"><thead><tr>${keys.map((k) => `<th>${esc(k)}</th>`).join("")}</tr></thead>
      <tbody>${r.rows.map((row) => `<tr>${keys.map((k) => `<td class="${typeof row[k] === "number" ? "num" : ""}">${cell(row[k])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      <p class="muted sm">Bấm vào tên để mở trong graph.</p></div>`;
  },
};
function cellOne(v) {
  if (v == null) return '<span class="faint">—</span>';
  if (typeof v === "string" && v.length > 2 && !/^\d/.test(v)) return `<span class="link" data-explore="${esc(v)}">${esc(v)}</span>`;
  return typeof v === "object" ? esc(JSON.stringify(v)) : fmt(v);
}
VIEWS.queries = () => Queries.load();
$("#q-list").addEventListener("click", (e) => { const it = e.target.closest("[data-q]"); if (it) Queries.show(it.dataset.q); });

// ================================================================== CYPHER CONSOLE
const CY_EXAMPLES = [
  ["Cây trực thuộc của 1 đơn vị (multi-hop)", "MATCH p = (o:Organization {name: 'Nhà tạm giữ Công an huyện Cam Lộ'})-[:PART_OF*1..4]->(:Organization)\nOPTIONAL MATCH q = (o)-[:LOCATED_IN*1..3]->(:Location)\nRETURN p, q"],
  ["Sự kiện ở tỉnh Quảng Trị (qua cây hành chính)", "MATCH p = (e:Event)-[:HELD_IN]->(:Location)-[:LOCATED_IN*0..2]->(:Location:Province {name: 'Tỉnh Quảng Trị'})\nRETURN p LIMIT 40"],
  ["Tỉnh cũ sáp nhập vào tỉnh mới (2025)", "MATCH p = (old:Location:Province)-[:MERGED_INTO]->(new:Location:Province)\nRETURN p"],
  ["Chuỗi sự kiện và các kỳ", "MATCH p = (e:Event)-[:EDITION_OF]->(s:Event {is_series: true})\nRETURN p LIMIT 60"],
  ["Thống kê sự kiện theo loại", "MATCH (e:Event)\nRETURN e.subtype AS loai, count(*) AS so_luong ORDER BY so_luong DESC"],
  ["Cạnh theo tầng bóc & độ tin cậy", "MATCH ()-[r]->()\nRETURN r.method AS tang, type(r) AS quan_he, count(*) AS so_canh, round(avg(r.confidence), 2) AS tin_cay_tb\nORDER BY tang, so_canh DESC"],
];
const Console = {
  cy: null, last: null,
  init() {
    if (!$("#cy-examples").options.length || $("#cy-examples").options.length === 1) {
      $("#cy-examples").innerHTML = `<option value="">Ví dụ…</option>` + CY_EXAMPLES.map(([l], i) => `<option value="${i}">${esc(l)}</option>`).join("");
    }
    if (!$("#cy-query").value) $("#cy-query").value = CY_EXAMPLES[0][1];
  },
  async run() {
    const query = $("#cy-query").value;
    $("#cy-meta").textContent = "Đang chạy…";
    let r;
    try { r = await api("/api/cypher", { json: { query } }); } catch (e) { $("#cy-meta").textContent = ""; return fail(e); }
    this.last = r;
    $("#cy-meta").textContent = `${fmt(r.rows.length)} dòng${r.truncated ? " (đã cắt)" : ""} · ${fmt(r.nodes.length)} node · ${fmt(r.edges.length)} cạnh · ${fmt(r.ms)} ms`;
    $("#cy-table").innerHTML = `<table class="table"><thead><tr>${r.keys.map((k) => `<th>${esc(k)}</th>`).join("")}</tr></thead><tbody>
      ${r.rows.map((row) => `<tr>${r.keys.map((k) => `<td>${consoleCell(row[k])}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
    this.tab(r.nodes.length ? "graph" : "table");
    if (r.nodes.length) {
      if (!this.cy) {
        this.cy = cytoscape({ container: $("#cy-graph"), style: cyStyle(), wheelSensitivity: 0.25 });
        this.cy.on("dbltap", "node", (e) => exploreByName(e.target.data("name")));
      }
      this.cy.elements().remove();
      this.cy.add(toElements(r.nodes, r.edges));
      this.cy.layout({ name: "cose", animate: false, nodeRepulsion: () => 9000, idealEdgeLength: () => 90, padding: 30 }).run();
    }
  },
  tab(t) {
    $$("#view-console .tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === t));
    $("#cy-graph").hidden = t !== "graph"; $("#cy-table").hidden = t !== "table";
    if (t === "graph" && this.cy) { this.cy.resize(); this.cy.fit(undefined, 30); }
  },
};
function consoleCell(v) {
  if (v && typeof v === "object" && v._kind === "node") return `${typeDot(v.node_type)} <span class="link" data-explore="${esc(v.name)}">${esc(v.name)}</span>`;
  if (v && typeof v === "object" && v._kind === "rel") return `<code>${esc(v.type)}</code>`;
  if (v && typeof v === "object" && v._kind === "path") return v.nodes.map((n) => esc(n.name)).join(' <span class="faint">→</span> ');
  if (Array.isArray(v)) return v.map(consoleCell).join('<span class="faint"> · </span>');
  return typeof v === "object" && v !== null ? esc(JSON.stringify(v)) : fmt(v);
}
VIEWS.console = () => Console.init();
$("#cy-run").addEventListener("click", () => Console.run());
$("#cy-query").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); Console.run(); } });
$("#cy-examples").addEventListener("change", (e) => { if (e.target.value !== "") { $("#cy-query").value = CY_EXAMPLES[+e.target.value][1]; Console.run(); } });
$$("#view-console .tabs button").forEach((b) => b.addEventListener("click", () => Console.tab(b.dataset.tab)));

// ================================================================== điều hướng chung bằng data-*
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-explore],[data-open],[data-expand],[data-trace],[data-trace-node],[data-run]");
  if (!t) return;
  if (t.dataset.explore) exploreByName(t.dataset.explore);
  else if (t.dataset.open) { if (state.view !== "explore") go("explore"); Explore.open(t.dataset.open); }
  else if (t.dataset.expand) Explore.expand(t.dataset.expand);
  else if (t.dataset.trace) runTrace(t.dataset.trace);
  else if (t.dataset.traceNode) { go("trace"); runTrace(t.dataset.traceNode); }
  else if (t.dataset.run) { if (state.view !== "runs") go("runs"); setTimeout(() => showRun(t.dataset.run), 50); }
});

// ================================================================== khởi động
api("/api/me").then(showApp).catch(() => showLogin());
