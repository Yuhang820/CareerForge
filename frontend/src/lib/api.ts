import axios from 'axios'

// 直连后端，Next.js rewrite 对 POST 转发不稳定
const API_BASE = 'http://localhost:8080/api'
const api = axios.create({ baseURL: API_BASE })

// ── Types ──

export interface GapItem {
  dimension: string
  severity: 'critical' | 'major' | 'minor' | 'suggestion'
  description: string
  suggestion: string
}

export interface GapAnalysis {
  overall_score: number
  dimension_scores: Record<string, number>
  gaps: GapItem[]
  strengths: string[]
  summary: string
}

export interface RewriteSection {
  section_type: string
  original_text: string
  rewritten_text: string
  changes_summary: string
  facts_preserved: boolean
  violations: Array<{ type: string; description: string; severity: string }>
}

export interface InterviewQuestion {
  question_id: string
  question_type: string
  difficulty: string
  question_text: string
  evaluation_rubric: Record<string, any>
  expected_points: string[]
  follow_up_hints: string[]
}

export interface AnswerEvaluation {
  overall_score: number
  scores: Record<string, number>
  strengths: string[]
  weaknesses: string[]
  feedback: string
}

export interface DiagnosticReport {
  overall_score: number
  dimension_analysis: Record<string, { score: number; trend: string; comment: string }>
  strengths_summary: string[]
  improvement_areas: Array<{ area: string; action_items: string[] }>
  recommended_resources: Array<{ type: string; title: string; reason: string }>
  elo_rating: number
  total_questions: number
}

// ── Resume API ──

export async function optimizeResume(
  resumeText: string,
  jobDescription: string,
  targetCompany = ''
) {
  const { data } = await api.post('/resume/optimize', {
    resume_text: resumeText,
    job_description: jobDescription,
    target_company: targetCompany,
  })
  return data
}

export async function submitFeedback(sessionId: string, feedback: 'approve' | 'revise') {
  const { data } = await api.post(
    `/resume/optimize/${sessionId}/feedback?feedback=${feedback}`
  )
  return data
}

// ── Interview API ──

export async function startInterview(params: {
  job_title: string
  company?: string
  question_count?: number
  interview_mode?: string
  resume_text?: string
}) {
  const { data } = await api.post('/interview/start', params)
  return data
}

export async function submitAnswer(sessionId: string, answerText: string) {
  const { data } = await api.post('/interview/answer', {
    session_id: sessionId,
    answer_text: answerText,
  })
  return data
}

export async function getInterviewSession(sessionId: string) {
  const { data } = await api.get(`/interview/session/${sessionId}`)
  return data
}
