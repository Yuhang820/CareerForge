'use client'

import { useState } from 'react'
import { FileText, CheckCircle, XCircle, RefreshCw, AlertTriangle, Check, ChevronRight } from 'lucide-react'
import { optimizeResume, submitFeedback, GapAnalysis, RewriteSection } from '@/lib/api'
import FileUploadComponent from '@/components/FileUpload'

export default function ResumePage() {
  const [resumeText, setResumeText] = useState('')
  const [jdText, setJdText] = useState('')
  const [company, setCompany] = useState('')
  const [loading, setLoading] = useState(false)
  const [sessionId, setSessionId] = useState('')
  const [gapAnalysis, setGapAnalysis] = useState<GapAnalysis | null>(null)
  const [rewrites, setRewrites] = useState<RewriteSection[]>([])
  const [assembledResume, setAssembledResume] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')

  const bothReady = resumeText.trim() && jdText.trim()

  const handleOptimize = async () => {
    if (!bothReady) return
    setLoading(true)
    setError('')
    setGapAnalysis(null)
    setRewrites([])
    try {
      const data = await optimizeResume(resumeText, jdText, company)
      setSessionId(data.session_id)
      setStatus(data.status)
      setGapAnalysis(data.gap_analysis || null)
      setRewrites(data.rewrites || [])
    } catch (e: any) {
      setError(e.response?.data?.detail || '请求失败')
    } finally { setLoading(false) }
  }

  const handleFeedback = async (feedback: 'approve' | 'revise') => {
    if (!sessionId) return
    setLoading(true)
    try {
      const data = await submitFeedback(sessionId, feedback)
      setStatus(data.status)
      if (data.rewrites) setRewrites(data.rewrites)
      if (data.result) {
        setGapAnalysis(data.result.gap_analysis || null)
        setRewrites(data.result.rewrites || [])
        if (data.result.assembled_resume) setAssembledResume(data.result.assembled_resume)
      }
    } catch (e: any) {
      setError(e.response?.data?.detail || '操作失败')
    } finally { setLoading(false) }
  }

  return (
    <div className="grid lg:grid-cols-2 gap-8">
      {/* Left */}
      <div className="space-y-5">
        <h2 className="text-xl font-semibold tracking-tight flex items-center gap-2 text-zinc-900">
          <FileText size={20} className="text-zinc-500" /> 简历优化
        </h2>

        <input type="text" value={company} onChange={e => setCompany(e.target.value)}
          placeholder="目标公司 (可选)"
          className="w-full border border-zinc-200 rounded-xl px-4 py-2.5 text-sm placeholder:text-zinc-300 focus:border-zinc-400 transition-colors"
        />

        <FileUploadComponent label="简历" onTextExtracted={setResumeText} currentText={resumeText} />

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label className="text-sm text-zinc-500">职位描述</label>
            <label className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs cursor-pointer border border-zinc-200 bg-white text-zinc-400 hover:text-zinc-600 hover:border-zinc-300 transition-colors">
              上传文件
              <input type="file" accept=".pdf,.docx,.txt" className="hidden"
                onChange={async (e) => {
                  const file = e.target.files?.[0]
                  if (!file) return
                  const fd = new FormData()
                  fd.append('file', file)
                  try {
                    const res = await fetch('/api/upload', { method: 'POST', body: fd })
                    const data = await res.json()
                    if (data.text) setJdText(data.text)
                  } catch {}
                }}
              />
            </label>
          </div>
          <textarea value={jdText} onChange={e => setJdText(e.target.value)}
            placeholder="粘贴职位描述..."
            rows={7}
            className="w-full border border-zinc-200 rounded-xl px-4 py-3 text-sm placeholder:text-zinc-300 focus:border-zinc-400 transition-colors resize-none"
          />
        </div>

        <button onClick={handleOptimize}
          disabled={loading || !bothReady}
          className="w-full py-3 bg-zinc-900 hover:bg-zinc-800 disabled:bg-zinc-100 disabled:text-zinc-300 rounded-xl text-white text-sm font-medium flex items-center justify-center gap-2 transition-colors"
        >
          {loading ? <RefreshCw className="animate-spin" size={15} /> : <ChevronRight size={15} />}
          {loading ? '分析中 ...'
            : !bothReady ? '上传简历和职位描述后开始'
            : '开始分析'}
        </button>
        {error && <p className="text-red-500 text-sm bg-red-50 rounded-xl p-3">{error}</p>}
      </div>

      {/* Right */}
      <div>
        {loading && (
          <div className="flex flex-col items-center justify-center py-32 text-zinc-300 gap-3">
            <RefreshCw className="animate-spin" size={28} />
            <p className="text-sm">AI 正在分析简历，约需 1-3 分钟</p>
          </div>
        )}

        {gapAnalysis && (
          <div className="space-y-5">
            <h3 className="text-lg font-semibold tracking-tight text-zinc-900">分析结果</h3>

            {/* Score */}
            <div className="flex items-center gap-5 p-5 rounded-2xl border border-zinc-200">
              <div className={`text-4xl font-bold tracking-tight ${
                gapAnalysis.overall_score >= 80 ? 'text-emerald-500' : gapAnalysis.overall_score >= 60 ? 'text-amber-500' : 'text-red-500'
              }`}>{gapAnalysis.overall_score}</div>
              <div className="flex-1">
                <div className="text-sm text-zinc-500 mb-1">综合匹配度</div>
                <div className="h-2 bg-zinc-100 rounded-full overflow-hidden">
                  <div className={`h-full rounded-full transition-all duration-700 ${
                    gapAnalysis.overall_score >= 80 ? 'bg-emerald-500' : gapAnalysis.overall_score >= 60 ? 'bg-amber-500' : 'bg-red-500'
                  }`} style={{ width: `${Math.min(gapAnalysis.overall_score, 100)}%` }} />
                </div>
              </div>
            </div>

            {/* Strengths */}
            {gapAnalysis.strengths.length > 0 && (
              <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-100">
                <p className="text-sm font-medium text-emerald-700 mb-2">优势</p>
                <ul className="space-y-1.5">
                  {gapAnalysis.strengths.map((s, i) => (
                    <li key={i} className="text-sm text-emerald-600 flex items-start gap-2">
                      <Check size={14} className="mt-0.5 shrink-0" /> {s}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Gaps */}
            <div className="space-y-2">
              <p className="text-sm font-medium text-zinc-500">差距分析</p>
              {gapAnalysis.gaps.map((g, i) => (
                <div key={i} className={`p-4 rounded-xl border ${
                  g.severity === 'critical' ? 'border-red-200 bg-red-50/50' :
                  g.severity === 'major' ? 'border-amber-200 bg-amber-50/50' :
                  'border-zinc-200'
                }`}>
                  <div className="flex items-center gap-2 mb-1.5">
                    <span className={`text-xs font-medium px-2 py-0.5 rounded-md ${
                      g.severity === 'critical' ? 'bg-red-100 text-red-600' :
                      g.severity === 'major' ? 'bg-amber-100 text-amber-600' :
                      g.severity === 'minor' ? 'bg-blue-100 text-blue-600' :
                      'bg-zinc-100 text-zinc-500'
                    }`}>{g.severity}</span>
                    <span className="text-sm font-medium text-zinc-700">{g.dimension}</span>
                  </div>
                  <p className="text-sm text-zinc-500">{g.description}</p>
                  <p className="text-xs text-zinc-400 mt-1.5">建议: {g.suggestion}</p>
                </div>
              ))}
            </div>

            {gapAnalysis.summary && (
              <p className="text-sm text-zinc-500 bg-zinc-50 rounded-xl p-4 leading-relaxed">{gapAnalysis.summary}</p>
            )}
          </div>
        )}

        {/* Rewrites */}
        {rewrites.length > 0 && (
          <div className="space-y-4 mt-6">
            <div className="flex items-center gap-2">
              <h3 className="text-lg font-semibold tracking-tight text-zinc-900">重写结果</h3>
              {status === 'waiting_user' && (
                <span className="text-xs font-medium bg-amber-100 text-amber-600 px-2 py-0.5 rounded-md">待审核</span>
              )}
            </div>

            {rewrites.map((rw, i) => (
              <div key={i} className="rounded-xl border border-zinc-200 overflow-hidden">
                <div className="flex items-center justify-between px-4 py-2 bg-zinc-50 border-b border-zinc-100">
                  <span className="text-xs font-medium text-zinc-400 uppercase tracking-wider">{rw.section_type}</span>
                  {rw.facts_preserved
                    ? <CheckCircle size={14} className="text-emerald-400" />
                    : <AlertTriangle size={14} className="text-amber-400" />}
                </div>
                <div className="p-4 space-y-3 text-sm">
                  <div><p className="text-xs text-zinc-400 mb-1">原文</p><p className="text-zinc-500 leading-relaxed">{rw.original_text}</p></div>
                  <div><p className="text-xs text-zinc-400 mb-1">改写</p><p className="text-zinc-700 leading-relaxed">{rw.rewritten_text}</p></div>
                  {rw.violations.length > 0 && (
                    <div className="space-y-1">
                      {rw.violations.map((v: any, j: number) => (
                        <div key={j} className="flex items-start gap-2 text-xs text-amber-600 bg-amber-50 rounded-lg p-2">
                          <XCircle size={12} className="mt-0.5 shrink-0" /> [{v.type}] {v.description}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {status === 'waiting_user' && (
              <div className="flex gap-3">
                <button onClick={() => handleFeedback('approve')} disabled={loading}
                  className="flex-1 py-2.5 bg-zinc-900 hover:bg-zinc-800 disabled:opacity-40 rounded-xl text-white text-sm font-medium flex items-center justify-center gap-2 transition-colors">
                  <CheckCircle size={14} /> 接受
                </button>
                <button onClick={() => handleFeedback('revise')} disabled={loading}
                  className="flex-1 py-2.5 border border-zinc-200 hover:bg-zinc-50 disabled:opacity-40 rounded-xl text-zinc-600 text-sm font-medium flex items-center justify-center gap-2 transition-colors">
                  <RefreshCw size={14} /> 重新改写
                </button>
              </div>
            )}
          </div>
        )}
        {/* Assembled Resume */}
        {assembledResume && (
          <div className="space-y-3 mt-6">
            <h3 className="text-lg font-semibold tracking-tight text-zinc-900">优化后完整简历</h3>
            <div className="rounded-xl border border-zinc-200 bg-zinc-50 overflow-hidden">
              <div className="flex items-center justify-between px-4 py-2 bg-zinc-100 border-b border-zinc-200">
                <span className="text-xs font-medium text-zinc-500">可直接复制使用</span>
                <button onClick={() => navigator.clipboard.writeText(assembledResume)}
                  className="text-xs text-zinc-400 hover:text-zinc-600 transition-colors">
                  复制全文
                </button>
              </div>
              <pre className="p-5 text-sm leading-relaxed text-zinc-700 whitespace-pre-wrap font-sans">{assembledResume}</pre>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
