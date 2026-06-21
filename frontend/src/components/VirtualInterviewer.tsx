'use client'

import { useEffect, useState, useRef } from 'react'

type State = 'idle' | 'speaking' | 'listening' | 'thinking'

interface Props {
  state: State
  message?: string
}

export default function VirtualInterviewer({ state, message }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [animFrame, setAnimFrame] = useState(0)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    let frame = 0
    let animId: number

    const draw = () => {
      const w = canvas.width
      const h = canvas.height
      const cx = w / 2
      const cy = h / 2
      const t = frame * 0.05

      ctx.clearRect(0, 0, w, h)

      // Background glow
      const glowAlpha = state === 'speaking' ? 0.08 + Math.sin(t * 3) * 0.04
        : state === 'listening' ? 0.05 + Math.sin(t * 2) * 0.03
        : 0.02
      const glowR = state === 'speaking' ? 80 : state === 'listening' ? 60 : 50
      const glowGradient = ctx.createRadialGradient(cx, cy, glowR * 0.6, cx, cy, glowR)
      glowGradient.addColorStop(0, state === 'listening' ? `rgba(59,130,246,${glowAlpha * 2})` : `rgba(0,0,0,${glowAlpha})`)
      glowGradient.addColorStop(1, 'rgba(0,0,0,0)')
      ctx.fillStyle = glowGradient
      ctx.beginPath(); ctx.arc(cx, cy, glowR, 0, Math.PI * 2); ctx.fill()

      // Head
      const headScale = 1 + (state === 'speaking' ? Math.sin(t * 4) * 0.015 : 0)
      ctx.fillStyle = '#1a1a1a'
      ctx.beginPath()
      ctx.arc(cx, cy - 4, 32 * headScale, 0, Math.PI * 2)
      ctx.fill()

      // Eyes
      const eyeY = cy - 10
      const blinkCycle = Math.sin(t * 0.7)
      const eyeH = blinkCycle > 0.85 ? 0.5 : 4

      // Left eye
      ctx.fillStyle = '#ffffff'
      ctx.beginPath()
      ctx.ellipse(cx - 9, eyeY, 5, eyeH, 0, 0, Math.PI * 2)
      ctx.fill()

      // Right eye
      ctx.beginPath()
      ctx.ellipse(cx + 9, eyeY, 5, eyeH, 0, 0, Math.PI * 2)
      ctx.fill()

      // Pupils
      if (eyeH > 1) {
        ctx.fillStyle = '#1a1a1a'
        const pupilOffX = state === 'thinking' ? Math.sin(t * 2) * 1.5 : 0
        ctx.beginPath(); ctx.arc(cx - 9 + pupilOffX, eyeY, 2.5, 0, Math.PI * 2); ctx.fill()
        ctx.beginPath(); ctx.arc(cx + 9 + pupilOffX, eyeY, 2.5, 0, Math.PI * 2); ctx.fill()
      }

      // Mouth
      ctx.strokeStyle = '#ffffff'
      ctx.lineWidth = 2
      ctx.lineCap = 'round'
      ctx.beginPath()
      if (state === 'speaking') {
        const mouthOpen = 3 + Math.abs(Math.sin(t * 5)) * 5
        ctx.ellipse(cx, cy + 16, 8, mouthOpen, 0, 0, Math.PI)
        ctx.fillStyle = '#ffffff'
        ctx.fill()
      } else if (state === 'listening') {
        ctx.arc(cx, cy + 16, 5, 0.1, Math.PI - 0.1)
        ctx.stroke()
      } else {
        ctx.arc(cx, cy + 18, 7, 0.1, Math.PI - 0.1)
        ctx.stroke()
      }

      // Torso
      ctx.fillStyle = '#1a1a1a'
      ctx.beginPath()
      ctx.moveTo(cx - 28, cy + 36)
      ctx.quadraticCurveTo(cx, cy + 42, cx + 28, cy + 36)
      ctx.lineTo(cx + 32, h + 2)
      ctx.quadraticCurveTo(cx, h - 4, cx - 32, h + 2)
      ctx.closePath()
      ctx.fill()

      // Indicator ring
      if (state === 'speaking') {
        ctx.strokeStyle = `rgba(0,0,0,${0.15 + Math.sin(t * 3) * 0.1})`
        ctx.lineWidth = 1.5
        ctx.beginPath()
        ctx.arc(cx, cy - 4, 42 + Math.sin(t * 3) * 3, 0, Math.PI * 2)
        ctx.stroke()
      }

      if (state === 'listening') {
        ctx.strokeStyle = `rgba(59,130,246,${0.2 + Math.sin(t * 2) * 0.1})`
        ctx.lineWidth = 2
        ctx.setLineDash([8, 4])
        ctx.lineDashOffset = -t * 20
        ctx.beginPath()
        ctx.arc(cx, cy - 4, 46, 0, Math.PI * 2)
        ctx.stroke()
        ctx.setLineDash([])
      }

      frame++
      setAnimFrame(frame)
      animId = requestAnimationFrame(draw)
    }

    draw()
    return () => cancelAnimationFrame(animId)
  }, [state])

  const statusText = {
    idle: '准备就绪',
    speaking: '正在提问...',
    listening: '正在聆听...',
    thinking: '思考中...',
  }[state]

  return (
    <div className="flex flex-col items-center gap-4">
      <div className="relative">
        <canvas ref={canvasRef} width={200} height={260} className="w-[200px] h-[260px]" />
      </div>
      <div className="text-center space-y-1">
        <p className="text-sm font-medium text-zinc-700">AI 面试官</p>
        <p className="text-xs text-zinc-400">{statusText}</p>
        {message && (
          <p className="text-sm text-zinc-600 max-w-xs leading-relaxed mt-2 bg-zinc-50 rounded-xl px-4 py-3">{message}</p>
        )}
      </div>
    </div>
  )
}
