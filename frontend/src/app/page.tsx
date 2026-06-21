'use client'

import Link from 'next/link'
import { FileText, Mic, ArrowRight } from 'lucide-react'

export default function Home() {
  return (
    <div className="flex flex-col items-center justify-center min-h-[80vh] text-center gap-10">
      <div className="space-y-3 max-w-lg">
        <h1 className="text-4xl font-bold tracking-tight text-zinc-900">
          AI 求职赋能平台
        </h1>
        <p className="text-zinc-500 leading-relaxed">
          基于多智能体协作的智能求职助手。上传简历获取专业优化建议，
          进入模拟面试训练提升面试能力。
        </p>
      </div>

      <div className="grid sm:grid-cols-2 gap-4 w-full max-w-xl">
        <Link href="/resume"
          className="group p-8 rounded-2xl border border-zinc-200 hover:border-zinc-300 hover:shadow-sm bg-white transition-all text-left"
        >
          <div className="w-10 h-10 rounded-xl bg-zinc-900 flex items-center justify-center mb-5">
            <FileText size={20} className="text-white" />
          </div>
          <h2 className="text-lg font-semibold mb-2 flex items-center gap-2 text-zinc-900">
            简历优化
            <ArrowRight size={14} className="opacity-0 group-hover:opacity-100 -translate-x-1 group-hover:translate-x-0 transition-all" />
          </h2>
          <p className="text-sm text-zinc-400 leading-relaxed">
            上传简历与职位描述，AI 分析匹配度并给出针对性修改建议
          </p>
        </Link>

        <Link href="/interview"
          className="group p-8 rounded-2xl border border-zinc-200 hover:border-zinc-300 hover:shadow-sm bg-white transition-all text-left"
        >
          <div className="w-10 h-10 rounded-xl bg-zinc-900 flex items-center justify-center mb-5">
            <Mic size={20} className="text-white" />
          </div>
          <h2 className="text-lg font-semibold mb-2 flex items-center gap-2 text-zinc-900">
            面试模拟
            <ArrowRight size={14} className="opacity-0 group-hover:opacity-100 -translate-x-1 group-hover:translate-x-0 transition-all" />
          </h2>
          <p className="text-sm text-zinc-400 leading-relaxed">
            AI 面试官根据岗位出题，多维评分并生成诊断报告
          </p>
        </Link>
      </div>
    </div>
  )
}
