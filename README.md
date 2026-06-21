# CareerForge AI

基于多智能体协作的一站式 AI 求职赋能平台。双管线：简历优化 + 模拟面试。

## 技术栈

| 层 | 技术 |
|------|------|
| Agent 编排 | LangGraph StateGraph + LangChain |
| LLM | 通义千问 Qwen (DashScope API) |
| RAG | ChromaDB + DashScope Embedding + 混合检索 (Dense + Sparse + RRF) |
| ASR | Whisper (faster-whisper, 本地推理) |
| TTS | Edge TTS (免费) |
| 后端 | FastAPI + WebSocket |
| 前端 | Next.js 14 + TypeScript + Tailwind CSS |

## 快速开始

### 1. 环境

- Python 3.11+
- Node.js 18+
- Windows / Mac / Linux

### 2. 安装后端

```bash
cd CareerForge
python -m venv .venv
source .venv/Scripts/activate     # Windows Git Bash
# source .venv/bin/activate       # Mac/Linux

pip install -r backend/requirements.txt
```

### 3. 配置

复制 `.env.example` 为 `.env`，填入 DashScope API Key：

```bash
cp .env.example .env
```

编辑 `.env`：

```
DASHSCOPE_API_KEY=sk-xxxxxxxx
LLM_PROVIDER=dashscope
```

### 4. 构建 RAG 知识库

```bash
python scripts/build_knowledge_base.py
```

### 5. 启动后端

```bash
python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8080
```

API 文档：`http://localhost:8080/docs`

### 6. 启动前端

```bash
cd frontend
npm install
npx next dev -p 3000
```

打开 `http://localhost:3000`

### 7. 启用语音功能（可选）

```bash
pip install faster-whisper edge-tts
```

首次运行会自动下载 Whisper 模型 (~140MB)。

## 项目结构

```
CareerForge/
├── backend/
│   ├── api/                 # FastAPI 路由 + WebSocket
│   │   ├── main.py
│   │   └── routes/
│   │       ├── resume.py    # 简历优化 API
│   │       └── interview.py # 面试模拟 API + 语音 WebSocket
│   ├── agents/              # 8 个专用 Agent
│   │   ├── orchestrator.py          # 全局编排器
│   │   ├── resume_parser.py         # 简历解析
│   │   ├── jd_analyzer.py           # JD 分析
│   │   ├── rag_retriever.py         # RAG 检索
│   │   ├── resume_critic.py         # 差距分析
│   │   ├── resume_rewriter.py       # 简历重写
│   │   ├── fact_checker.py          # 事实校验
│   │   ├── question_generator.py    # 面试出题
│   │   ├── interview_evaluator.py   # 作答评分
│   │   └── diagnostic_agent.py      # 诊断报告
│   ├── graph/               # LangGraph 状态图
│   │   ├── state.py
│   │   ├── resume_graph.py          # 简历优化管线
│   │   └── interview_graph.py       # 面试模拟管线
│   ├── rag/                 # RAG 系统
│   │   ├── chunker.py               # 语义分块器
│   │   ├── retriever.py             # 混合检索器
│   │   └── reranker.py              # 重排序器
│   ├── speech/              # 语音模块
│   │   └── asr.py                   # Whisper ASR + TTS
│   ├── models/              # Pydantic 数据模型
│   └── utils/               # 工具
├── frontend/                # Next.js 前端
│   └── src/
│       ├── app/
│       │   ├── page.tsx             # 首页
│       │   ├── resume/page.tsx      # 简历工作台
│       │   ├── interview/page.tsx   # 文字面试
│       │   ├── interview/voice/page.tsx  # 语音面试
│       │   └── api/upload/route.ts  # 文件上传代理
│       └── components/
│           ├── FileUpload.tsx        # 拖拽上传组件
│           └── VirtualInterviewer.tsx # 虚拟面试官
├── data/
│   ├── knowledge_base/      # RAG 知识文档
│   ├── vectordb/            # ChromaDB 向量库
│   ├── sample_resumes/      # 示例简历
│   └── sample_jds/          # 示例 JD
├── scripts/
│   └── build_knowledge_base.py
├── .env.example
└── README.md
```

## API 端点

| 接口 | 说明 |
|------|------|
| `GET /health` | 健康检查 |
| `POST /api/resume/upload` | 上传简历文件 (PDF/Word/TXT) |
| `POST /api/resume/optimize` | 简历优化（返回差距分析 + 重写结果） |
| `POST /api/resume/optimize/{id}/feedback` | 用户反馈 (approve/revise) |
| `GET /api/resume/session/{id}` | 查询简历会话 |
| `POST /api/interview/start` | 开始面试（返回第一题） |
| `POST /api/interview/answer` | 提交回答（返回评分 + 下一题） |
| `GET /api/interview/session/{id}` | 查询面试会话 |
| `WS /api/interview/ws/voice/{id}` | 语音面试 WebSocket |
| `GET /api/tts?text=...` | 文字转语音 |

## 面试子系统

### 文字面试

`http://localhost:3000/interview`

ELO 自适应出题 → 五维度 Rubric 评分 → 诊断报告

### 语音面试

`http://localhost:3000/interview/voice`

虚拟面试官 (Canvas 动画) + Whisper 语音识别 + TTS 语音播报 + WebSocket 实时通信

## 简历优化子系统

`http://localhost:3000/resume`

解析简历 → JD 分析 → RAG 知识检索 → 差距分析 → 重写 → 事实校验 → 人工审核

## 配置项

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `LLM_PROVIDER` | dashscope | LLM 提供方 |
| `DASHSCOPE_API_KEY` | — | 阿里云 DashScope Key |
| `QWEN_MODEL` | qwen-plus | 主力模型 |
| `QWEN_FAST_MODEL` | qwen-turbo | 快速模型 |
| `ASR_MODEL` | base | Whisper 模型大小 |
| `TTS_MODEL` | edgetts | TTS 引擎 |
| `RAG_TOP_K` | 10 | 检索返回数量 |
| `ELO_INITIAL_RATING` | 1500 | 面试 ELO 初始分 |
