import { useEffect, useState } from 'react'
import { AlertCircle, ArrowRight, CheckCircle2, Clock3, FileText, RefreshCw, ShieldCheck } from 'lucide-react'

const API = import.meta.env.VITE_API_URL ?? ''
type RequestStatus = 'submitted' | 'in_review' | 'needs_changes' | 'rejected' | 'publishing' | 'publish_failed' | 'published' | 'withdrawn'
type RequestItem = {
  id: string; title: string; filename: string; status: RequestStatus; created_at: string; updated_at: string
}
type ManagedDocument = { publication_status: string }
type Feedback = { id: string; question: string; answer_excerpt: string; issue: string | null; status: string; resolution_note: string | null; sources: { document_id: string; filename: string; excerpt: string }[] }

const statusLabel: Record<RequestStatus, string> = {
  submitted: '접수', in_review: '검수 중', needs_changes: '보완 요청', rejected: '반려',
  publishing: '게시 준비 중', publish_failed: '처리 실패', published: '게시 완료', withdrawn: '철회',
}

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { credentials: 'include', cache: 'no-store', ...options })
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '관리자 정보를 불러오지 못했습니다.')
  return body as T
}

function dateLabel(value: string) {
  return new Date(value).toLocaleDateString('ko-KR', { month: 'long', day: 'numeric' })
}

