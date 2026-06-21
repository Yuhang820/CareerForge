'use client'

import { useState } from 'react'
import Link from 'next/link'
import { Mic, Send, Play, RotateCcw, Award, TrendingUp, TrendingDown, Minus } from 'lucide-react'
import { startInterview, submitAnswer, InterviewQuestion, AnswerEvaluation, DiagnosticReport } from '@/lib/api'

export default function InterviewPage() {
  const [jobTitle, setJobTitle] = useState('')
  const [company, setCompany] = useState('')
  const [questionCount, setQuestionCount] = useState(5)
  const [resumeText, setResumeText] = useState('')

  const [sessionId, setSessionId] = useState('')
  const [started, setStarted] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [currentQuestion, setCurrentQuestion] = useState<InterviewQuestion | null>(null)
  const [answer, setAnswer] = useState('')
  const [evaluation, setEvaluation] = useState<AnswerEvaluation | null>(null)
  const [questionIndex, setQuestionIndex] = useState(0)
  const [totalQuestions, setTotalQuestions] = useState(5)
  const [difficulty, setDifficulty] = useState('')
  const [eloRating, setEloRating] = useState(1500)
  const [completed, setCompleted] = useState(false)
  const [diagnosticReport, setDiagnosticReport] = useState<DiagnosticReport | null>(null)

  const handleStart = async () => {
    if (!jobTitle.trim()) return
    setLoading(true)
    setError('')
    try {
      const data = await startInterview({ job_title: jobTitle, company, question_count: questionCount, interview_mode: 'practice', resume_text: resumeText })
      setSessionId(data.session_id)
      setCurrentQuestion(data.current_question)
      setTotalQuestions(data.total_questions)
      setDifficulty(data.difficulty)
      setStarted(true)
      setEvaluation(null)
      setAnswer('')
    } catch (e: any) { setError(e.response?.data?.detail || '启动失败') }
    finally { setLoading(false) }
  }

  const handleSubmit = async () => {
    if (!answer.trim() || !sessionId) return
    setLoading(true)
    try {
      const data = await submitAnswer(sessionId, answer)
      setEvaluation(data.evaluation)
      setQuestionIndex(data.question_index)
      setDifficulty(data.difficulty)
      setEloRating(data.elo_rating)
      setAnswer('')
      if (data.session_complete) { setCompleted(true); setDiagnosticReport(data.diagnostic_report || null); setCurrentQuestion(null) }
      else if (data.next_question) setCurrentQuestion(data.next_question)
    } catch (e: any) { setError(e.response?.data?.detail || '提交失败') }
    finally { setLoading(false) }
  }

  const handleReset = () => {
    setStarted(false); setCompleted(false); setSessionId('')
    setCurrentQuestion(null); setEvaluation(null); setDiagnosticReport(null)
    setAnswer(''); setQuestionIndex(0)
  }

  if (!started) {
    return (
      <div className="max-w-md mx-auto space-y-5">
        <h2 className="text-xl font-semibold tracking-tight flex items-center gap-2 text-zinc-900">
          <Mic size={20} className="text-zinc-500" /> 面试模拟
        </h2>

        <input value={jobTitle} onChange={e => setJobTitle(e.target.value)}
          placeholder="目标岗位 *"
          className="w-full border border-zinc-200 rounded-xl px-4 py-2.5 text-sm placeholder:text-zinc-300 focus:border-zinc-400 transition-colors"
        />
        <input value={company} onChange={e => setCompany(e.target.value)}
          placeholder="目标公司 (可选)"
          className="w-full border border-zinc-200 rounded-xl px-4 py-2.5 text-sm placeholder:text-zinc-300 focus:border-zinc-400 transition-colors"
        />

        <div>
          <label className="text-sm text-zinc-500 mb-1 block">题数: {questionCount}</label>
          <input type="range" min={5} max={20} value={questionCount}
            onChange={e => setQuestionCount(Number(e.target.value))}
            className="w-full accent-zinc-900"
          />
        </div>

        <textarea value={resumeText} onChange={e => setResumeText(e.target.value)}
          placeholder="简历 (可选, 用于个性化出题)"
          rows={5}
          className="w-full border border-zinc-200 rounded-xl px-4 py-3 text-sm placeholder:text-zinc-300 focus:border-zinc-400 transition-colors resize-none"
        />

        <button onClick={handleStart} disabled={loading || !jobTitle.trim()}
          className="w-full py-3 bg-zinc-900 hover:bg-zinc-800 disabled:bg-zinc-100 disabled:text-zinc-300 rounded-xl text-white text-sm font-medium flex items-center justify-center gap-2 transition-colors">
          {loading ? <RotateCcw className="animate-spin" size={15} /> : <Play size={15} />}
          {loading ? '准备中...' : '文字面试'}
        </button>

        <div className="text-center pt-1">
          <Link href="/interview/voice" className="text-xs text-zinc-400 hover:text-zinc-600 transition-colors">
            语音面试 (虚拟人 + 语音交互)
          </Link>
        </div>

        {error && <p className="text-red-500 text-sm bg-red-50 rounded-xl p-3">{error}</p>}
      </div>
    )
  }

  if (completed && diagnosticReport) {
    return (
      <div className="max-w-xl mx-auto space-y-6">
        <h2 className="text-xl font-semibold tracking-tight flex items-center gap-2 text-zinc-900">
          <Award size={20} /> 诊断报告
        </h2>

        <div className="flex items-center gap-5 p-6 rounded-2xl border border-zinc-200">
          <div className="text-5xl font-bold tracking-tight text-zinc-900">{diagnosticReport.overall_score}</div>
          <div className="text-sm text-zinc-400">综合得分 <span className="text-zinc-300">|</span> ELO {diagnosticReport.elo_rating}</div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
          {Object.entries(diagnosticReport.dimension_analysis).map(([key, val]) => (
            <div key={key} className="p-4 rounded-xl border border-zinc-200">
              <div className="flex items-center justify-between mb-1">
                <span className="text-xs text-zinc-400 uppercase tracking-wider">{formatDim(key)}</span>
                {val.trend === 'improving' ? <TrendingUp size={12} className="text-emerald-400" /> :
                 val.trend === 'declining' ? <TrendingDown size={12} className="text-red-400" /> :
                 <Minus size={12} className="text-zinc-300" />}
              </div>
              <div className="text-2xl font-bold text-zinc-900">{val.score}</div>
              <div className="text-xs text-zinc-400 mt-1">{val.comment}</div>
            </div>
          ))}
        </div>

        {diagnosticReport.strengths_summary.length > 0 && (
          <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-100">
            <p className="text-sm font-medium text-emerald-700 mb-2">核心优势</p>
            <ul className="space-y-1">{diagnosticReport.strengths_summary.map((s, i) => <li key={i} className="text-sm text-emerald-600">{s}</li>)}</ul>
          </div>
        )}

        {diagnosticReport.improvement_areas.length > 0 && (
          <div className="space-y-2">
            <p className="text-sm font-medium text-zinc-500">改进建议</p>
            {diagnosticReport.improvement_areas.map((item, i) => (
              <div key={i} className="p-4 rounded-xl border border-zinc-200">
                <p className="font-medium text-zinc-700 mb-2">{item.area}</p>
                <ul className="space-y-1">
                  {(Array.isArray(item.action_items) ? item.action_items : [item.action_items]).map((action: string, j: number) => (
                    <li key={j} className="text-sm text-zinc-500 flex items-start gap-2"><span className="text-zinc-300 mt-1">-</span> {action}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}

        {diagnosticReport.recommended_resources.length > 0 && (
          <div className="space-y-2">
            <p className="text-sm font-medium text-zinc-500">推荐资源</p>
            {diagnosticReport.recommended_resources.map((r, i) => (
              <div key={i} className="p-3 rounded-lg border border-zinc-200 flex justify-between items-center text-sm">
                <div><span className="text-xs bg-zinc-100 px-2 py-0.5 rounded mr-2 text-zinc-500">{r.type}</span>{r.title}</div>
                <span className="text-xs text-zinc-400">{r.reason}</span>
              </div>
            ))}
          </div>
        )}

        <button onClick={handleReset}
          className="w-full py-3 border border-zinc-200 hover:bg-zinc-50 rounded-xl text-zinc-600 text-sm font-medium flex items-center justify-center gap-2 transition-colors">
          <RotateCcw size={14} /> 重新开始
        </button>
      </div>
    )
  }

  return (
    <div className="max-w-xl mx-auto space-y-5">
      <div className="flex items-center justify-between text-sm text-zinc-400">
        <span className="font-medium text-zinc-600">第 {questionIndex + 1}/{totalQuestions} 题</span>
        <span className="flex items-center gap-3">
          <span className="text-xs font-medium bg-zinc-100 px-2 py-0.5 rounded-md text-zinc-500">{difficulty}</span>
          ELO {eloRating}
        </span>
      </div>

      {currentQuestion && (
        <div className="p-5 rounded-2xl border border-zinc-200 space-y-3">
          <span className="text-xs font-medium bg-zinc-100 text-zinc-500 px-2 py-0.5 rounded-md">{currentQuestion.question_type}</span>
          <p className="text-base leading-relaxed text-zinc-800">{currentQuestion.question_text}</p>
          {currentQuestion.expected_points && (
            <div className="text-xs text-zinc-400">要点: {currentQuestion.expected_points.join(' / ')}</div>
          )}
        </div>
      )}

      <textarea value={answer} onChange={e => setAnswer(e.target.value)}
        placeholder="输入回答 ..."
        rows={5}
        className="w-full border border-zinc-200 rounded-xl px-4 py-3 text-sm placeholder:text-zinc-300 focus:border-zinc-400 transition-colors resize-none"
        onKeyDown={e => { if (e.key === 'Enter' && e.ctrlKey) handleSubmit() }}
      />

      <button onClick={handleSubmit} disabled={loading || !answer.trim()}
        className="w-full py-3 bg-zinc-900 hover:bg-zinc-800 disabled:bg-zinc-100 disabled:text-zinc-300 rounded-xl text-white text-sm font-medium flex items-center justify-center gap-2 transition-colors">
        {loading ? <RotateCcw className="animate-spin" size={15} /> : <Send size={15} />}
        提交 (Ctrl+Enter)
      </button>

      {evaluation && (
        <div className="p-5 rounded-2xl border border-zinc-200 space-y-4">
          <h3 className="font-semibold flex items-center gap-2 text-zinc-900">
            <Award size={16} className="text-zinc-500" /> 评分 {evaluation.overall_score}/100
          </h3>

          <div className="grid grid-cols-5 gap-2 text-center text-xs">
            {Object.entries(evaluation.scores || {}).map(([k, v]) => (
              <div key={k} className="p-2 rounded-lg bg-zinc-50">
                <div className="text-base font-bold text-zinc-700">{v}</div>
                <div className="text-zinc-400 mt-0.5">{k.slice(0, 4)}</div>
              </div>
            ))}
          </div>

          {evaluation.strengths.length > 0 && (
            <div><p className="text-xs font-medium text-emerald-600 mb-1">优点</p>
              {evaluation.strengths.map((s, i) => <p key={i} className="text-sm text-zinc-600">{s}</p>)}</div>
          )}
          {evaluation.weaknesses.length > 0 && (
            <div><p className="text-xs font-medium text-amber-600 mb-1">改进</p>
              {evaluation.weaknesses.map((w, i) => <p key={i} className="text-sm text-zinc-600">{w}</p>)}</div>
          )}
          {evaluation.feedback && (
            <div className="p-3 rounded-xl bg-zinc-50"><p className="text-sm text-zinc-600">{evaluation.feedback}</p></div>
          )}
        </div>
      )}
      {error && <p className="text-red-500 text-sm bg-red-50 rounded-xl p-3">{error}</p>}
    </div>
  )
}

function formatDim(key: string): string {
  const m: Record<string, string> = { technical_knowledge: '技术', communication: '表达', structured_thinking: '思维', depth_of_experience: '经验', stress_handling: '抗压' }
  return m[key] || key
}
