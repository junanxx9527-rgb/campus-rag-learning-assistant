"""API 请求/响应数据模型（Pydantic）。"""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from .config import settings


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    password: str
    display_name: Optional[str] = None
    role: str = "student"


class UserOut(BaseModel):
    id: int
    username: str
    role: str
    display_name: str


class LoginResponse(BaseModel):
    token: str
    user: UserOut


class AskRequest(BaseModel):
    question: str = Field(max_length=settings.MAX_QUESTION_CHARS)
    course_id: Optional[int] = None
    top_k: Optional[int] = None


class Citation(BaseModel):
    index: int
    source: str
    section: str
    excerpt: str
    score: float
    document_id: int
    chunk_id: int


class AskResponse(BaseModel):
    answer: str
    mode: str
    citations: List[Citation]


class MistakeRequest(BaseModel):
    content: str = Field(max_length=settings.MAX_MISTAKE_CHARS)
    my_answer: Optional[str] = Field(default="", max_length=settings.MAX_ANSWER_CHARS)
    correct_answer: Optional[str] = Field(default="", max_length=settings.MAX_ANSWER_CHARS)
    course_id: Optional[int] = None


class MistakeStatusRequest(BaseModel):
    status: str          # pending | mastered


class PracticeRequest(BaseModel):
    knowledge_point: Optional[str] = Field(default=None, max_length=settings.MAX_QUESTION_CHARS)
    course_id: Optional[int] = None


class MistakeDiagnosis(BaseModel):
    id: int
    content: str
    error_type: str
    error_type_reason: str
    knowledge_point: str
    knowledge_point_id: Optional[int]
    review_snippets: List[Citation]
    created_at: str
