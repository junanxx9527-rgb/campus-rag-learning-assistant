// 校园智能学习辅助平台 —— 前端主程序（原生 ES Module，无需构建）。
import { api, getToken, setToken, clearToken } from "./api.js";
import { lineChart, donut, paletteColor } from "./charts.js";

const app = document.getElementById("app");
const state = { user: null, system: null, courses: [], courseId: null, view: "dashboard" };
let chatMessages = []; // 会话内问答消息
let mistakeCache = []; // 当前课程错题列表（用于本地按状态过滤）
let mistakeFilter = "all"; // all | pending | mastered

// 当前选中课程的名称（用于界面展示）
const currentCourseName = () => state.courses.find((c) => c.id === state.courseId)?.name || "课程";

// ----------------------------------------------------------------- 真实学习时长追踪
// 每 60s 上报一次，仅在「页面可见 且 用户近 5 分钟内有交互」时计入，避免挂机刷时长。
const STUDY = { interval: 60, idleMs: 5 * 60 * 1000, lastActive: Date.now(), timer: null };
["click", "keydown", "scroll", "mousemove", "touchstart"].forEach((ev) =>
  document.addEventListener(ev, () => (STUDY.lastActive = Date.now()), { passive: true })
);
function startStudyTracker() {
  if (STUDY.timer) return;
  STUDY.timer = setInterval(() => {
    if (!state.user) return;
    if (document.visibilityState !== "visible") return;
    if (Date.now() - STUDY.lastActive > STUDY.idleMs) return;
    api.heartbeat(STUDY.interval, state.courseId).catch(() => {});
  }, STUDY.interval * 1000);
}
function stopStudyTracker() {
  if (STUDY.timer) { clearInterval(STUDY.timer); STUDY.timer = null; }
}

// ----------------------------------------------------------------- 工具
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

function toast(msg, isErr = false) {
  let t = $(".toast");
  if (!t) { t = document.createElement("div"); t.className = "toast"; document.body.appendChild(t); }
  t.textContent = msg;
  t.className = "toast show" + (isErr ? " err" : "");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => (t.className = "toast"), 2600);
}

const initials = (name) => (name || "?").trim().slice(0, 1).toUpperCase();
const fileExt = (name) => (name.includes(".") ? name.split(".").pop().toUpperCase() : "?");
const fmtSize = (b) => (b < 1024 ? b + " B" : b < 1048576 ? (b / 1024).toFixed(0) + " KB" : (b / 1048576).toFixed(1) + " MB");

// ----------------------------------------------------------------- 引导
async function mount() {
  if (getToken()) {
    try {
      state.user = await api.me();
      try { state.system = await api.system(); } catch {}
      await loadCourses();
      return renderApp("dashboard");
    } catch { clearToken(); }
  }
  renderAuth();
}

// ================================================================= 登录 / 注册
function renderAuth(mode = "login") {
  app.innerHTML = `
  <div class="auth-wrap">
    <div class="auth-hero">
      <div class="brand-tag"><span class="logo">📚</span> 校园智能学习辅助平台</div>
      <div>
        <h1>大模型 · RAG 知识增强<br/>让课程学习更高效</h1>
        <p class="lead">面向高校课程场景，融合检索增强生成与引用溯源，提供可信、可追溯的智能学习辅助。</p>
        <div class="auth-features">
          <div class="auth-feature"><span class="ic">💬</span><div><b>课程资料 RAG 问答</b><span>基于本地知识库语义检索，回答更贴合教学</span></div></div>
          <div class="auth-feature"><span class="ic">🔖</span><div><b>引用溯源</b><span>每条答案附来源文档、章节与原文摘录，可核查</span></div></div>
          <div class="auth-feature"><span class="ic">🎯</span><div><b>错题薄弱点诊断</b><span>自动归类错误类型并映射知识点，生成复习建议</span></div></div>
        </div>
      </div>
      <div class="faint" style="color:rgba(255,255,255,.7)">湖南工商大学 · 大学生创新训练项目</div>
    </div>
    <div class="auth-panel"><div class="auth-card" id="authCard"></div></div>
  </div>`;
  renderAuthCard(mode);
}

