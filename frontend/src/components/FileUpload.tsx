'use client'

import { useState, DragEvent } from 'react'
import { Upload, FileText, Loader2, AlertCircle } from 'lucide-react'

interface Props {
  label: string
  accept?: string
  onTextExtracted: (text: string) => void
  currentText?: string
}

export default function FileUpload({ label, accept = '.pdf,.docx,.txt', onTextExtracted, currentText }: Props) {
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(false)
  const [filename, setFilename] = useState('')
  const [error, setError] = useState('')

  const processFile = async (file: File) => {
    setError('')
    setFilename(file.name)
    setLoading(true)

    if (file.name.endsWith('.txt') || file.name.endsWith('.md')) {
      const reader = new FileReader()
      reader.onload = () => { onTextExtracted(reader.result as string); setLoading(false) }
      reader.onerror = () => { setError('读取失败'); setLoading(false) }
      reader.readAsText(file)
      return
    }

    try {
      const fd = new FormData(); fd.append('file', file)
      const res = await fetch('/api/upload', { method: 'POST', body: fd })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || `服务器错误 (${res.status})`)
      if (!data.text) throw new Error('解析结果为空')
      onTextExtracted(data.text)
    } catch (e: any) {
      setError(e.message || '网络错误')
      setFilename('')
    } finally { setLoading(false) }
  }

  const handleDrop = (e: DragEvent) => { e.preventDefault(); setDragging(false); const f = e.dataTransfer.files[0]; if (f) processFile(f) }
  const handleInput = (e: React.ChangeEvent<HTMLInputElement>) => { const f = e.target.files?.[0]; if (f) processFile(f) }

  return (
    <div>
      <label className="text-sm text-zinc-500 mb-1.5 block">{label}</label>

      <div
        onDragOver={e => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`relative border-2 border-dashed rounded-xl p-6 text-center transition-colors cursor-pointer
          ${dragging ? 'border-zinc-400 bg-zinc-50' : 'border-zinc-200 hover:border-zinc-300 bg-white'}
          ${filename ? 'border-zinc-300 bg-zinc-50' : ''}`}
      >
        <input type="file" accept={accept} onChange={handleInput} className="absolute inset-0 opacity-0 cursor-pointer" />

        {loading ? (
          <div className="flex flex-col items-center gap-2">
            <Loader2 className="animate-spin text-zinc-400" size={24} />
            <span className="text-sm text-zinc-400">解析中...</span>
            <span className="text-xs text-zinc-300">{filename}</span>
          </div>
        ) : filename ? (
          <div className="flex flex-col items-center gap-1.5">
            <FileText size={24} className="text-zinc-400" />
            <span className="text-sm text-zinc-600">{filename}</span>
            <span className="text-xs text-zinc-300">点击或拖拽替换</span>
            <button onClick={(e) => { e.stopPropagation(); setFilename(''); onTextExtracted('') }}
              className="text-xs text-zinc-400 hover:text-red-500 underline mt-1">清除</button>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-1.5 text-zinc-300">
            <Upload size={24} className={dragging ? 'text-zinc-600' : ''} />
            <span className="text-sm">拖拽文件或点击上传</span>
            <span className="text-xs">PDF / Word / TXT</span>
          </div>
        )}
      </div>

      {error && <div className="flex items-center gap-1.5 mt-1.5 text-red-500 text-xs"><AlertCircle size={12} /> {error}</div>}

      {filename && currentText !== undefined && (
        <textarea value={currentText} onChange={e => onTextExtracted(e.target.value)}
          rows={8}
          className="mt-2 w-full border border-zinc-200 rounded-xl px-4 py-3 text-sm placeholder:text-zinc-300 focus:border-zinc-400 transition-colors resize-none"
        />
      )}
    </div>
  )
}
