import { NextRequest, NextResponse } from 'next/server'

export async function POST(req: NextRequest) {
  const formData = await req.formData()
  const file = formData.get('file')
  if (!file || typeof file === 'string') {
    return NextResponse.json({ error: 'No file' }, { status: 400 })
  }

  const backendForm = new FormData()
  // @ts-ignore
  backendForm.append('file', file, file.name)

  const res = await fetch('http://127.0.0.1:8080/api/resume/upload', {
    method: 'POST',
    body: backendForm,
  })

  const data = await res.json()
  return NextResponse.json(data, { status: res.status })
}