function renderAuthCard(mode) {
  const card = $("#authCard");
  if (mode === "login") {
    card.innerHTML = `
      <h2>欢迎回来 👋</h2>
      <p class="sub">登录以继续你的课程学习</p>
      <div class="err-msg" id="err"></div>
      <label class="field"><span>用户名</span><input class="input" id="username" placeholder="请输入用户名" value="student"/></label>
      <label class="field"><span>密码</span><input class="input" id="password" type="password" placeholder="请输入密码" value="123456"/></label>
      <button class="btn" id="submit" style="width:100%;justify-content:center">登录</button>
      <div class="auth-switch">还没有账号？<button id="toReg">注册新账号</button></div>
      <div class="demo-hint">演示账号：学生 <code>student / 123456</code> · 教师 <code>teacher / 123456</code></div>`;
    $("#toReg").onclick = () => renderAuthCard("register");
    const submit = () => doLogin();
    $("#submit").onclick = submit;
    $("#password").onkeydown = (e) => e.key === "Enter" && submit();
  } else {
    card.innerHTML = `
      <h2>创建账号 ✨</h2>
      <p class="sub">注册后即可使用智能学习助手</p>
      <div class="err-msg" id="err"></div>
      <label class="field"><span>用户名（≥3位）</span><input class="input" id="username" placeholder="设置用户名"/></label>
      <label class="field"><span>昵称</span><input class="input" id="display" placeholder="你的称呼（可选）"/></label>
      <label class="field"><span>密码（≥6位）</span><input class="input" id="password" type="password" placeholder="设置密码"/></label>
      <label class="field"><span>身份</span>
        <select class="input" id="role"><option value="student">学生</option><option value="teacher">教师</option></select></label>
      <button class="btn" id="submit" style="width:100%;justify-content:center">注册并登录</button>
      <div class="auth-switch">已有账号？<button id="toLogin">返回登录</button></div>`;
    $("#toLogin").onclick = () => renderAuthCard("login");
    $("#submit").onclick = () => doRegister();
  }
}

async function doLogin() {
  const btn = $("#submit"), err = $("#err");
  err.textContent = "";
  const u = $("#username").value.trim(), p = $("#password").value;
  if (!u || !p) { err.textContent = "请输入用户名和密码"; return; }
  btn.disabled = true; btn.innerHTML = `<span class="spinner"></span> 登录中…`;
  try {
    const res = await api.login(u, p);
    setToken(res.token); state.user = res.user;
    try { state.system = await api.system(); } catch {}
    await loadCourses();
    renderApp("dashboard");
  } catch (e) {
    err.textContent = e.message || "登录失败";
    btn.disabled = false; btn.textContent = "登录";
  }
}

async function doRegister() {
  const btn = $("#submit"), err = $("#err");
  err.textContent = "";
  const body = {
    username: $("#username").value.trim(),
    password: $("#password").value,
    display_name: $("#display").value.trim(),
    role: $("#role").value,
  };
  btn.disabled = true; btn.innerHTML = `<span class="spinner"></span> 提交中…`;
  try {
    const res = await api.register(body);
    setToken(res.token); state.user = res.user;
    try { state.system = await api.system(); } catch {}
    await loadCourses();
    renderApp("dashboard");
  } catch (e) {
    err.textContent = e.message || "注册失败";
    btn.disabled = false; btn.textContent = "注册并登录";
  }
}

// ================================================================= 应用骨架
const NAV = [
  { key: "dashboard", icon: "📊", label: "学习概览", title: "学习概览", crumb: "数据看板 · 学习画像" },
  { key: "qa", icon: "💬", label: "智能问答", title: "课程智能问答", crumb: "RAG 检索增强 · 引用溯源" },
  { key: "documents", icon: "📁", label: "课程资料", title: "课程资料管理", crumb: "知识库构建 · 向量化入库" },
  { key: "mistakes", icon: "🎯", label: "错题诊断", title: "错题薄弱点诊断", crumb: "错误归类 · 知识点映射" },
];

// 加载课程列表并选定当前课程（保留已选课程，否则取第一门）
async function loadCourses() {
  try {
    state.courses = await api.courses();
  } catch { state.courses = []; }
  if (!state.courses.some((c) => c.id === state.courseId)) {
    state.courseId = state.courses[0]?.id ?? null;
  }
}

