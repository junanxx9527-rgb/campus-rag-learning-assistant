// API 客户端：封装 fetch、令牌管理与错误处理。
const TOKEN_KEY = "campus_token";

export function getToken() { return localStorage.getItem(TOKEN_KEY) || ""; }
export function setToken(t) { localStorage.setItem(TOKEN_KEY, t); }
export function clearToken() { localStorage.removeItem(TOKEN_KEY); }

async function request(method, path, body, isForm = false) {
  const headers = {};
  const token = getToken();
  if (token) headers["Authorization"] = "Bearer " + token;
  let payload;
  if (isForm) {
    payload = body; // FormData
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const resp = await fetch(path, { method, headers, body: payload });
  let data = null;
  const text = await resp.text();
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!resp.ok) {
    const detail = (data && data.detail) ?? resp.statusText ?? "请求失败";
    let msg;
    if (typeof detail === "string") msg = detail;
    else if (Array.isArray(detail)) msg = detail.map((d) => d?.msg || "输入有误").join("；");  // 422 校验错误
    else msg = "请求失败";
    const err = new Error(msg);
    err.status = resp.status;
    throw err;
  }
  return data;
}

// 拼接 ?course_id=，仅在传入有效课程时附加
const cq = (courseId) => (courseId ? `?course_id=${encodeURIComponent(courseId)}` : "");

export const api = {
  get: (p) => request("GET", p),
  post: (p, b) => request("POST", p, b),
  del: (p) => request("DELETE", p),
  upload: (p, formData) => request("POST", p, formData, true),

  // 鉴权
  login: (username, password) => request("POST", "/api/auth/login", { username, password }),
  register: (b) => request("POST", "/api/auth/register", b),
  me: () => request("GET", "/api/auth/me"),
  logout: () => request("POST", "/api/auth/logout", {}),

  // 系统 / 课程
  system: () => request("GET", "/api/system"),
  courses: () => request("GET", "/api/courses"),
  knowledgePoints: (courseId) => request("GET", "/api/knowledge-points" + cq(courseId)),

  // 资料
  documents: (courseId) => request("GET", "/api/documents" + cq(courseId)),
  deleteDocument: (id) => request("DELETE", `/api/documents/${id}`),

  // 问答
  ask: (question, courseId) => request("POST", "/api/qa/ask", { question, course_id: courseId }),
  qaHistory: (courseId) => request("GET", "/api/qa/history" + cq(courseId)),

  // 错题
  addMistake: (b) => request("POST", "/api/mistakes", b),
  mistakes: (courseId) => request("GET", "/api/mistakes" + cq(courseId)),
  setMistakeStatus: (id, status) => request("PATCH", `/api/mistakes/${id}/status`, { status }),
  report: (courseId) => request("GET", "/api/mistakes/report" + cq(courseId)),

  // 分析
  dashboard: (courseId) => request("GET", "/api/analytics/dashboard" + cq(courseId)),
  heartbeat: (seconds, courseId) => request("POST", "/api/analytics/heartbeat", { seconds, course_id: courseId }),
};
