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
    const detail = (data && data.detail) || resp.statusText || "请求失败";
    const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    err.status = resp.status;
    throw err;
  }
  return data;
}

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
  knowledgePoints: () => request("GET", "/api/knowledge-points"),

  // 资料
  documents: () => request("GET", "/api/documents"),
  deleteDocument: (id) => request("DELETE", `/api/documents/${id}`),

  // 问答
  ask: (question) => request("POST", "/api/qa/ask", { question }),
  qaHistory: () => request("GET", "/api/qa/history"),

  // 错题
  addMistake: (b) => request("POST", "/api/mistakes", b),
  mistakes: () => request("GET", "/api/mistakes"),
  report: () => request("GET", "/api/mistakes/report"),

  // 分析
  dashboard: () => request("GET", "/api/analytics/dashboard"),
};