// 课程选择器（多课程时才显示；单课程时仅作当前课程标识）
function courseSelector() {
  if (!state.courses.length) return "";
  const opts = state.courses
    .map((c) => `<option value="${c.id}" ${c.id === state.courseId ? "selected" : ""}>${esc(c.name)}</option>`)
    .join("");
  return `<label class="course-pick"><span class="ic">📚</span><select id="courseSel">${opts}</select></label>`;
}

// 切换课程：刷新系统统计与问答会话，重渲染当前视图
async function changeCourse(id) {
  const cid = Number(id);
  if (cid === state.courseId) return;
  state.courseId = cid;
  chatMessages = [];                       // 问答会话按课程隔离，切换后重新加载
  try { state.system = await api.system(); } catch {}
  navigate(state.view);
}

function renderApp(view) {
  const u = state.user;
  STUDY.lastActive = Date.now();
  startStudyTracker();
  const modeBadge = systemBadge();
  app.innerHTML = `
  <div class="shell">
    <aside class="sidebar">
      <div class="brand"><span class="logo">📚</span><div><b>智学辅助平台</b><br/><span>大模型 + RAG</span></div></div>
      <nav id="nav">${NAV.map((n) => `
        <button class="nav-item" data-view="${n.key}"><span class="ic">${n.icon}</span>${n.label}</button>`).join("")}
      </nav>
      <div class="side-foot">
        <div class="nav-sep"></div>
        <div class="user-chip">
          <div class="avatar">${initials(u.display_name)}</div>
          <div class="grow"><b>${esc(u.display_name)}</b><span>${u.role === "teacher" ? "教师" : "学生"} · @${esc(u.username)}</span></div>
          <button class="nav-item" id="logout" title="退出登录" style="width:auto;padding:8px">⎋</button>
        </div>
      </div>
    </aside>
    <main class="main">
      <header class="topbar">
        <div><div class="crumb" id="crumb"></div><h1 id="pageTitle"></h1></div>
        <div class="row">${courseSelector()}${modeBadge}</div>
      </header>
      <div class="content" id="content"></div>
    </main>
  </div>`;

  $("#logout").onclick = async () => { stopStudyTracker(); try { await api.logout(); } catch {} clearToken(); state.user = null; renderAuth(); };
  $$("#nav .nav-item").forEach((b) => (b.onclick = () => navigate(b.dataset.view)));
  const courseSel = $("#courseSel");
  if (courseSel) courseSel.onchange = () => changeCourse(courseSel.value);
  navigate(view);
}

function systemBadge() {
  const m = state.system?.mode;
  if (!m) return "";
  const llm = m.llm === "online"
    ? `<span class="badge online dot">大模型在线 · ${esc(m.llm_model)}</span>`
    : `<span class="badge offline dot">离线模式 · 内置生成</span>`;
  const vs = state.system?.vector_store;
  const vsBadge = vs ? `<span class="badge primary">向量库 ${vs.total_vectors} 片段</span>` : "";
  return llm + vsBadge;
}

