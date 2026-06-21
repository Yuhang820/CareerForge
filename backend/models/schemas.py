"""
Pydantic 数据模型
定义所有 API 请求/响应和内部数据结构的 schema
"""

from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any, Literal, Union
from enum import Enum
from datetime import datetime


# ── 简历相关 ────────────────────────────────────────────

class ResumeSection(BaseModel):
    """简历段落"""
    section_type: Literal["personal_info", "summary", "experience", "education",
                          "skills", "projects", "certifications", "other"]
    title: str
    content: str
    confidence: float = 1.0  # 解析置信度


class StructuredResume(BaseModel):
    """结构化简历"""
    raw_text: str
    sections: List[ResumeSection]
    entities: Dict[str, List[str]] = Field(default_factory=dict)
    # entities: {companies, skills, years, education, titles, ...}
    metadata: Dict[str, Any] = Field(default_factory=dict)


class JobRequirements(BaseModel):
    """岗位需求模型"""
    title: str
    company: Optional[str] = ""
    hard_skills: List[str] = Field(default_factory=list)
    soft_skills: List[str] = Field(default_factory=list)
    experience_years: Optional[Union[str, int]] = None  # LLM 可能返回 "3-5" 或 4

    @field_validator('experience_years', mode='before')
    @classmethod
    def coerce_experience_years(cls, v):
        """将 int 转为 str，统一存储为字符串"""
        if v is None:
            return None
        return str(v)

    @field_validator('company', mode='before')
    @classmethod
    def coerce_company(cls, v):
        """None → 空字符串"""
        return v or ""

    education_required: Optional[str] = None
    responsibilities: List[str] = Field(default_factory=list)
    implicit_requirements: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)


class GapItem(BaseModel):
    """差距项"""
    dimension: str                    # 技能 / 经验 / 教育 / 项目描述 / 关键词
    severity: Literal["critical", "major", "minor", "suggestion"]
    description: str
    original_text: Optional[str] = None
    suggestion: str


class GapAnalysis(BaseModel):
    """差距分析结果"""
    overall_score: float              # 0-100 匹配度
    dimension_scores: Dict[str, float]
    gaps: List[GapItem]
    strengths: List[str]
    summary: str


class RewriteResult(BaseModel):
    """重写结果"""
    section_type: str
    original_text: str
    rewritten_text: str
    changes_summary: str
    facts_preserved: bool = True      # 事实是否保留
    violations: List[Dict[str, Any]] = Field(default_factory=list)  # 每项含 type/original/rewritten/severity


class ResumeOptimizationResult(BaseModel):
    """简历优化完整结果"""
    structured_resume: StructuredResume
    job_requirements: JobRequirements
    gap_analysis: GapAnalysis
    rewrites: List[RewriteResult]
    rag_context_used: List[str] = Field(default_factory=list)


# ── 面试相关 ────────────────────────────────────────────

class DifficultyLevel(str, Enum):
    L1 = "L1"  # 基础知识（八股文）
    L2 = "L2"  # 项目深挖
    L3 = "L3"  # 系统设计
    L4 = "L4"  # 架构决策
    L5 = "L5"  # 技术视野


class QuestionType(str, Enum):
    TECHNICAL = "technical"          # 技术问题
    BEHAVIORAL = "behavioral"        # 行为问题 (STAR)
    SYSTEM_DESIGN = "system_design"  # 系统设计
    PROJECT_DEEP_DIVE = "project"    # 项目深挖
    BRAIN_TEASER = "brain_teaser"    # 智力题


class InterviewQuestion(BaseModel):
    """面试问题"""
    question_id: str
    question_text: str
    question_type: QuestionType
    difficulty: DifficultyLevel
    expected_topics: List[str] = Field(default_factory=list)
    evaluation_rubric: Dict[str, str] = Field(default_factory=dict)
    follow_up_hints: List[str] = Field(default_factory=list)  # 追问提示


class AnswerEvaluation(BaseModel):
    """作答评估"""
    question_id: str
    scores: Dict[str, float]         # 各维度得分 0-100
    # e.g. {"content_relevance": 85, "knowledge_depth": 70, ...}
    overall_score: float
    strengths: List[str]
    weaknesses: List[str]
    feedback: str                    # 给用户的反馈
    model_answer_outline: Optional[Any] = None  # LLM 可能返回 string 或 list


class DiagnosticReport(BaseModel):
    """面试诊断报告"""
    session_id: str
    total_questions: int
    overall_score: float             # 0-100
    dimension_analysis: Dict[str, Dict[str, Any]]
    # e.g. {"technical_knowledge": {"score": 82, "trend": "improving"}, ...}
    difficulty_progression: List[Dict[str, Any]]
    strengths_summary: List[str]
    improvement_areas: List[Dict[str, Any]]
    recommended_resources: List[Dict[str, str]]
    elo_rating: float
    generated_at: str


# ── 请求/响应模型 ───────────────────────────────────────

class ResumeOptimizeRequest(BaseModel):
    """简历优化请求"""
    resume_text: str
    job_description: str
    target_company: Optional[str] = None
    optimization_focus: List[str] = Field(default_factory=list)
    # e.g. ["skills_match", "project_highlight", "keyword_optimization"]


class ResumeOptimizeResponse(BaseModel):
    """简历优化响应"""
    task_id: str
    status: Literal["processing", "completed", "failed", "error"]
    result: Optional[ResumeOptimizationResult] = None
    error: Optional[str] = None


class InterviewStartRequest(BaseModel):
    """面试开始请求"""
    job_title: str
    company: Optional[str] = None
    resume_text: Optional[str] = None          # 可选，用于个性化出题
    question_count: int = Field(default=10, ge=5, le=20)
    focus_areas: List[str] = Field(default_factory=list)
    interview_mode: Literal["practice", "simulation"] = "practice"


class InterviewSession(BaseModel):
    """面试会话"""
    session_id: str
    status: Literal["waiting", "in_progress", "completed"]
    current_question: Optional[InterviewQuestion] = None
    question_index: int = 0
    total_questions: int = 10
    current_difficulty: float = DifficultyLevel.L2.value  # 用数字表示
    answer_history: List[Dict[str, Any]] = Field(default_factory=list)
    elo_rating: float = 1500.0


class InterviewAnswerRequest(BaseModel):
    """提交面试答案"""
    session_id: str
    answer_text: str
    audio_data: Optional[str] = None     # base64 音频（语音模式）


class InterviewAnswerResponse(BaseModel):
    """答案评估响应"""
    evaluation: AnswerEvaluation
    next_question: Optional[InterviewQuestion] = None
    session_complete: bool = False
    diagnostic_report: Optional[DiagnosticReport] = None


# ── WebSocket 消息模型 ──────────────────────────────────

class WSMessage(BaseModel):
    """WebSocket 消息基类"""
    type: str
    payload: Dict[str, Any] = Field(default_factory=dict)


class AudioChunk(BaseModel):
    """音频数据块"""
    session_id: str
    audio_base64: str
    sequence: int
    is_final: bool = False
