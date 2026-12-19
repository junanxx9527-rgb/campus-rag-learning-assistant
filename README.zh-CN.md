# 校园智能学习辅助平台

[English](README.md) · **简体中文**

**教学原型 · FastAPI · 中文示例课程**

首次试用可问「列表和字典有什么区别？」，再把引文与第 6 章原文对照。离线模式无需密钥。仅用示例数据试用，接入远程模型前需确认课程材料可外发。

> 基于大模型与 RAG 技术的校园智能学习辅助平台 · 湖南工商大学大学生创新训练项目原型系统

面向高校单课程学习场景（试点课程《Python基础》），实现 **课程资料 RAG 问答 + 引用溯源 + 错题薄弱点诊断** 三项核心功能的 Web 端原型，并提供课程资料管理与学习数据可视化。

## ✨ 核心功能

| 功能 | 说明 | 对应模块 |
| --- | --- | --- |
| 🔍 **课程资料 RAG 问答** | 文档解析 → 分块 → 向量化 → 语义检索 Top-K → 大模型/抽取式生成答案 | `services/qa.py`、`rag/*` |
| 🔖 **引用溯源** | 每条答案附带「参考来源」：来源文档、所属章节与原文摘录，可逐条核查 | `services/qa.py` |
| 🎯 **错题薄弱点诊断** | 错误类型分类（概念混淆型 / 计算失误型 / 逻辑断链型）→ 知识点映射 → 薄弱点报告 + 复习片段 | `services/mistakes.py` |
| 📁 **课程资料管理** | 上传（PDF/TXT/MD，可选 PPTX/DOCX）、解析入库、删除；课程知识点体系展示 | `services/ingest.py` |
| 📊 **学习数据可视化** | 学习时长趋势、知识点掌握度、错题类型分布、薄弱点摘要 | `services/analytics.py` |
| 👤 **用户登录** | Token 会话鉴权，区分学生 / 教师角色 | `routers/auth.py` |

## 🧱 技术架构

**前后端分离**：后端提供 REST API（`/api/*`），前端为零构建的原生 ES Module 单页应用。

```
浏览器 SPA  ──HTTP/JSON──▶  FastAPI 后端
                              ├─ SQLite        结构化数据（用户/文档/文本块/错题/日志）
                              ├─ numpy 向量库   语义向量（余弦相似度，含磁盘持久化）
                              ├─ 可插拔 Embedding（本地哈希 / OpenAI 兼容 API）
                              └─ 可插拔 LLM     （离线抽取式 / OpenAI 兼容 API）
```

**为什么这样选型**：运行环境为 Python 3.14 + Windows，torch / faiss / sentence-transformers 的预编译包尚不稳定。因此采用 **numpy 余弦相似度向量库**（替代 FAISS，对原型规模足够），并将 Embedding 与大模型设计为 **可插拔 + 离线优先**：

- **离线模式（默认，零配置）**：内置「特征哈希 Embedding」+「抽取式答案生成」，**无需任何 API Key**，即可完整演示 RAG 问答、引用溯源与错题诊断闭环。
- **在线模式（可选）**：在 `.env` 中配置任意 OpenAI 兼容服务（DeepSeek / 通义千问 DashScope / 本地 Ollama / vLLM），即获得真实大模型生成与高质量向量检索。

## 📂 目录结构

```
campus-rag-learning-assistant/
├── run.py                  # 一键启动（初始化 + 载入示例 + 启动服务）
├── requirements.txt
├── .env.example            # 配置示例（复制为 .env 后修改）
├── backend/
│   ├── main.py             # FastAPI 入口
│   ├── config.py           # 配置加载
│   ├── database.py         # SQLite 建表 / 默认数据 / 口令 / 会话
│   ├── deps.py             # 鉴权依赖
│   ├── models.py           # Pydantic 模型
│   ├── rag/                # RAG 核心
│   │   ├── chunking.py     #   文档解析 + 章节识别 + 分块
│   │   ├── embeddings.py   #   可插拔 Embedding
│   │   ├── vectorstore.py  #   numpy 余弦向量库
│   │   ├── retriever.py    #   入库 + Top-K 检索
│   │   └── llm.py          #   可插拔大模型生成
│   ├── services/           # 业务：ingest / qa / mistakes / analytics
│   └── routers/            # API：auth / documents / qa / mistakes / analytics
├── frontend/               # 零构建 SPA：index.html + css + js
├── scripts/seed.py         # 示例课程资料 + 示例错题 入库（幂等）
└── data/                   # 运行时数据（sample 示例资料 / uploads / vectors / app.db）
```

## 🚀 快速开始

```bash
# 1. 安装依赖（核心依赖很轻量）
pip install -r requirements.txt

# 2. 启动（首次会自动初始化数据库并载入示例《Python基础》资料）
python run.py

# 3. 浏览器访问
#    http://127.0.0.1:8000
```

**默认演示账号**：

| 角色 | 用户名 | 密码 |
| --- | --- | --- |
| 学生 | `student` | `123456` |
| 教师 | `teacher` | `123456` |

> 也可在登录页点击「注册新账号」自助注册。

## ⚙️ 接入真实大模型（可选）

复制 `.env.example` 为 `.env`，并安装 httpx：`pip install httpx`，然后按需配置：

```ini
# DeepSeek
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-xxxx
LLM_MODEL=deepseek-chat

# 通义千问（DashScope，兼容模式），同时可用其向量模型
EMBED_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBED_API_KEY=sk-xxxx
EMBED_MODEL=text-embedding-v3
```

> 切换 Embedding 后端后维度会变化，系统会自动清空旧向量；删除 `data/app.db` 与 `data/vectors/` 后重新启动即可用新后端重建知识库。

## 🔌 API 一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auth/login` `/register` | 登录 / 注册 |
| GET | `/api/system` | 当前运行模式（在线/离线）与向量库统计 |
| GET | `/api/documents`，POST `/api/documents/upload`，DELETE `/api/documents/{id}` | 资料管理 |
| POST | `/api/qa/ask` | RAG 问答（返回答案 + citations 引用） |
| POST | `/api/mistakes`，GET `/api/mistakes`，GET `/api/mistakes/report` | 错题录入 / 列表 / 薄弱点报告 |
| GET | `/api/analytics/dashboard` | 学习数据看板 |

启动后亦可访问 `http://127.0.0.1:8000/docs` 查看自动生成的交互式 API 文档。

## 📝 说明

- 本项目为创新训练项目的 **原型系统**，聚焦核心闭环验证；示例知识库为《Python基础》课程章节（位于 `data/sample/`）。
- 离线模式的本地 Embedding 为词面级语义近似，检索质量低于真实向量模型；接入在线 Embedding 后效果显著提升。
- 错误类型分类与知识点映射当前以规则 + 语义相似度实现，可在接入大模型后进一步增强（`rag/llm.py` 已预留 `chat()` 接口）。

本仓库未声明标准开源许可证。如需再分发或商用，请先联系维护者。