function navigate(view) {
  const meta = NAV.find((n) => n.key === view) || NAV[0];
  state.view = meta.key;
  $$("#nav .nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  $("#pageTitle").textContent = meta.title;
  $("#crumb").textContent = meta.crumb;
  const c = $("#content");
  c.className = "content page-enter";
  ({ dashboard: viewDashboard, qa: viewQA, documents: viewDocuments, mistakes: viewMistakes }[view] || viewDashboard)(c);
}

function loading(c, text = "加载中…") {
  c.innerHTML = `<div class="center" style="padding:80px"><span class="spinner dark"></span><span class="muted" style="margin-left:12px">${text}</span></div>`;
}

// ================================================================= 概览
async function viewDashboard(c) {
  loading(c);
  let d;
  try { d = await api.dashboard(state.courseId); } catch (e) { return errorBox(c, e); }
  const o = d.overview;
  const stat = (k, v, unit, ic, bg) =>
    `<div class="card stat"><div class="ic" style="background:${bg}">${ic}</div><div class="k">${k}</div><div class="v mono">${v}<small>${unit || ""}</small></div></div>`;

  const masteryRows = d.knowledge_mastery.map((m) => {
    const cls = m.mastery >= 75 ? "" : m.mastery >= 50 ? "warn" : "bad";
    return `<div class="bar-row"><span class="muted" title="${esc(m.knowledge_point)}" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(m.knowledge_point)}</span>
      <div class="bar-track"><div class="bar-fill ${cls}" style="width:${m.mastery}%"></div></div>
      <span class="mono faint" style="text-align:right">${m.mastery}</span></div>`;
  }).join("");

  const dist = d.mistake_distribution;
  const distLegend = dist.map((it, i) =>
    `<span><i style="background:${paletteColor(i)}"></i>${esc(it.error_type)} · ${it.count}</span>`).join("");

  c.innerHTML = `
    <div class="stat-grid">
      ${stat("知识库资料", o.documents, "份", "📁", "var(--primary-soft)")}
      ${stat("知识片段", o.chunks, "块", "🧩", "var(--accent-soft)")}
      ${stat("累计提问", o.questions, "次", "💬", "var(--primary-soft)")}
      ${stat("错题记录", o.mistakes, "道", "🎯", "var(--rose-soft)")}
      ${stat("学习时长", o.study_minutes, "分钟", "⏱️", "var(--amber-soft)")}
    </div>

    <div class="grid-2" style="margin-top:18px">
      <div class="card card-pad">
        <div class="chart-head"><div class="section-title">学习时长趋势</div><span class="badge">近 14 天</span></div>
        ${d.study_trend.some((p) => p.minutes > 0) ? lineChart(d.study_trend) : emptyState("暂无学习记录", "开始提问或录入错题后这里会显示趋势")}
      </div>
      <div class="card card-pad">
        <div class="chart-head"><div class="section-title">错题类型分布</div></div>
        ${dist.length ? `<div class="center" style="flex-direction:column">${donut(dist.map((it) => ({ label: it.error_type, value: it.count })))}<div class="legend center" style="justify-content:center">${distLegend}</div></div>`
          : emptyState("暂无错题", "前往「错题诊断」录入错题")}
      </div>
    </div>

    <div class="grid-2" style="margin-top:18px">
      <div class="card card-pad">
        <div class="chart-head"><div class="section-title">知识点掌握度</div><span class="faint" style="font-size:12px">基于错题与提问估算</span></div>
        <div class="bars">${masteryRows}</div>
        <div class="legend"><span><i style="background:var(--primary)"></i>掌握良好</span><span><i style="background:var(--amber)"></i>需巩固</span><span><i style="background:var(--rose)"></i>薄弱</span></div>
      </div>
      <div class="card card-pad" id="weakBox"><div class="center" style="padding:30px"><span class="spinner dark"></span></div></div>
    </div>`;

  // 薄弱点摘要
  try {
    const rep = await api.report(state.courseId);
    const wp = rep.weak_points.slice(0, 4).map((w) => `
      <div class="between" style="padding:10px 0;border-bottom:1px solid var(--line)">
        <div><b>${esc(w.knowledge_point)}</b>
          <div class="faint" style="font-size:12px">${Object.entries(w.by_type).map(([t, n]) => `${esc(t)}×${n}`).join(" · ")}</div></div>
        <span class="badge rose">${w.total} 次</span></div>`).join("");
    $("#weakBox").innerHTML = `
      <div class="chart-head"><div class="section-title">薄弱点诊断摘要</div></div>
      <p class="muted" style="font-size:13.5px;margin-bottom:8px">${esc(rep.summary)}</p>
      ${rep.total_mistakes ? wp : emptyState("暂无薄弱点", "录入错题后自动生成诊断")}`;
  } catch { $("#weakBox").innerHTML = emptyState("无法加载诊断", ""); }
}

// ================================================================= 智能问答
const SUGGESTIONS = ["range(1,5) 包含 5 吗？循环边界怎么算？", "列表赋值 b=a 后改 b 为什么 a 也变了？", "函数为什么返回 None？", "0.1+0.2 为什么不等于 0.3？"];

async function viewQA(c) {
  c.innerHTML = `
    <div class="qa-layout">
      <div class="chat-scroll" id="chat"></div>
      <div>
        <div class="suggest" id="suggest">${SUGGESTIONS.map((s) => `<button class="chip">${esc(s)}</button>`).join("")}</div>
        <div class="composer">
          <textarea class="input" id="q" placeholder="向课程知识库提问，例如：什么是切片？为什么会死循环？"></textarea>
          <button class="btn" id="send" style="height:50px">发送 ➤</button>
        </div>
      </div>
    </div>`;
  const chat = $("#chat");

  if (chatMessages.length === 0) {
    try {
      const h = await api.qaHistory(state.courseId);
      h.reverse().forEach((item) => {
        chatMessages.push({ role: "user", text: item.question });
        chatMessages.push({ role: "bot", text: item.answer, citations: item.citations, mode: item.mode });
      });
    } catch {}
  }
  renderChat(chat);

  $$("#suggest .chip").forEach((b) => (b.onclick = () => { $("#q").value = b.textContent; $("#q").focus(); }));
  $("#send").onclick = sendQuestion;
  $("#q").onkeydown = (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) sendQuestion(); };
}

