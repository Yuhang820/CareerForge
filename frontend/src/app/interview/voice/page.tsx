'use client'

import { useState, useRef, useCallback } from 'react'
import { Mic, MicOff, Play, RefreshCw } from 'lucide-react'
import VirtualInterviewer from '@/components/VirtualInterviewer'
import { startInterview } from '@/lib/api'

type VState = 'idle' | 'speaking' | 'listening' | 'thinking'

export default function VoiceInterviewPage() {
  const [step, setStep] = useState<'setup' | 'interviewing' | 'done'>('setup')
  const [vstate, setVstate] = useState<VState>('idle')
  const [recording, setRecording] = useState(false)
  const [loading, setLoading] = useState(false)

  // Interview state
  const [currentQ, setCurrentQ] = useState('')
  const [transcript, setTranscript] = useState('')
  const [evalScore, setEvalScore] = useState(0)
  const [evalFeedback, setEvalFeedback] = useState('')
  const [qIndex, setQIndex] = useState(0)
  const [totalQ, setTotalQ] = useState(5)
  const [scores, setScores] = useState<number[]>([])

  const wsRef = useRef<WebSocket | null>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const chunksRef = useRef<Blob[]>([])

  // ── Play TTS audio ──
  const speak = useCallback((text: string) => {
    setVstate('speaking')
    const audio = new Audio(`http://localhost:8080/api/tts?text=${encodeURIComponent(text)}`)
    audio.onended = () => setVstate('listening')
    audio.onerror = () => setVstate('listening')
    audio.play().catch(() => setVstate('listening'))
  }, [])

  // ── Connect WebSocket ──
  const connectWS = useCallback((sid: string) => {
    const ws = new WebSocket(`ws://localhost:8080/api/interview/ws/voice/${sid}`)
    wsRef.current = ws
    ws.onmessage = (e) => {
      const d = JSON.parse(e.data)

      // 语音转文字结果
      if (d.type === 'transcription' && d.is_final) {
        setTranscript(d.text)
        setVstate('thinking')
      }

      // 评分 + 下一题
      if (d.type === 'evaluation') {
        const sc = d.data?.evaluation?.overall_score || 0
        setEvalScore(sc)
        setEvalFeedback(d.data?.evaluation?.feedback || '')
        setScores(prev => [...prev, sc])

        if (d.data?.session_complete) {
          setStep('done')
          setVstate('idle')
          return
        }
      }

      // 下一题语音
      if (d.type === 'tts_audio' && d.audio_base64) {
        const a = new Audio(`data:audio/mp3;base64,${d.audio_base64}`)
        a.onended = () => setVstate('listening')
        a.play().catch(() => setVstate('listening'))
        setCurrentQ(d.text || '')
        setVstate('speaking')
      }
    }
  }, [])

  // ── Start interview ──
  const handleStart = async () => {
    setLoading(true)
    try {
      const data = await startInterview({ job_title: '后端开发工程师', question_count: 5, interview_mode: 'practice' })
      connectWS(data.session_id)
      setStep('interviewing')
      setTotalQ(data.total_questions)
      const qText = data.current_question?.question_text || '请开始自我介绍'
      setCurrentQ(qText)
      speak(qText)
    } finally { setLoading(false) }
  }

  // ── Record ──
  const startRecord = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const rec = new MediaRecorder(stream, { mimeType: 'audio/webm' })
      recorderRef.current = rec
      chunksRef.current = []
      rec.ondataavailable = (e) => { if (e.data.size > 0) chunksRef.current.push(e.data) }
      rec.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' })
        const reader = new FileReader()
        reader.onload = () => {
          const b64 = (reader.result as string).split(',')[1]
          if (wsRef.current?.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({ type: 'audio_chunk', audio_base64: b64, is_final: true }))
          }
          // 延迟提交
          setTimeout(() => {
            if (wsRef.current?.readyState === WebSocket.OPEN) {
              wsRef.current.send(JSON.stringify({ type: 'submit_answer', text: '' }))
            }
          }, 2000)
        }
        reader.readAsDataURL(blob)
      }
      rec.start()
      setRecording(true)
      setTranscript('')
      setEvalScore(0)
      setEvalFeedback('')
    } catch { /* mic denied */ }
  }

  const stopRecord = () => {
    recorderRef.current?.stop()
    setRecording(false)
  }

  // ── Setup screen ──
  if (step === 'setup') {
    return (
      <div className="min-h-[80vh] flex flex-col items-center justify-center gap-8">
        <VirtualInterviewer state="idle" message="" />
        <p className="text-zinc-500 text-sm">AI 面试官将通过语音向你提问，你用语音作答</p>
        <button onClick={handleStart} disabled={loading}
          className="px-8 py-3 bg-zinc-900 hover:bg-zinc-800 disabled:bg-zinc-200 disabled:text-zinc-400 rounded-xl text-white text-sm font-medium flex items-center gap-2 transition-colors">
          {loading ? <RefreshCw className="animate-spin" size={14} /> : <Play size={14} />}
          开始面试
        </button>
      </div>
    )
  }

  // ── Done screen ──
  if (step === 'done') {
    const avg = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : 0
    return (
      <div className="min-h-[80vh] flex flex-col items-center justify-center gap-6">
        <VirtualInterviewer state="idle" message="面试结束" />
        <p className="text-2xl font-bold text-zinc-900">综合得分 {avg}/100</p>
        <div className="flex gap-3 text-sm text-zinc-500">
          {scores.map((s, i) => <span key={i}>第{i+1}题 {s}分</span>)}
        </div>
        <button onClick={() => window.location.reload()}
          className="px-6 py-2 border border-zinc-200 rounded-xl text-sm text-zinc-600 hover:bg-zinc-50">
          再来一次
        </button>
      </div>
    )
  }

  // ── Interviewing screen ──
  return (
    <div className="min-h-[80vh] flex flex-col items-center gap-6 py-8">
      {/* Interviewer area */}
      <div className="flex flex-col items-center gap-2">
        <VirtualInterviewer state={vstate} message="" />
        <div className="text-center max-w-md mx-4">
          {/* Current question display */}
          {currentQ && (
            <div className="bg-zinc-50 rounded-2xl rounded-tl-sm px-5 py-4">
              <p className="text-xs text-zinc-400 mb-1">面试官提问</p>
              <p className="text-sm text-zinc-700 leading-relaxed">{currentQ}</p>
            </div>
          )}
        </div>
        <p className="text-xs text-zinc-300 mt-1">第 {qIndex + 1}/{totalQ} 题</p>
      </div>

      {/* User answer transcript */}
      {transcript && (
        <div className="max-w-md w-full mx-4">
          <div className="flex justify-end">
            <div className="bg-zinc-900 text-white rounded-2xl rounded-br-md px-5 py-3 max-w-[85%]">
              <p className="text-xs text-zinc-400 mb-0.5">我的回答</p>
              <p className="text-sm leading-relaxed">{transcript}</p>
            </div>
          </div>
        </div>
      )}

      {/* Evaluation feedback */}
      {evalScore > 0 && !recording && (
        <div className="max-w-md w-full mx-4 rounded-xl border border-zinc-200 px-4 py-3">
          <div className="flex items-center justify-between">
            <span className="text-sm text-zinc-600">AI 评分</span>
            <span className="text-lg font-bold text-zinc-900">{evalScore}/100</span>
          </div>
          {evalFeedback && <p className="text-xs text-zinc-400 mt-1">{evalFeedback}</p>}
        </div>
      )}

      {/* Mic button */}
      <div className="flex flex-col items-center gap-2 mt-4">
        {!recording ? (
          <button onClick={startRecord}
            className="w-16 h-16 rounded-full bg-zinc-900 hover:bg-zinc-800 text-white flex items-center justify-center shadow-lg active:scale-95 transition-all">
            <Mic size={24} />
          </button>
        ) : (
          <button onClick={stopRecord}
            className="w-16 h-16 rounded-full bg-red-500 hover:bg-red-600 text-white flex items-center justify-center shadow-lg animate-pulse active:scale-95 transition-all">
            <MicOff size={24} />
          </button>
        )}
        <p className="text-xs text-zinc-400">
          {recording ? '点击停止' : vstate === 'thinking' ? '分析中...' : '点击录音'}
        </p>
      </div>
    </div>
  )
}