export default function AdminHomePage() {
  const [requests, setRequests] = useState<RequestItem[]>([])
  const [documents, setDocuments] = useState<ManagedDocument[]>([])
  const [feedback, setFeedback] = useState<Feedback[]>([])
  const [feedbackNotes, setFeedbackNotes] = useState<Record<string, string>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [requestRows, documentRows, feedbackRows] = await Promise.all([
        api<RequestItem[]>('/api/admin/document-requests'),
        api<ManagedDocument[]>('/api/admin/documents'),
        api<Feedback[]>('/api/admin/answer-feedback'),
      ])
      setRequests(requestRows)
      setDocuments(documentRows)
      setFeedback(feedbackRows)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '관리자 정보를 불러오지 못했습니다.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void load() }, [])

  async function handleFeedback(id: string, status: 'reviewing' | 'resolved' | 'dismissed') {
    const note = feedbackNotes[id]?.trim()
    if (!note || note.length < 3) return
    try {
      await api(`/api/admin/answer-feedback/${id}/resolve`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status, note }),
      })
      setFeedback(rows => rows.map(row => row.id === id ? { ...row, status, resolution_note: note } : row))
    } catch (cause) { setError(cause instanceof Error ? cause.message : '신고를 처리하지 못했습니다.') }
  }

  const needsReview = requests.filter(item => item.status === 'submitted').length
  const inReview = requests.filter(item => item.status === 'in_review').length
  const attention = requests.filter(item => item.status === 'needs_changes' || item.status === 'publish_failed').length
  const published = documents.filter(item => item.publication_status === 'published').length
  const active = requests.filter(item => ['submitted', 'in_review', 'needs_changes', 'publishing', 'publish_failed'].includes(item.status)).slice(0, 5)
  const searchGaps = Array.from(feedback.filter(row => row.issue === 'no_result').reduce((groups, row) => {
    groups.set(row.question, (groups.get(row.question) ?? 0) + 1)
    return groups
  }, new Map<string, number>()), ([question, count]) => ({ question, count })).sort((a, b) => b.count - a.count)

  return <section className="admin-home request-page">
    <div className="admin-home-heading">
      <div>
        <span className="section-overline">문서담 · 관리자</span>
        <h1>관리자 작업 공간</h1>
        <p>직원이 요청한 자료를 검토하고, 승인된 문서만 사내 문서함에 게시합니다.</p>
      </div>
      <button className="button-secondary" type="button" disabled={loading} onClick={() => void load()}><RefreshCw size={14} /> 새로고침</button>
    </div>

    {error && <div className="request-alert error" role="alert"><AlertCircle size={16} />{error}</div>}

    <div className="admin-home-stats" aria-label="관리 현황">
      <a className="admin-home-stat waiting" href="/admin/requests">
        <span className="admin-home-stat-icon"><FileText size={17} /></span>
        <span className="admin-home-stat-copy"><strong>{loading ? '–' : needsReview}</strong><small>검수 대기</small></span>
        <ArrowRight size={15} />
      </a>
      <a className="admin-home-stat reviewing" href="/admin/requests">
        <span className="admin-home-stat-icon"><Clock3 size={17} /></span>
        <span className="admin-home-stat-copy"><strong>{loading ? '–' : inReview}</strong><small>검수 중</small></span>
        <ArrowRight size={15} />
      </a>
      <a className="admin-home-stat attention" href="/admin/requests">
        <span className="admin-home-stat-icon"><AlertCircle size={17} /></span>
        <span className="admin-home-stat-copy"><strong>{loading ? '–' : attention}</strong><small>보완·실패</small></span>
        <ArrowRight size={15} />
      </a>
      <a className="admin-home-stat published" href="/admin/documents">
        <span className="admin-home-stat-icon"><CheckCircle2 size={17} /></span>
        <span className="admin-home-stat-copy"><strong>{loading ? '–' : published}</strong><small>게시 중 문서</small></span>
        <ArrowRight size={15} />
      </a>
    </div>

    <div className="admin-home-grid">
      <section className="admin-home-panel">
        <div className="admin-home-panel-heading">
          <div><span className="section-overline">요청 처리</span><h2>최근 처리할 요청</h2></div>
          <a href="/admin/requests">검수 대기함 <ArrowRight size={14} /></a>
        </div>
        {loading ? <div className="request-empty"><RefreshCw size={20} />요청을 불러오는 중입니다.</div> : active.length ? <div className="admin-home-queue">
          {active.map(item => <a className="admin-home-queue-item" href={`/admin/requests/${item.id}`} key={item.id}>
            <span className={`request-status status-${item.status}`}>{statusLabel[item.status]}</span>
            <span className="admin-home-queue-copy"><strong>{item.title}</strong><small>{item.filename} · {dateLabel(item.updated_at || item.created_at)}</small></span>
            <ArrowRight size={16} />
          </a>)}
        </div> : <div className="admin-home-empty"><CheckCircle2 size={22} /><strong>처리할 요청이 없습니다</strong><p>새 문서 등록 요청이 접수되면 이 목록에 표시됩니다.</p></div>}
      </section>

      <aside className="admin-home-panel admin-home-guidance">
        <span className="admin-home-guidance-icon"><ShieldCheck size={18} /></span>
        <span className="section-overline">검수할 때 확인하세요</span>
        <h2>게시 전 확인 기준</h2>
        <ol>
          <li><strong>공식 원본인가요?</strong><span>작성 부서와 최신 버전을 확인합니다.</span></li>
          <li><strong>전 직원이 볼 수 있나요?</strong><span>개인정보와 제한 공개 내용이 없는지 살펴봅니다.</span></li>
          <li><strong>검색 준비가 끝났나요?</strong><span>AI 제안만으로 승인하지 말고 원문을 확인합니다.</span></li>
        </ol>
        <p>관리자가 게시를 결정하고 처리까지 성공해야 검색과 AI 답변에 반영됩니다.</p>
      </aside>
    </div>

    <section className="admin-home-panel" aria-label="답변 오류 신고">
      <div className="admin-home-panel-heading"><div><span className="section-overline">AI 답변 품질</span><h2>답변 오류 신고</h2></div><span>{feedback.filter(row => row.status !== 'resolved' && row.status !== 'dismissed').length}건 처리 중</span></div>
      {feedback.length ? feedback.map(row => <article className="request-card" key={row.id}>
        <strong>{row.question}</strong><p>{row.answer_excerpt}</p><small>신고 유형: {row.issue || '기타'} · {row.status === 'open' ? '접수' : row.status === 'reviewing' ? '검토 중' : row.status === 'resolved' ? '처리 완료' : '문제 없음'}</small>
        {row.sources.map(source => <p key={source.document_id}><a href={`/documents/${source.document_id}`}>{source.filename} 원문 보기</a> · {source.excerpt}</p>)}
        {row.resolution_note && <p>처리 기록: {row.resolution_note}</p>}
        <label>확인 내용·조치 <textarea rows={2} maxLength={1000} value={feedbackNotes[row.id] ?? ''} onChange={event => setFeedbackNotes(notes => ({ ...notes, [row.id]: event.target.value }))} placeholder="원문과 답변을 대조한 결과를 적어 주세요" /></label>
        <div className="request-action-row"><button className="button-secondary" disabled={!feedbackNotes[row.id]?.trim()} onClick={() => void handleFeedback(row.id, 'reviewing')}>검토 중</button><button className="button-primary" disabled={!feedbackNotes[row.id]?.trim()} onClick={() => void handleFeedback(row.id, 'resolved')}>조치 완료</button><button className="button-secondary" disabled={!feedbackNotes[row.id]?.trim()} onClick={() => void handleFeedback(row.id, 'dismissed')}>문제 없음</button></div>
      </article>) : <p>접수된 답변 오류 신고가 없습니다.</p>}
    </section>
    <section className="admin-home-panel" aria-label="답을 찾지 못한 질문"><div className="admin-home-panel-heading"><h2>답을 찾지 못한 질문</h2><span>{searchGaps.length}종류</span></div>{searchGaps.length ? <ul>{searchGaps.slice(0, 20).map(item => <li key={item.question}>{item.question} · {item.count}회 신고</li>)}</ul> : <p>직원이 신고한 검색 실패가 없습니다.</p>}<small>신고한 질문만 집계합니다. 모든 검색 기록을 수집하지 않습니다.</small></section>

    <nav className="admin-home-links" aria-label="관리자 메뉴">
      <a href="/admin/requests"><span><FileText size={17} /></span><strong>문서 검수</strong><small>요청 파일 확인, 보완 요청, 반려와 게시</small><ArrowRight size={15} /></a>
      <a href="/admin/documents"><span><CheckCircle2 size={17} /></span><strong>게시 문서 관리</strong><small>공개 상태 확인, 게시 중단과 복원</small><ArrowRight size={15} /></a>
      <a href="/admin/legacy-documents"><span><RefreshCw size={17} /></span><strong>기존 문서 재검토</strong><small>개편 전 자료를 확인한 뒤 게시</small><ArrowRight size={15} /></a>
    </nav>
  </section>
}