function renderChat(chat) {
  if (chatMessages.length === 0) {
    chat.innerHTML = `<div class="empty" style="margin:auto"><span class="big">💬</span>向课程知识库提出你的第一个问题<br/><span class="faint">回答将附带「参考来源」，可点开核对原文</span></div>`;
    return;
  }
  chat.innerHTML = chatMessages.map((m) => renderMsg(m)).join("");
  chat.scrollTop = chat.scrollHeight;
}

function renderMsg(m) {
  if (m.role === "user")
    return `<div class="msg user"><div class="who">我</div><div class="bubble">${esc(m.text)}</div></div>`;
  if (m.typing)
    return `<div class="msg bot"><div class="who">AI</div><div class="bubble"><span class="typing"><i></i><i></i><i></i></span></div></div>`;
  const modeTag = m.mode === "online" ? `<span class="badge online" style="margin-left:8px">在线生成</span>` : `<span class="badge offline" style="margin-left:8px">离线生成</span>`;
  const cites = (m.citations || []).map((ci) => `
    <div class="cite">
      <div class="meta"><span class="src">📄 ${esc(ci.source)}</span><span class="sec">${esc(ci.section)}</span><span class="sc mono">相似度 ${(ci.score * 100).toFixed(0)}%</span></div>
      <div class="ex">${esc(ci.excerpt)}</div>
    </div>`).join("");
  return `<div class="msg bot"><div class="who">AI</div><div class="grow">
    <div class="bubble">${esc(m.text)}</div>
    ${cites ? `<div class="cite-wrap"><div class="cite-title">🔖 参考来源（共 ${m.citations.length} 条）${modeTag}</div>${cites}</div>` : ""}
  </div></div>`;
}

async function sendQuestion() {
  const ta = $("#q"), q = ta.value.trim();
  if (!q) return;
  ta.value = "";
  chatMessages.push({ role: "user", text: q });
  chatMessages.push({ role: "bot", typing: true });
  const chat = $("#chat"); renderChat(chat);
  $("#send").disabled = true;
  try {
    const res = await api.ask(q, state.courseId);
    chatMessages.pop();
    chatMessages.push({ role: "bot", text: res.answer, citations: res.citations, mode: res.mode });
  } catch (e) {
    chatMessages.pop();
    chatMessages.push({ role: "bot", text: "出错了：" + (e.message || "请求失败"), citations: [] });
  } finally {
    $("#send").disabled = false;
    renderChat($("#chat"));
  }
}

