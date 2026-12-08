import { useEffect, useState } from 'react'
import { ArrowRight, GitCompareArrows } from 'lucide-react'
import type { Doc } from '../types'

type Change = {
  kind: 'value_changed' | 'wording_changed' | 'review_required' | 'added' | 'removed'
  section: string | null; before: string | null; after: string | null
  before_index: number | null; after_index: number | null
  before_values: string[]; after_values: string[]
}
type Impact = {
  request_version: number; file_sha256: string; previous_document_id: string; previous_filename: string
  candidate_filename: string; total_changes: number; truncated: boolean; note: string; changes: Change[]
  guides: { id: string; title: string; steps: { index: number; title: string; timing: string }[] }[]
  questions?: QuestionImpact[]; manual_review_reason?: string | null
}
type VersionAnswer = { status: 'answered' | 'abstained' | 'unsupported'; answer: string; source: { index: number; section: string | null; quote: string } | null }
type QuestionImpact = { question: string; status: 'compared' | 'no_matching_change'; model: string; before: VersionAnswer | null; after: VersionAnswer | null; note: string }
type SavedImpact = { status: 'none' | 'outdated' | 'current'; analysis: Impact | null; reviewed_at: string | null }

const labels: Record<Change['kind'], string> = {
  value_changed: '수치 변경 후보', wording_changed: '문구 변경', review_required: '직접 확인 필요',
  added: '새 구간', removed: '삭제 구간',
}

