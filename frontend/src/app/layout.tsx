'use client'

import './globals.css'
import { useState } from 'react'
import Link from 'next/link'
import { FileText, Mic, Menu, X } from 'lucide-react'

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false)

  return (
    <html lang="zh-CN">
      <body className="bg-white text-zinc-900 antialiased">
        <nav className="border-b border-zinc-200 bg-white/80 backdrop-blur sticky top-0 z-50">
          <div className="max-w-6xl mx-auto px-6 h-14 flex items-center justify-between">
            <Link href="/" className="flex items-center gap-2.5 font-semibold text-lg text-zinc-900 tracking-tight">
              <span className="w-7 h-7 rounded-md bg-zinc-900 text-white flex items-center justify-center text-xs font-bold">CF</span>
              CareerForge
            </Link>

            <div className="hidden sm:flex items-center gap-1">
              <Link href="/resume" className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-sm text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 transition-colors">
                <FileText size={15} /> 简历优化
              </Link>
              <Link href="/interview" className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-sm text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 transition-colors">
                <Mic size={15} /> 面试模拟
              </Link>
            </div>

            <button className="sm:hidden p-2 -mr-2 rounded-lg hover:bg-zinc-100" onClick={() => setOpen(!open)}>
              {open ? <X size={18} /> : <Menu size={18} />}
            </button>
          </div>
          {open && (
            <div className="sm:hidden border-t border-zinc-200 px-6 py-3 flex flex-col gap-1 bg-white">
              <Link href="/resume" onClick={() => setOpen(false)} className="px-3 py-2 rounded-lg text-sm text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100">简历优化</Link>
              <Link href="/interview" onClick={() => setOpen(false)} className="px-3 py-2 rounded-lg text-sm text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100">面试模拟</Link>
            </div>
          )}
        </nav>
        <main className="max-w-6xl mx-auto px-6 py-8">{children}</main>
      </body>
    </html>
  )
}
