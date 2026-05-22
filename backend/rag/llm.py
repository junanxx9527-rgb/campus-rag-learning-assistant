"""可插拔大语言模型生成。

  - 在线模式：配置 LLM_BASE_URL/KEY 时调用 OpenAI 兼容 /chat/completions
    （DeepSeek、通义千问 DashScope、Ollama、vLLM 等）。
  - 离线模式（默认）：内置「抽取式」答案生成 —— 依据问题与检索到的课程片段做
    句子级相关度排序并组织成答案。无需任何 Key，保证 RAG 问答+引用溯源闭环可演示。

注意：无论在线/离线，答案都严格基于传入的检索片段（contexts），从而保证“可溯源”。
"""
from __future__ import annotations

import re
from typing import List, Optional

from ..config import settings
from .embeddings import _tokenize


# --------------------------------------------------------------------------- 离线抽取式
def _split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[。！？；!?;\n])", text)
    return [p.strip() for p in parts if len(p.strip()) >= 4]


def _overlap_score(q_tokens: set, sentence: str) -> float:
    s_tokens = set(_tokenize(sentence))
    if not s_tokens:
        return 0.0
    inter = len(q_tokens & s_tokens)
    if inter == 0:
        return 0.0
    # 偏向召回问题中的词，同时轻度惩罚过长句子
    return inter / (len(q_tokens) ** 0.5 + len(s_tokens) ** 0.5)


def _offline_answer(question: str, contexts: List[dict]) -> str:
    q_tokens = set(_tokenize(question))
    scored: List[tuple[float, str, str]] = []
    for c in contexts:
        for sent in _split_sentences(c.get("text", "")):
            score = _overlap_score(q_tokens, sent)
            if score > 0:
                scored.append((score, sent, c.get("source", "")))
    scored.sort(key=lambda x: -x[0])

    # 去重选取前若干句
    picked: List[str] = []
    seen: set = set()
    for _, sent, _src in scored:
        key = sent[:24]
        if key in seen:
            continue
        seen.add(key)
        picked.append(sent)
        if len(picked) >= 4:
            break

    if not picked:
        # 无明显词面重叠时，回退为最相关片段的开头
        if contexts:
            head = contexts[0]["text"][:180]
            return (
                "（离线模式·抽取式回答）未在课程资料中找到与问题高度匹配的表述，"
                "以下为最相关片段供参考：\n\n" + head + " …\n\n请查看下方「参考来源」核对原文。"
            )
        return "知识库为空或未检索到相关内容，请先上传课程资料。"

    body = "".join(picked)
    return (
        "（离线模式·抽取式回答，基于课程知识库片段整理）\n\n"
        + body
        + "\n\n以上内容依据下方「参考来源」中的课程资料片段，请点击核对原文。"
    )


# --------------------------------------------------------------------------- 在线
_SYSTEM_PROMPT = (
    "你是一个面向高校课程的智能学习助手。请严格依据【参考资料】回答学生问题，"
    "不要编造资料中没有的内容；若资料不足以回答，请明确说明。"
    "回答使用简体中文，条理清晰、贴合教学语境。"
)


def _online_answer(question: str, contexts: List[dict]) -> Optional[str]:
    try:
        import httpx
    except ImportError:
        return None

    ctx_text = "\n\n".join(
        f"[资料{i+1}] 来源：《{c.get('source','')}》 章节：{c.get('section','')}\n{c.get('text','')}"
        for i, c in enumerate(contexts)
    )
    user_prompt = (
        f"【参考资料】\n{ctx_text}\n\n"
        f"【学生问题】{question}\n\n"
        "请基于以上参考资料作答，并在必要处说明依据哪条资料。"
    )
    try:
        resp = httpx.post(
            f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
            json={
                "model": settings.LLM_MODEL,
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.3,
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        print(f"[llm] 在线生成失败，降级离线：{exc}")
        return None


# --------------------------------------------------------------------------- 对外
def generate_answer(question: str, contexts: List[dict]) -> tuple[str, str]:
    """返回 (答案文本, 生成模式 'online'|'offline')。"""
    if settings.llm_online:
        ans = _online_answer(question, contexts)
        if ans:
            return ans, "online"
    return _offline_answer(question, contexts), "offline"


def chat(messages: List[dict]) -> Optional[str]:
    """通用对话接口（在线模式可用，离线返回 None）。供错题分类等可选增强使用。"""
    if not settings.llm_online:
        return None
    try:
        import httpx

        resp = httpx.post(
            f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
            json={"model": settings.LLM_MODEL, "messages": messages, "temperature": 0.2},
            timeout=120.0,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        print(f"[llm] chat 调用失败：{exc}")
        return None