export default function ChangeImpactPanel({ requestId, requestVersion, fileHash, previousDocumentId, documents, selectionBusy, onPreviousDocumentChange, onReviewChange }: {
  requestId: string; requestVersion: number; fileHash: string; previousDocumentId: string
  documents: Doc[]; selectionBusy: boolean; onPreviousDocumentChange: (id: string) => Promise<void>
  onReviewChange: (reviewed: boolean) => void
}) {
  const [impact, setImpact] = useState<Impact | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [question, setQuestion] = useState('')
  const [questionResult, setQuestionResult] = useState<QuestionImpact | null>(null)
  const [questionBusy, setQuestionBusy] = useState(false)
  const [questionError, setQuestionError] = useState('')
  const [reviewedAt, setReviewedAt] = useState<string | null>(null)
  const [manualReason, setManualReason] = useState('')
  const [confirmBusy, setConfirmBusy] = useState(false)
  const [savedOutdated, setSavedOutdated] = useState(false)
  const [originalChecked, setOriginalChecked] = useState(false)
  const current = impact?.request_version === requestVersion && impact.file_sha256 === fileHash && impact.previous_document_id === previousDocumentId

  useEffect(() => {
    let cancelled = false
    onReviewChange(false)
    setImpact(null); setReviewedAt(null); setQuestionResult(null); setSavedOutdated(false); setOriginalChecked(false); setError('')
    if (!previousDocumentId) return () => { cancelled = true }
    void fetch(`${import.meta.env.VITE_API_URL ?? ''}/api/admin/document-requests/${requestId}/change-impact/saved`, { credentials: 'include' })
      .then(async response => {
        if (!response.ok) throw new Error('저장된 개정 검토를 불러오지 못했습니다.')
        return response.json() as Promise<SavedImpact>
      })
      .then(saved => {
        if (cancelled) return
        setSavedOutdated(saved.status === 'outdated')
        if (saved.status === 'current' && saved.analysis?.previous_document_id === previousDocumentId) {
          setImpact(saved.analysis); setReviewedAt(saved.reviewed_at)
          setManualReason(saved.analysis.manual_review_reason || '')
          const lastQuestion = saved.analysis.questions?.at(-1)
          if (lastQuestion) { setQuestion(lastQuestion.question); setQuestionResult(lastQuestion) }
          onReviewChange(Boolean(saved.reviewed_at))
        }
      })
      .catch(cause => { if (!cancelled) setError(cause instanceof Error ? cause.message : '저장된 개정 검토를 불러오지 못했습니다.') })
    return () => { cancelled = true }
  }, [requestId, requestVersion, fileHash, previousDocumentId])

  async function analyze() {
    if (!previousDocumentId) return
    setBusy(true); setError(''); setImpact(null); setQuestionResult(null); setReviewedAt(null); setSavedOutdated(false); setOriginalChecked(false); onReviewChange(false)
    try {
      const response = await fetch(`${import.meta.env.VITE_API_URL ?? ''}/api/admin/document-requests/${requestId}/change-impact/analyze`, {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ version: requestVersion }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '개정 영향을 분석하지 못했습니다.')
      setImpact(body as Impact)
    } catch (cause) { setError(cause instanceof Error ? cause.message : '개정 영향을 분석하지 못했습니다.') }
    finally { setBusy(false) }
  }

  async function compareQuestion() {
    if (!current || !question.trim() || !impact) return
    setQuestionBusy(true); setQuestionError(''); setQuestionResult(null)
    try {
      const response = await fetch(`${import.meta.env.VITE_API_URL ?? ''}/api/admin/document-requests/${requestId}/change-impact/question`, {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ previous_document_id: previousDocumentId, request_version: requestVersion, file_sha256: fileHash, question: question.trim() }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '질문 영향을 비교하지 못했습니다.')
      setQuestionResult(body as QuestionImpact)
      setImpact(currentImpact => currentImpact ? { ...currentImpact, questions: [...(currentImpact.questions ?? []).filter(entry => entry.question !== question.trim()), body as QuestionImpact].slice(-5) } : currentImpact)
    } catch (cause) { setQuestionError(cause instanceof Error ? cause.message : '질문 영향을 비교하지 못했습니다.') }
    finally { setQuestionBusy(false) }
  }

  async function confirmReview() {
    if (!current || !impact) return
    setConfirmBusy(true); setError('')
    try {
      const response = await fetch(`${import.meta.env.VITE_API_URL ?? ''}/api/admin/document-requests/${requestId}/change-impact/confirm`, {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ version: requestVersion, manual_review_reason: manualReason.trim() || null }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '원문 확인을 저장하지 못했습니다.')
      setReviewedAt(body.reviewed_at as string); onReviewChange(true)
    } catch (cause) { setError(cause instanceof Error ? cause.message : '원문 확인을 저장하지 못했습니다.') }
    finally { setConfirmBusy(false) }
  }

  return <section className="request-card change-impact" aria-label="개정 영향 분석">
    <div className="request-section-heading"><div><span className="section-overline">개정 검토</span><h2>기존 규정에 미치는 영향</h2></div><GitCompareArrows size={20} aria-hidden="true" /></div>
    <p>기존 문서의 개정본이라면 대체 대상을 선택하고 변경 내용을 확인해 주세요.</p>
    <label className="change-impact-select">대체할 게시 문서
      <select value={previousDocumentId} disabled={selectionBusy || busy} onChange={event => void onPreviousDocumentChange(event.target.value)}>
        <option value="">대체하지 않음 · 별도 신규 문서</option>
        {documents.map(doc => <option key={doc.id} value={doc.id}>{doc.filename}</option>)}
      </select>
    </label>
    <button type="button" className="button-secondary" disabled={busy || selectionBusy || !previousDocumentId} onClick={() => void analyze()}>{busy ? '원문 비교 중…' : '개정 영향 분석'}</button>
    {savedOutdated && <p className="request-alert">요청 파일이나 검수 상태가 변경되어 이전 분석은 더 이상 유효하지 않습니다. 다시 분석해 주세요.</p>}
    {!previousDocumentId && <p className="request-disclosure">별도 신규 문서로 게시할 때는 개정 영향 분석이 필요하지 않습니다. 같은 규정의 개정본이면 반드시 기존 문서를 선택해 주세요.</p>}
    {error && <p className="request-alert error" role="alert">{error}</p>}
    {impact && !current && <p className="request-alert">요청이나 대체 대상이 바뀌었습니다. 다시 분석해 주세요.</p>}
    {impact && current && <div className="change-impact-results">
      <div className="change-impact-counts"><span><strong>{impact.total_changes}</strong>개 변경 후보</span><span><strong>{impact.guides.reduce((sum, guide) => sum + guide.steps.length, 0)}</strong>개 가이드 단계 영향</span></div>
      <p className="request-disclosure">{impact.note}{impact.truncated ? ' 긴 문서는 일부 구간만 표시했습니다. 원본 전체를 직접 대조해 주세요.' : ''}</p>
      {impact.changes.length === 0 && <p>추출된 구간에서 변경 후보를 찾지 못했습니다. 표·이미지·시행일은 원본에서 직접 확인해 주세요.</p>}
      <div className="change-impact-list">{impact.changes.map((change, index) => <article className="change-impact-item" key={`${change.before_index ?? 'new'}-${change.after_index ?? 'old'}-${index}`}>
        <div className="change-impact-item-head"><strong>{change.section || '제목 없는 구간'}</strong><span>{labels[change.kind]}</span></div>
        {(change.before_values.length > 0 || change.after_values.length > 0) && <p className="change-impact-values">{change.before_values.join(' · ') || '값 없음'} <ArrowRight size={14} aria-hidden="true" /> {change.after_values.join(' · ') || '값 없음'}</p>}
        <div className="change-impact-pair"><div><small>현재 게시 문서 · {change.before_index ? `구간 ${change.before_index}` : '없음'}</small><p>{change.before || '해당 구간 없음'}</p>{change.before_index && <a href={`/documents/${impact.previous_document_id}#chunk-${change.before_index}`}>게시 원문 열기 ↗</a>}</div><div><small>요청 파일 · {change.after_index ? `구간 ${change.after_index}` : '없음'}</small><p>{change.after || '해당 구간 없음'}</p>{change.after_index && <a href={`${import.meta.env.VITE_API_URL ?? ''}/api/document-requests/${requestId}/file`}>요청 원본 내려받기 ↗</a>}</div></div>
      </article>)}</div>
      {impact.guides.length > 0 && <div className="change-impact-guides"><h3>재확인할 업무 가이드</h3>{impact.guides.map(guide => <div key={guide.id}><strong>{guide.title}</strong><ul>{guide.steps.map(step => <li key={step.index}>{step.index}단계 · {step.title} · {step.timing}</li>)}</ul></div>)}</div>}
      <div className="change-impact-question">
        <h3>이 질문의 답은 어떻게 달라지나요?</h3>
        <p>변경된 구간만 각각 읽고 현재 게시 문서와 새 요청 파일의 답을 비교합니다. 로컬 Qwen 모델의 답은 원문 인용과 수치를 검증합니다.</p>
        <form onSubmit={event => { event.preventDefault(); void compareQuestion() }}><label htmlFor="impact-question">확인할 질문</label><div><input id="impact-question" value={question} maxLength={150} minLength={3} onChange={event => { setQuestion(event.target.value); setQuestionResult(null) }} placeholder="예: 수도권 숙박비 한도는 얼마인가요?" /><button className="button-secondary" disabled={questionBusy || impact.truncated || question.trim().length < 3}>{questionBusy ? '두 버전 확인 중…' : '답 비교'}</button></div></form>
        {(impact.questions?.length ?? 0) > 0 && <div className="change-impact-history"><small>저장된 질문 비교</small>{impact.questions?.map(entry => <button type="button" key={entry.question} onClick={() => { setQuestion(entry.question); setQuestionResult(entry) }}>{entry.question}</button>)}</div>}
        {questionError && <p className="request-alert error" role="alert">{questionError}</p>}
        {questionResult && <><p className="request-disclosure">{questionResult.note}</p>{questionResult.status === 'compared' && <div className="change-impact-pair">{([['현재 게시 버전', questionResult.before], ['새 버전 후보', questionResult.after]] as const).map(([label, answer]) => <div key={label}><small>{label}</small><p>{answer?.answer}</p>{answer?.source && <blockquote>구간 {answer.source.index} · {answer.source.section || '제목 없는 구간'}<br />“{answer.source.quote}”</blockquote>}</div>)}</div>}</>}
      </div>
      <div className="change-impact-confirm">
        <h3>원문 확인 기록</h3>
        {reviewedAt ? <p className="request-alert success">원문 확인 완료 · {new Date(reviewedAt).toLocaleString('ko-KR')} · 이 요청 버전의 개정 검토가 게시 조건을 충족합니다.</p> : <>
          <p>변경 후보와 게시 원문, 요청 원본의 수치·조건·시행일·적용 대상을 직접 대조해 주세요. 이 확인을 마쳐야 기존 문서를 대체 게시할 수 있습니다.</p>
          {impact.truncated && <label>전체 원본을 확인한 방법 <textarea rows={3} maxLength={500} value={manualReason} onChange={event => setManualReason(event.target.value)} placeholder="비교에서 생략된 구간까지 어떻게 확인했는지 20자 이상 적어 주세요." /></label>}
          <label className="request-check"><input type="checkbox" checked={originalChecked} onChange={event => setOriginalChecked(event.target.checked)} />게시 문서와 요청 파일의 원본을 직접 확인했습니다.</label>
          <button type="button" className="button-primary" disabled={confirmBusy || !originalChecked || impact.truncated && manualReason.trim().length < 20} onClick={() => void confirmReview()}>{confirmBusy ? '확인 저장 중…' : '개정 검토 확인 저장'}</button>
        </>}
      </div>
    </div>}
  </section>
}