// ================================================================= 课程资料
async function viewDocuments(c) {
  loading(c);
  let docs, kps;
  try { [docs, kps] = await Promise.all([api.documents(state.courseId), api.knowledgePoints(state.courseId)]); }
  catch (e) { return errorBox(c, e); }

  const isTeacher = state.user?.role === "teacher";

  const rows = docs.length ? docs.map((d) => `
    <div class="doc-row">
      <div class="doc-name"><span class="ft">${fileExt(d.filename)}</span><span class="nm" title="${esc(d.filename)}">${esc(d.filename)}</span></div>
      <span class="badge primary">${d.num_chunks} 块</span>
      <span class="faint mono" style="font-size:12.5px">${fmtSize(d.size)} · ${esc((d.created_at || "").slice(0, 10))}</span>
      ${isTeacher ? `<button class="btn ghost sm" data-del="${d.id}">删除</button>` : ""}
    </div>`).join("") : emptyState("知识库为空", isTeacher ? "上传课程资料以构建知识库" : "请联系教师上传课程资料");

  const uploadCard = isTeacher ? `
        <div class="card card-pad" style="margin-bottom:18px">
          <div class="section-title" style="margin-bottom:14px">上传课程资料</div>
          <div class="dropzone" id="drop"><div class="big">⬆️</div><div style="margin-top:8px">点击选择 或 拖拽文件到此</div>
            <div class="faint" style="font-size:12.5px;margin-top:4px">支持 PDF / TXT / Markdown（PPTX、DOCX 需安装可选依赖）· 单文件 ≤ ${state.system?.max_upload_mb ?? 20} MB</div></div>
          <input type="file" id="file" class="hidden" accept=".pdf,.txt,.md,.markdown,.pptx,.docx"/>
          <div id="upStatus" class="muted" style="font-size:13px;margin-top:12px"></div>
        </div>` : `
        <div class="card card-pad" style="margin-bottom:18px">
          <div class="section-title" style="margin-bottom:8px">课程资料</div>
          <p class="faint" style="font-size:13px">课程资料由教师统一上传与管理；你可在「智能问答」中基于知识库提问。</p>
        </div>`;

  c.innerHTML = `
    <div class="grid-2" style="align-items:start">
      <div>
        ${uploadCard}
        <div class="card">
          <div class="between card-pad" style="padding-bottom:12px"><div class="section-title">知识库文档（${docs.length}）</div></div>
          <div>${rows}</div>
        </div>
      </div>
      <div class="card card-pad">
        <div class="section-title" style="margin-bottom:6px">课程知识点体系</div>
        <p class="faint" style="font-size:12.5px;margin-bottom:14px">《${esc(currentCourseName())}》· 共 ${kps.length} 个知识点，用于错题映射与薄弱点诊断</p>
        <div class="kp-cloud">${kps.map((k) => `<span class="kp-tag" title="${esc(k.description)}">${esc(k.name)}</span>`).join("")}</div>
      </div>
    </div>`;

  $$("[data-del]").forEach((b) => (b.onclick = () => deleteDoc(b.dataset.del)));
  const fileInput = $("#file"), drop = $("#drop");
  if (isTeacher && drop && fileInput) {
    drop.onclick = () => fileInput.click();
    fileInput.onchange = () => fileInput.files[0] && uploadFile(fileInput.files[0]);
    ["dragover", "dragenter"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
    ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
    drop.addEventListener("drop", (e) => e.dataTransfer.files[0] && uploadFile(e.dataTransfer.files[0]));
  }
}

async function uploadFile(file) {
  const status = $("#upStatus");
  status.innerHTML = `<span class="spinner dark"></span> 正在解析、分块并向量化入库：${esc(file.name)} …`;
  const fd = new FormData();
  fd.append("file", file);
  if (state.courseId) fd.append("course_id", state.courseId);
  try {
    const res = await api.upload("/api/documents/upload", fd);
    toast(`已入库：${file.name}（${res.num_chunks} 个文本块）`);
    try { state.system = await api.system(); } catch {}
    viewDocuments($("#content"));
  } catch (e) {
    status.innerHTML = "";
    toast(e.message || "上传失败", true);
  }
}

async function deleteDoc(id) {
  if (!confirm("确定删除该文档？其向量与文本块将一并移除。")) return;
  try {
    await api.deleteDocument(id);
    toast("已删除");
    try { state.system = await api.system(); } catch {}
    viewDocuments($("#content"));
  } catch (e) { toast(e.message || "删除失败", true); }
}

// ================================================================= 错题诊断
async function viewMistakes(c) {
  loading(c);
  let list, report;
  try { [list, report] = await Promise.all([api.mistakes(state.courseId), api.report(state.courseId)]); }
  catch (e) { return errorBox(c, e); }

  c.innerHTML = `
    <div class="grid-2" style="align-items:start">
      <div class="card card-pad">
        <div class="section-title" style="margin-bottom:14px">录入错题</div>
        <label class="field"><span>错题内容 / 题目描述 *</span><textarea class="input" id="mContent" placeholder="粘贴题目或描述你做错的地方，例如：range(1,5) 我以为包含 5 …"></textarea></label>
        <label class="field"><span>我的答案（可选）</span><input class="input" id="mMine" placeholder="你当时的答案"/></label>
        <label class="field"><span>正确答案 / 订正（可选）</span><input class="input" id="mCorrect" placeholder="正确答案或老师订正"/></label>
        <button class="btn" id="mSubmit" style="width:100%;justify-content:center">🎯 诊断并归类</button>
        <div id="mResult" style="margin-top:16px"></div>
      </div>
      <div class="card card-pad" id="reportBox"></div>
    </div>

    <div class="card" style="margin-top:18px">
      <div class="card-pad between" style="padding-bottom:12px">
        <div class="section-title">错题记录（${list.length}）</div>
        <div class="seg" id="mFilter">
          <button class="seg-btn" data-f="all">全部</button>
          <button class="seg-btn" data-f="pending">待复习</button>
          <button class="seg-btn" data-f="mastered">已掌握</button>
        </div>
      </div>
      <div class="card-pad" style="padding-top:0" id="mList"></div>
    </div>`;

  mistakeCache = list;
  renderReport(report);
  renderMistakeList();
  $("#mSubmit").onclick = submitMistake;
  $$("#mFilter .seg-btn").forEach((b) => (b.onclick = () => { mistakeFilter = b.dataset.f; renderMistakeList(); }));
}

function renderReport(report) {
  const box = $("#reportBox");
  if (!box) return;
  const masteredChip = report.mastered_count
    ? `<span class="badge online dot" style="margin-left:8px">已掌握 ${report.mastered_count}</span>` : "";
  if (!report.total_mistakes) {
    box.innerHTML = `<div class="between" style="margin-bottom:10px"><div class="section-title">薄弱点诊断报告</div>${masteredChip}</div>
      ${report.mastered_count ? `<p class="reason" style="background:var(--accent-soft);color:#0a857a">${esc(report.summary)}</p>` : emptyState("暂无待复习薄弱点", "录入错题后自动生成诊断报告")}`;
    return;
  }
  const items = report.weak_points.map((w, i) => {
    const snips = (w.review_snippets || []).map((s) => `<div class="cite" style="margin-top:8px"><div class="meta"><span class="src">📄 ${esc(s.source)}</span><span class="sec">${esc(s.section)}</span></div><div class="ex">${esc(s.excerpt)}</div></div>`).join("");
    return `<div style="padding:12px 0;border-bottom:1px solid var(--line)">
      <div class="between"><div><span class="badge ${i === 0 ? "rose" : "primary"}">#${i + 1}</span> <b>${esc(w.knowledge_point)}</b></div><span class="badge rose">${w.total} 次错误</span></div>
      <div class="faint" style="font-size:12.5px;margin:6px 0">${Object.entries(w.by_type).map(([t, n]) => `${esc(t)} ×${n}`).join(" · ")}</div>
      ${snips}</div>`;
  }).join("");
  box.innerHTML = `<div class="between" style="margin-bottom:8px"><div class="section-title">薄弱点诊断报告</div>${masteredChip}</div>
    <p class="reason" style="background:var(--primary-soft);color:var(--primary-deep)">${esc(report.summary)}</p>${items}`;
}

function renderMistakeList() {
  const box = $("#mList");
  if (!box) return;
  $$("#mFilter .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.f === mistakeFilter));
  const list = mistakeCache.filter((m) => mistakeFilter === "all" || (m.review_status || "pending") === mistakeFilter);
  if (!mistakeCache.length) { box.innerHTML = emptyState("还没有错题记录", "在左侧录入你的第一道错题"); return; }
  if (!list.length) { box.innerHTML = emptyState(mistakeFilter === "mastered" ? "还没有已掌握的错题" : "没有待复习的错题", "切换上方筛选查看其它错题"); return; }
  box.innerHTML = list.map((m) => mistakeCard(m)).join("");
  $$("[data-toggle]").forEach((b) => (b.onclick = () => toggleMistakeStatus(Number(b.dataset.toggle), b.dataset.to)));
}

function mistakeCard(m) {
  const snips = (m.review_snippets || []).slice(0, 2).map((s) =>
    `<div class="cite"><div class="meta"><span class="src">📄 ${esc(s.source)}</span><span class="sec">${esc(s.section)}</span></div><div class="ex">${esc(s.excerpt)}</div></div>`).join("");
  const mastered = (m.review_status || "pending") === "mastered";
  const statusBadge = mastered
    ? `<span class="badge online dot">已掌握</span>`
    : `<span class="badge offline dot">待复习</span>`;
  const toggleBtn = mastered
    ? `<button class="btn ghost sm" data-toggle="${m.id}" data-to="pending">↩ 重新待复习</button>`
    : `<button class="btn sm" data-toggle="${m.id}" data-to="mastered">✓ 标记已掌握</button>`;
  return `<div class="mistake-card${mastered ? " mastered" : ""}">
    <div class="between" style="align-items:flex-start;gap:10px">
      <div class="q" style="flex:1">${esc(m.content)}</div>
      ${statusBadge}
    </div>
    <div class="diag-grid">
      <div class="diag-pill"><span class="lab">错误类型</span><span class="val">${esc(m.error_type)}</span></div>
      <div class="diag-pill"><span class="lab">对应知识点</span><span class="val" style="color:var(--primary-deep)">${esc(m.knowledge_point || "未分类")}</span></div>
    </div>
    ${m.error_type_reason ? `<div class="reason">${esc(m.error_type_reason)}</div>` : ""}
    ${snips ? `<div class="cite-title" style="font-size:12px;color:var(--amber);font-weight:700;margin-bottom:8px">📚 推荐复习片段</div>${snips}` : ""}
    <div class="between" style="margin-top:10px">${mastered ? `<span class="faint" style="font-size:12px">已于 ${esc((m.reviewed_at || "").slice(0, 10))} 掌握</span>` : `<span></span>`}${toggleBtn}</div>
  </div>`;
}

async function toggleMistakeStatus(id, to) {
  try {
    await api.setMistakeStatus(id, to);
    const m = mistakeCache.find((x) => x.id === id);
    if (m) { m.review_status = to; m.reviewed_at = to === "mastered" ? new Date().toISOString() : null; }
    toast(to === "mastered" ? "已标记掌握，掌握度将随之回升" : "已移回待复习");
    renderMistakeList();
    try { renderReport(await api.report(state.courseId)); } catch {}
  } catch (e) { toast(e.message || "操作失败", true); }
}

async function submitMistake() {
  const btn = $("#mSubmit");
  const content = $("#mContent").value.trim();
  if (!content) { toast("请填写错题内容", true); return; }
  btn.disabled = true; btn.innerHTML = `<span class="spinner"></span> 诊断中…`;
  try {
    const res = await api.addMistake({ content, my_answer: $("#mMine").value.trim(), correct_answer: $("#mCorrect").value.trim(), course_id: state.courseId });
    $("#mResult").innerHTML = `<div class="reason" style="background:var(--accent-soft);color:#0a857a">✓ 已归类为「${esc(res.error_type)}」，对应知识点「${esc(res.knowledge_point || "未分类")}」</div>`;
    $("#mContent").value = ""; $("#mMine").value = ""; $("#mCorrect").value = "";
    toast("诊断完成，已加入错题本");
    const [list, report] = await Promise.all([api.mistakes(state.courseId), api.report(state.courseId)]);
    mistakeCache = list;
    renderReport(report); renderMistakeList();
  } catch (e) { toast(e.message || "诊断失败", true); }
  finally { btn.disabled = false; btn.innerHTML = "🎯 诊断并归类"; }
}

// ----------------------------------------------------------------- 辅助
function emptyState(title, sub) {
  return `<div class="empty"><span class="big">📭</span>${esc(title)}${sub ? `<br/><span class="faint">${esc(sub)}</span>` : ""}</div>`;
}
function errorBox(c, e) {
  c.innerHTML = `<div class="card card-pad"><div class="empty"><span class="big">⚠️</span>${esc(e.message || "加载失败")}</div></div>`;
}

mount();
