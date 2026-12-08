import { useEffect, useState, type FormEvent } from 'react'
import { ArrowRight, CheckCircle2, ClipboardCheck, FileText, RefreshCw, Search, UploadCloud } from 'lucide-react'
import type { AuthUser } from '../auth'
import type { Doc } from '../types'
import { CATEGORY_NAMES, categoryForTitle, subcategoriesFor } from '../documentCategories'
import ChangeImpactPanel from './ChangeImpactPanel'

const API = import.meta.env.VITE_API_URL ?? ''
type View = 'new' | 'list' | 'detail' | 'admin-list' | 'admin-detail' | 'legacy'
type RequestStatus = 'submitted' | 'in_review' | 'needs_changes' | 'rejected' | 'publishing' | 'publish_failed' | 'published' | 'withdrawn'
type RequestItem = {
  id: string; requester_id: string; title: string; reason: string; filename: string; file_type: string; sha256: string
  status: RequestStatus; version: number; decision_reason: string | null; published_document_id: string | null; published_document_status?: string | null
  suggested_source: string | null; suggested_department: string | null; suggested_effective_date: string | null
  suggested_category: string | null; suggested_subcategory: string | null
  confirmed_department: string | null; confirmed_effective_date: string | null; supersedes_document_id: string | null
  confirmed_access_scope: 'company' | 'department'; confirmed_access_department: string | null
  confirmed_category: string | null; confirmed_subcategory: string | null
  content_reviewer_id: string | null; content_reviewer_email?: string | null; content_reviewed: boolean
  ai_review_status: 'none' | 'current' | 'outdated'; preview?: string; created_at: string; updated_at: string
  events?: { previous_status: string | null; next_status: string; reason: string | null; created_at: string }[]
}
type AIReview = { status: 'none' | 'current' | 'outdated'; result: {
  summary: string; sources: { index: number; text: string; page: number | null; section: string | null }[]
  related_documents: { document_id: string; chunk_id: string; chunk_index: number; filename: string; excerpt: string }[]
  conflict_candidates: { request_excerpt: string; document_id: string; chunk_id: string; chunk_index: number; filename: string; published_excerpt: string; note: string }[]
  checklist: string[]; model: string; embedding_model: string; analyzed_at: string; request_version: number
} | null }
type LegacyDoc = { id: string; filename: string; title: string | null; department: string | null; access_scope: 'company' | 'department'; access_department: string | null; category: string | null; subcategory: string | null; effective_date: string | null; status: string; index_status: string; created_at: string; preview: string }

const STATUS: Record<RequestStatus, string> = {
  submitted: '접수', in_review: '검수 중', needs_changes: '보완 요청', rejected: '반려',
  publishing: '게시 준비 중', publish_failed: '처리 실패', published: '게시 완료', withdrawn: '철회',
}

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { credentials: 'include', ...options })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(typeof payload.detail === 'string' ? payload.detail : '요청을 처리하지 못했습니다. 다시 시도해 주세요.')
  return payload as T
}

function dateLabel(value: string) { return new Date(value).toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' }) }
function fileSizeLabel(bytes: number) { return bytes < 1024 * 1024 ? `${Math.max(1, Math.ceil(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB` }
function displayReason(item: RequestItem) {
  if (item.status === 'published' && item.reason === '관리자가 직접 올린 자료입니다. 공식성과 전 직원 공개 범위를 확인한 뒤 게시 여부를 결정해 주세요.') {
    return '관리자가 직접 제출하고 검수해 게시한 자료입니다.'
  }
  return item.reason
}
function requestHref(item: RequestItem, admin: boolean) { return admin ? `/admin/requests/${item.id}` : `/requests/${item.id}` }

function LegacyReviewCard({ doc, busy, active, busyAction, onPublish, onIndex, onExtract }: {
  doc: LegacyDoc; busy: boolean; active: boolean; busyAction: string | null
  onPublish: (doc: LegacyDoc, metadata: { title: string; department: string | null; access_scope: 'company' | 'department'; access_department: string | null; category: string; subcategory: string; effective_date: string | null }) => Promise<void>
  onIndex: (doc: LegacyDoc) => Promise<void>
  onExtract: (doc: LegacyDoc) => Promise<void>
}) {
  const [title, setTitle] = useState(doc.title || doc.filename)
  const [department, setDepartment] = useState(doc.department || '')
  const [accessScope, setAccessScope] = useState<'company' | 'department'>(doc.access_scope || 'company')
  const [accessDepartment, setAccessDepartment] = useState(doc.access_department || '')
  const [category, setCategory] = useState(doc.category || categoryForTitle(doc.title || doc.filename).category)
  const [subcategory, setSubcategory] = useState(doc.subcategory || categoryForTitle(doc.title || doc.filename).subcategory)
  const [effectiveDate, setEffectiveDate] = useState(doc.effective_date || '')
  const [confirmed, setConfirmed] = useState(false)
  return <article className="request-card request-legacy-item">
    <div className="request-list-item"><span className="request-status">재검토 필요</span><span className="request-list-main"><strong>{doc.filename}</strong><small>{doc.status} · 검색 {doc.index_status} · {dateLabel(doc.created_at)}</small></span></div>
    <div className="request-legacy-review">
      <details><summary>원문 미리보기와 파일 확인</summary><a href={`${API}/api/admin/legacy-documents/${doc.id}/file`}>원본 파일 내려받기</a><pre className="request-preview">{doc.preview || '추출된 텍스트가 없습니다.'}</pre></details>
      <div className="request-form-grid"><label>확정 제목 <input maxLength={255} value={title} onChange={event => setTitle(event.target.value)} /></label><label>확정 담당 부서 <input maxLength={100} value={department} onChange={event => setDepartment(event.target.value)} placeholder="확인 전이면 비워 두세요" /></label><label>큰 분류 <select value={category} onChange={event => { setCategory(event.target.value); setSubcategory('') }}><option value="">선택하세요</option>{CATEGORY_NAMES.map(name => <option key={name} value={name}>{name}</option>)}</select></label><label>하위 분류 <select value={subcategory} onChange={event => setSubcategory(event.target.value)} disabled={!category}><option value="">선택하세요</option>{subcategoriesFor(category).map(name => <option key={name} value={name}>{name}</option>)}</select></label><label>확정 시행일 <input type="date" value={effectiveDate} onChange={event => setEffectiveDate(event.target.value)} /></label></div>
      <div className="request-form-grid"><label>공개 범위 <select value={accessScope} onChange={event => setAccessScope(event.target.value as 'company' | 'department')}><option value="company">전 직원</option><option value="department">특정 부서</option></select></label>{accessScope === 'department' && <label>열람 가능한 부서 <input maxLength={100} value={accessDepartment} onChange={event => setAccessDepartment(event.target.value)} placeholder="예: 인사팀" /></label>}</div>
      <label className="request-check"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />이 문서의 원본·공식성과 선택한 공개 범위를 직접 확인했습니다.</label>
      <div className="request-action-row">{doc.status === 'failed' && <button type="button" className="button-secondary" disabled={busy} onClick={() => void onExtract(doc)}>{active && busyAction === 'extract-legacy' ? '원본 읽는 중…' : '원본 다시 읽기'}</button>}{doc.status === 'completed' && doc.index_status !== 'ready' && <button type="button" className="button-secondary" disabled={busy} onClick={() => void onIndex(doc)}>{active && busyAction === 'index-legacy' ? '검색 준비 중…' : '검색 준비 다시 시도'}</button>}<button type="button" className="button-primary" disabled={busy || !confirmed || !title.trim() || !category || !subcategory || accessScope === 'department' && !accessDepartment.trim() || doc.status !== 'completed' || doc.index_status !== 'ready'} onClick={() => void onPublish(doc, { title: title.trim(), department: department.trim() || null, access_scope: accessScope, access_department: accessScope === 'department' ? accessDepartment.trim() : null, category, subcategory, effective_date: effectiveDate || null })}>{active && busyAction === 'publish-legacy' ? '게시 처리 중…' : '문서함에 등록'}</button></div>
    </div>
  </article>
}

export default function DocumentRequestsPage({ view, user, documents, initialQuestion, onDocumentsChanged }: {
  view: View; user: AuthUser; documents: Doc[]; initialQuestion?: string; onDocumentsChanged?: () => Promise<unknown>
}) {
  const adminView = view.startsWith('admin-') || view === 'legacy'
  const detailView = view === 'detail' || view === 'admin-detail'
  const id = detailView ? window.location.pathname.split('/').at(-1) : null
  const [items, setItems] = useState<RequestItem[]>([])
  const [assignedReviews, setAssignedReviews] = useState<RequestItem[]>([])
  const [item, setItem] = useState<RequestItem | null>(null)
  const [legacy, setLegacy] = useState<LegacyDoc[]>([])
  const [review, setReview] = useState<AIReview | null>(null)
  const [loading, setLoading] = useState(view !== 'new')
  const [busy, setBusy] = useState(false)
  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [busyTargetId, setBusyTargetId] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [filter, setFilter] = useState('active')
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [reason, setReason] = useState(initialQuestion ? `관련 질문: ${initialQuestion}` : '')
  const [source, setSource] = useState('')
  const [department, setDepartment] = useState('')
  const [accessScope, setAccessScope] = useState<'company' | 'department'>('company')
  const [accessDepartment, setAccessDepartment] = useState('')
  const [category, setCategory] = useState('')
  const [subcategory, setSubcategory] = useState('')
  const [effectiveDate, setEffectiveDate] = useState('')
  const [decisionReason, setDecisionReason] = useState('')
  const [supersedesId, setSupersedesId] = useState('')
  const [changeReviewConfirmed, setChangeReviewConfirmed] = useState(false)
  const [replacementBusy, setReplacementBusy] = useState(false)
  const [reviewConfirmed, setReviewConfirmed] = useState(false)
  const [reviewerEmail, setReviewerEmail] = useState('')

  async function load(silent = false) {
    if (!silent) setLoading(true)
    setError('')
    try {
      if (view === 'list') {
        const [mine, assigned] = await Promise.all([api<RequestItem[]>('/api/document-requests'), api<RequestItem[]>('/api/content-reviews')])
        setItems(mine); setAssignedReviews(assigned)
      }
      if (view === 'admin-list') setItems(await api<RequestItem[]>('/api/admin/document-requests'))
      if (view === 'legacy') setLegacy(await api<LegacyDoc[]>('/api/admin/legacy-documents'))
      if (detailView && id) {
        const detailPath = adminView ? `/api/admin/document-requests/${id}` : `/api/document-requests/${id}`
        const [loaded, loadedReview] = await Promise.all([
          api<RequestItem>(detailPath),
          adminView ? api<AIReview>(`/api/admin/document-requests/${id}/ai-review`) : Promise.resolve(null),
        ])
        setItem(loaded)
        setTitle(loaded.title); setReason(loaded.reason); setSource(loaded.suggested_source ?? '')
        setDepartment(loaded.confirmed_department ?? loaded.suggested_department ?? '')
        setAccessScope(loaded.confirmed_access_scope || 'company')
        setAccessDepartment(loaded.confirmed_access_department || '')
        const suggested = categoryForTitle(loaded.title)
        setCategory(loaded.confirmed_category ?? loaded.suggested_category ?? suggested.category)
        setSubcategory(loaded.confirmed_subcategory ?? loaded.suggested_subcategory ?? suggested.subcategory)
        setEffectiveDate(loaded.confirmed_effective_date ?? loaded.suggested_effective_date ?? '')
        setSupersedesId(loaded.supersedes_document_id ?? '')
        if (adminView && loadedReview) setReview(loadedReview)
        if (loaded.status === 'published' && item?.status === 'publishing') await onDocumentsChanged?.()
      }
    } catch (cause) { setError(cause instanceof Error ? cause.message : '화면을 불러오지 못했습니다.') }
    finally { if (!silent) setLoading(false) }
  }

  useEffect(() => { if (view !== 'new') void load() }, [view, id])
  useEffect(() => {
    if (!detailView || item?.status !== 'publishing') return
    const timer = window.setInterval(() => { void load(true) }, 3000)
    return () => window.clearInterval(timer)
  }, [detailView, id, item?.status])

  async function chooseReplacement(previousDocumentId: string) {
    if (!item || previousDocumentId === supersedesId) return
    setReplacementBusy(true); setError(''); setNotice(''); setChangeReviewConfirmed(false)
    try {
      const updated = await api<RequestItem>(`/api/admin/document-requests/${item.id}/replacement`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ version: item.version, previous_document_id: previousDocumentId || null }),
      })
      setItem(current => current ? { ...current, ...updated } : updated)
      setSupersedesId(updated.supersedes_document_id ?? '')
      setNotice(previousDocumentId ? '대체 문서를 저장했습니다. 개정 영향을 분석해 주세요.' : '별도 신규 문서로 게시하도록 선택했습니다.')
    } catch (cause) { setError(cause instanceof Error ? cause.message : '대체 문서를 저장하지 못했습니다.') }
    finally { setReplacementBusy(false) }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file && view === 'new') { setError('PDF, DOCX, TXT 파일을 선택해 주세요.'); return }
    if (file && file.size > 20 * 1024 * 1024) { setError('파일은 20 MB 이하여야 합니다.'); return }
    setBusy(true); setBusyAction('submit'); setError('')
    try {
      const form = new FormData()
      if (file) form.set('file', file)
      form.set('title', title.trim()); form.set('reason', reason.trim())
      form.set('suggested_source', source.trim())
      form.set('suggested_department', department.trim())
      form.set('suggested_category', category)
      form.set('suggested_subcategory', subcategory)
      form.set('suggested_effective_date', effectiveDate)
      if (item) form.set('version', String(item.version))
      const result = await api<RequestItem>(item ? `/api/document-requests/${item.id}/resubmit` : '/api/document-requests', {
        method: 'POST', body: form,
      })
      window.location.assign(`/requests/${result.id}`)
    } catch (cause) { setError(cause instanceof Error ? cause.message : '등록 요청을 보내지 못했습니다.') }
    finally { setBusy(false); setBusyAction(null) }
  }

  async function act(action: 'withdraw' | 'start-review' | 'request-changes' | 'reject' | 'publish' | 'retry-publish') {
    if (!item) return
    setBusy(true); setBusyAction(action); setBusyTargetId(item.id); setError(''); setNotice('')
    try {
      const body: Record<string, unknown> = { version: item.version }
      if (action === 'request-changes' || action === 'reject') body.reason = decisionReason.trim()
      if (action === 'publish' || action === 'retry-publish') {
        if (action === 'publish' && !reviewConfirmed) throw new Error('원본·공식성·공개 범위를 직접 확인해 주세요.')
        if (!category || !subcategory) throw new Error('게시할 문서의 분류를 선택해 주세요.')
        body.category = category; body.subcategory = subcategory
      }
      if (action === 'publish') {
        if (supersedesId && !changeReviewConfirmed) throw new Error('개정 영향 분석과 원문 확인을 먼저 마쳐 주세요.')
        body.title = title.trim(); body.department = department.trim() || null
        if (accessScope === 'department' && !accessDepartment.trim()) throw new Error('열람 가능한 부서를 입력해 주세요.')
        body.access_scope = accessScope; body.access_department = accessScope === 'department' ? accessDepartment.trim() : null
        if (supersedesId && documents.find(doc => doc.id === supersedesId)?.access_scope === 'department' && !reviewConfirmed) throw new Error('기존 부서 제한 문서의 공개 범위를 확인해 주세요.')
        body.confirm_access_change = reviewConfirmed
        body.effective_date = effectiveDate || null
        body.supersedes_document_id = supersedesId || null
      }
      const prefix = action === 'withdraw' ? '/api/document-requests' : '/api/admin/document-requests'
      const result = await api<RequestItem>(`${prefix}/${item.id}/${action}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      const eventReason = action === 'request-changes' || action === 'reject' ? decisionReason.trim() : null
      setItem(current => current ? {
        ...current,
        ...result,
        published_document_status: result.status === 'published' ? 'published' : current.published_document_status,
        events: [...(current.events ?? []), {
          previous_status: current.status,
          next_status: result.status,
          reason: eventReason,
          created_at: result.updated_at,
        }],
      } : result)
      setNotice(action === 'publish' || action === 'retry-publish' ? result.status === 'publishing' ? '게시 작업을 시작했습니다. 완료 상태를 확인하는 중입니다.' : '문서함 게시가 완료됐습니다.' : '요청 상태를 변경했습니다.')
      if ((action === 'publish' || action === 'retry-publish') && result.status === 'published') void onDocumentsChanged?.()
    } catch (cause) { setError(cause instanceof Error ? cause.message : '처리하지 못했습니다.') }
    finally { setBusy(false); setBusyAction(null); setBusyTargetId(null) }
  }

  async function contentAction(action: 'assign-content-reviewer' | 'approve-content') {
    if (!item) return
    setBusy(true); setError(''); setNotice('')
    try {
      const path = action === 'assign-content-reviewer'
        ? `/api/admin/document-requests/${item.id}/assign-content-reviewer`
        : `/api/document-requests/${item.id}/approve-content`
      const updated = await api<RequestItem>(path, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ version: item.version, ...(action === 'assign-content-reviewer' ? { email: reviewerEmail.trim() } : {}) }),
      })
      setItem(current => current ? { ...current, ...updated,
        content_reviewer_email: action === 'assign-content-reviewer' ? reviewerEmail.trim() : current.content_reviewer_email,
      } : updated)
      setNotice(action === 'assign-content-reviewer' ? '업무 담당자에게 확인 요청을 보냈습니다.' : '내용 확인이 기록됐습니다.')
    } catch (cause) { setError(cause instanceof Error ? cause.message : '내용 확인을 처리하지 못했습니다.') }
    finally { setBusy(false) }
  }

  async function runReview() {
    if (!item) return
    setBusy(true); setBusyAction('review'); setBusyTargetId(item.id); setError(''); setNotice('')
    try {
      setReview(await api<AIReview>(`/api/admin/document-requests/${item.id}/ai-review`, { method: 'POST' }))
      setNotice('AI 검토 보조가 원문 근거를 정리했습니다. 최종 판단은 관리자가 해 주세요.')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'AI 검토를 완료하지 못했습니다.') }
    finally { setBusy(false); setBusyAction(null); setBusyTargetId(null) }
  }

  async function publishLegacy(doc: LegacyDoc, metadata: { title: string; department: string | null; access_scope: 'company' | 'department'; access_department: string | null; category: string; subcategory: string; effective_date: string | null }) {
    setBusy(true); setBusyAction('publish-legacy'); setBusyTargetId(doc.id); setError('')
    try {
      await api(`/api/admin/legacy-documents/${doc.id}/publish`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirm_reviewed: true, ...metadata }),
      })
      setNotice(`${doc.filename} 문서를 게시했습니다.`)
      setLegacy(current => current.filter(value => value.id !== doc.id))
      void onDocumentsChanged?.()
    } catch (cause) { setError(cause instanceof Error ? cause.message : '게시하지 못했습니다.') }
    finally { setBusy(false); setBusyAction(null); setBusyTargetId(null) }
  }

  async function indexLegacy(doc: LegacyDoc) {
    setBusy(true); setBusyAction('index-legacy'); setBusyTargetId(doc.id); setError('')
    try {
      const updated = await api<{ id: string; index_status: string }>(`/api/admin/legacy-documents/${doc.id}/index`, { method: 'POST' })
      setNotice(`${doc.filename} 문서의 검색 준비가 완료됐습니다.`)
      setLegacy(current => current.map(item => item.id === doc.id ? { ...item, index_status: updated.index_status } : item))
    } catch (cause) { setError(cause instanceof Error ? cause.message : '검색 준비를 완료하지 못했습니다.') }
    finally { setBusy(false); setBusyAction(null); setBusyTargetId(null) }
  }

  async function extractLegacy(doc: LegacyDoc) {
    setBusy(true); setBusyAction('extract-legacy'); setBusyTargetId(doc.id); setError('')
    try {
      const updated = await api<{ id: string; status: string; index_status: string }>(`/api/admin/legacy-documents/${doc.id}/extract`, { method: 'POST' })
      setNotice(`${doc.filename} 원본을 다시 읽었습니다. 검색 준비와 관리자 확인을 이어가 주세요.`)
      setLegacy(current => current.map(item => item.id === doc.id ? { ...item, status: updated.status, index_status: updated.index_status } : item))
    } catch (cause) { setError(cause instanceof Error ? cause.message : '원본을 다시 읽지 못했습니다.') }
    finally { setBusy(false); setBusyAction(null); setBusyTargetId(null) }
  }

  if (adminView && user.role !== 'admin') return <section className="request-page"><h1>접근할 수 없는 화면입니다.</h1><a href="/requests">내 요청으로 돌아가기</a></section>

  const active = items.filter(value => !['published', 'rejected', 'withdrawn'].includes(value.status))
  const shownItems = filter === 'active' ? active : filter === 'all' ? items : items.filter(value => value.status === filter)

  return <section className="request-page">
    <div className="request-page-head">
      <div><span className="section-overline">사내 문서 · 등록 흐름</span>
        <h1>{view === 'new' ? '문서 등록 요청' : view === 'list' ? '내 요청' : view === 'admin-list' ? '검수 대기함' : view === 'legacy' ? '기존 문서 재검토' : adminView ? '문서 검수' : '요청 상세'}</h1>
        <p>{view === 'new' ? '업무에 필요한 자료를 제안해 주세요. 관리자가 검수한 뒤 문서함에 게시합니다.' :
          view === 'admin-list' ? '직원이 보낸 자료의 공식성, 공개 범위와 시행일을 확인해 주세요.' :
          view === 'legacy' ? '기존 자료는 검수 완료로 간주하지 않습니다. 확인한 문서만 게시해 주세요.' :
          view === 'list' ? '요청이 어디까지 진행됐는지 확인하고, 필요한 보완을 이어갈 수 있어요.' :
          '요청 내용과 진행 이력을 확인할 수 있습니다.'}</p>
      </div>
      <div className="request-page-head-actions">
        {view !== 'new' && !adminView && <a className="button-primary" href="/requests/new"><UploadCloud size={17}/> 등록 요청</a>}
        {adminView && <a className="button-secondary" href="/admin/documents">게시 문서 관리</a>}
        {adminView && view !== 'legacy' && <a className="button-secondary" href="/admin/legacy-documents">기존 문서 재검토</a>}
      </div>
    </div>
    {error && <div className="request-alert error" role="alert">{error}</div>}
    {notice && <div className="request-alert success" role="status">{notice}</div>}
    {loading ? <div className="request-empty"><RefreshCw size={22}/> 요청을 불러오는 중입니다…</div> : null}

    {(view === 'new' || view === 'detail' && item?.status === 'needs_changes') && !loading && <div className="request-form-layout">
      <form className="request-card request-form" onSubmit={submit}>
        {view === 'detail' && <div className="request-alert">관리자 보완 요청: {item?.decision_reason}</div>}
        <label>문서 제목 <input required maxLength={255} value={title} onChange={event => setTitle(event.target.value)} placeholder="예: 2026 출장비 정산 지침" /></label>
        <label>등록 이유 <textarea required maxLength={2000} rows={4} value={reason} onChange={event => setReason(event.target.value)} placeholder="어떤 업무에서 왜 필요한 자료인가요?" /><small>예: 출장 숙박비 한도와 정산 증빙 기준을 확인할 자료가 필요합니다.</small></label>
        <label>파일 {view === 'new' ? '· 필수' : '· 변경할 때만 선택'}<input type="file" accept=".pdf,.docx,.txt" required={view === 'new'} onChange={event => setFile(event.target.files?.[0] ?? null)} />
          <small>{file ? `${file.name} · ${fileSizeLabel(file.size)}` : 'PDF, DOCX, TXT · 최대 20 MB'}</small></label>
        <div className="request-form-grid">
          <label>문서 출처 <input maxLength={255} value={source} onChange={event => setSource(event.target.value)} placeholder="예: 인사팀 공지" /></label>
          <label>담당 부서 후보 <input maxLength={100} value={department} onChange={event => setDepartment(event.target.value)} placeholder="예: 인사팀" /></label>
          <label>큰 분류 제안 <select value={category} onChange={event => { setCategory(event.target.value); setSubcategory('') }}><option value="">관리자가 결정</option>{CATEGORY_NAMES.map(name => <option key={name} value={name}>{name}</option>)}</select></label>
          <label>하위 분류 제안 <select value={subcategory} onChange={event => setSubcategory(event.target.value)} disabled={!category}><option value="">관리자가 결정</option>{subcategoriesFor(category).map(name => <option key={name} value={name}>{name}</option>)}</select></label>
          <label>시행일 후보 <input type="date" value={effectiveDate} onChange={event => setEffectiveDate(event.target.value)} /></label>
        </div>
        <p className="request-disclosure">분류·출처·담당 부서·시행일은 제안 정보입니다. 관리자가 게시 전에 확정합니다.</p>
        <button className="button-primary" type="submit" disabled={busy}>{busy ? '보내는 중…' : view === 'new' ? '등록 요청 보내기' : '보완 내용 다시 보내기'} <ArrowRight size={16}/></button>
      </form>
      <aside className="request-card request-side-note"><ClipboardCheck size={24}/><h2>게시까지의 과정</h2><ol><li>직원이 파일과 등록 이유를 보냅니다.</li><li>관리자가 공식성·공개 범위·시행일을 확인합니다.</li><li>검수 후 게시된 문서만 검색과 AI 답변에 사용됩니다.</li></ol><p>검수 중인 파일은 다른 직원에게 보이지 않습니다.</p></aside>
    </div>}

    {(view === 'list' || view === 'admin-list') && !loading && <>
      {view === 'list' && assignedReviews.length > 0 && <section className="request-card"><h2>내가 내용 확인할 문서</h2><p>원본을 열어 내용과 시행 기준을 확인한 뒤 승인해 주세요.</p><div className="request-list">{assignedReviews.map(value => <a className="request-list-item" key={value.id} href={`/requests/${value.id}`}><span className="request-status">{value.content_reviewed ? '확인 완료' : '확인 필요'}</span><span className="request-list-main"><strong>{value.title}</strong><small>{value.filename}</small></span><ArrowRight size={17}/></a>)}</div></section>}
      <div className="request-list-toolbar"><label>상태 보기 <select value={filter} onChange={event => setFilter(event.target.value)}><option value="active">진행 중</option><option value="all">전체</option><option value="submitted">접수</option><option value="in_review">검수 중</option><option value="needs_changes">보완 요청</option><option value="publish_failed">처리 실패</option><option value="published">게시 완료</option><option value="rejected">반려</option></select></label><span>{shownItems.length}건</span></div>
      {shownItems.length ? <div className="request-list">{shownItems.map(value => <a className="request-list-item" key={value.id} href={requestHref(value, adminView)}><span className={`request-status status-${value.status}`}>{STATUS[value.status]}</span><span className="request-list-main"><strong>{value.title}</strong><small><FileText size={13}/>{value.filename} · {dateLabel(value.created_at)}</small>{value.decision_reason && <em>{value.decision_reason}</em>}</span><ArrowRight size={17}/></a>)}</div> : <div className="request-empty"><FileText size={24}/><strong>{items.length ? '해당 상태의 요청이 없습니다.' : '아직 등록 요청이 없습니다.'}</strong><p>{adminView ? '새 요청이 접수되면 이곳에서 검수할 수 있습니다.' : '필요한 자료가 있다면 등록을 요청해 주세요.'}</p></div>}
    </>}

    {detailView && item && !loading && <div className="request-detail-layout">
      <div className="request-detail-main">
        <div className="request-card request-detail-summary"><span className={`request-status status-${item.status}`}>{STATUS[item.status]}</span><h2>{item.title}</h2><p>{displayReason(item)}</p><dl><div><dt>요청 파일</dt><dd><a href={`${API}/api/document-requests/${item.id}/file`}>{item.filename} 내려받기</a></dd></div><div><dt>접수일</dt><dd>{dateLabel(item.created_at)}</dd></div><div><dt>제안 출처</dt><dd>{item.suggested_source || '미입력'}</dd></div><div><dt>담당 부서 후보</dt><dd>{item.suggested_department || '미입력'}</dd></div><div><dt>시행일 후보</dt><dd>{item.suggested_effective_date || '미입력'}</dd></div></dl>{item.decision_reason && <div className="request-alert">{item.decision_reason}</div>}{item.published_document_id && item.published_document_status === 'published' && <a className="button-primary" href={`/documents/${item.published_document_id}`}>게시 문서 열기 <ArrowRight size={15}/></a>}{item.published_document_id && item.published_document_status && item.published_document_status !== 'published' && <div className="request-alert">이 요청으로 게시된 문서는 현재 공개되지 않습니다. 상태: {item.published_document_status === 'retired' ? '게시 중단' : item.published_document_status === 'superseded' ? '새 버전으로 대체' : '비공개'}</div>}</div>
        {item.suggested_category && <div className="request-card"><strong>제안된 문서 분류</strong><p>{item.suggested_category}{item.suggested_subcategory ? ` / ${item.suggested_subcategory}` : ''}</p></div>}
        {(adminView || item.content_reviewer_id === user.id) && <div className="request-card"><div className="request-section-heading"><h2>파일 내용 미리보기</h2><span>추출 텍스트 · 원본도 확인해 주세요</span></div>{item.file_type === 'pdf' && <p className="request-help">스캔된 페이지는 OCR로 읽습니다. 금액·날짜·조건을 원본 PDF와 대조한 뒤 게시해 주세요.</p>}<pre className="request-preview">{item.preview || '미리보기를 만들지 못했습니다.'}</pre></div>}
        {adminView && ['submitted', 'in_review'].includes(item.status) && <ChangeImpactPanel key={`${item.id}-${item.version}-${supersedesId}`} requestId={item.id} requestVersion={item.version} fileHash={item.sha256} previousDocumentId={supersedesId} documents={documents} selectionBusy={replacementBusy} onPreviousDocumentChange={chooseReplacement} onReviewChange={setChangeReviewConfirmed} />}
        {!adminView && item.content_reviewer_id === user.id && item.requester_id !== user.id && ['submitted', 'in_review'].includes(item.status) && <div className="request-card"><h2>업무 내용 확인</h2><p>원본 파일과 미리보기를 대조하고, 규정의 내용·예외·시행 기준을 확인해 주세요.</p><button className="button-primary" disabled={busy || item.content_reviewed} onClick={() => void contentAction('approve-content')}>{item.content_reviewed ? '내용 확인 완료' : '원본 확인 후 승인'}</button></div>}
        <div className="request-card"><h2>진행 이력</h2><ol className="request-timeline">{item.events?.map((row, index) => <li key={`${row.created_at}-${index}`}><strong>{STATUS[row.next_status as RequestStatus] ?? row.next_status}</strong><time>{dateLabel(row.created_at)}</time>{row.reason && <p>{row.reason}</p>}</li>)}</ol></div>
        {item.status === 'publishing' && <div className="request-card"><h2>게시 준비 중</h2><p>원문을 읽고 검색 구간을 만드는 중입니다. 이 화면에서 완료 상태를 자동으로 확인합니다. 완료 전에는 다른 직원에게 문서가 보이지 않습니다.</p></div>}
      </div>
      <aside className="request-detail-actions">
        {adminView && ['submitted', 'in_review', 'publish_failed'].includes(item.status) && <div className="request-card"><h2>게시 분류 확정</h2><p>자료실에서 직원이 찾을 위치를 지정해 주세요.</p><label>큰 분류 <select value={category} onChange={event => { setCategory(event.target.value); setSubcategory('') }}><option value="">선택하세요</option>{CATEGORY_NAMES.map(name => <option key={name} value={name}>{name}</option>)}</select></label><label>하위 분류 <select value={subcategory} onChange={event => setSubcategory(event.target.value)} disabled={!category}><option value="">선택하세요</option>{subcategoriesFor(category).map(name => <option key={name} value={name}>{name}</option>)}</select></label></div>}
        {adminView && ['submitted', 'in_review'].includes(item.status) && <>
          <div className="request-card"><div className="request-section-heading"><div><span className="section-overline">검토 보조</span><h2>AI가 찾아본 내용</h2></div></div><p>요약과 비슷한 문서는 참고 자료입니다. 원문을 직접 확인한 뒤 결정해 주세요.</p><button className="button-secondary" type="button" disabled={busy} onClick={() => void runReview()}><Search size={15}/>{busyAction === 'review' ? '분석 중…' : 'AI로 검토 보조'}</button>
            {review?.status === 'outdated' && <p className="request-disclosure">파일이 바뀌어 이전 분석입니다. 다시 분석해 주세요.</p>}
            {review?.status === 'current' && review.result && <div className="request-ai-result"><h3>요약 초안</h3><p>{review.result.summary || '근거를 충분히 확인하지 못해 요약을 표시하지 않습니다.'}</p>{review.result.sources.map(source => <blockquote key={source.index}>{source.section && <small>{source.section}</small>}{source.text}</blockquote>)}<h3>비슷한 게시 문서</h3>{review.result.related_documents.length ? <ul>{review.result.related_documents.map(related => <li key={related.chunk_id}><a href={`/documents/${related.document_id}#chunk-${related.chunk_index + 1}`}>{related.filename}</a><p>{related.excerpt}</p></li>)}</ul> : <p>가까운 문서를 찾지 못했습니다.</p>}{review.result.conflict_candidates?.length > 0 && <><h3>값이 다른 구간 · 확인 후보</h3><p>실제 충돌인지 여부는 적용 대상과 시행일을 확인해 판단해 주세요.</p>{review.result.conflict_candidates.map(candidate => <div key={candidate.chunk_id} className="request-conflict-candidate"><strong>요청 파일</strong><p>{candidate.request_excerpt}</p><strong><a href={`/documents/${candidate.document_id}#chunk-${candidate.chunk_index + 1}`}>{candidate.filename}</a></strong><p>{candidate.published_excerpt}</p></div>)}</>}<h3>관리자가 확인할 것</h3><ul>{review.result.checklist.map(value => <li key={value}>{value}</li>)}</ul></div>}
          </div>
          <div className="request-card"><h2>검수 결정</h2><label>확정 제목 <input maxLength={255} value={title} onChange={event => setTitle(event.target.value)} /></label><label>확정 담당 부서 <input maxLength={100} value={department} onChange={event => setDepartment(event.target.value)} placeholder="확인 전이면 비워 두세요" /></label><label>공개 범위 <select value={accessScope} onChange={event => setAccessScope(event.target.value as 'company' | 'department')}><option value="company">전 직원</option><option value="department">특정 부서</option></select></label>{accessScope === 'department' && <label>열람 가능한 부서 <input maxLength={100} value={accessDepartment} onChange={event => setAccessDepartment(event.target.value)} placeholder="예: 인사팀" /></label>}<label>확정 시행일 <input type="date" value={effectiveDate} onChange={event => setEffectiveDate(event.target.value)} /></label><label>업무 내용 담당자 이메일 <input type="email" value={reviewerEmail} onChange={event => setReviewerEmail(event.target.value)} placeholder="담당자의 가입된 이메일" /></label><button className="button-secondary" type="button" disabled={busy || !reviewerEmail.trim()} onClick={() => void contentAction('assign-content-reviewer')}>담당자 지정·재요청</button><small>{item.content_reviewer_id ? `${item.content_reviewer_email || '지정된 담당자'} · ${item.content_reviewed ? '원본 확인 완료' : '확인 대기'}` : '게시 관리자와 요청자 외의 담당자 계정을 지정해 주세요.'}</small><label className="request-check"><input type="checkbox" checked={reviewConfirmed} onChange={event => setReviewConfirmed(event.target.checked)} />원본의 공식성과 선택한 공개 범위를 직접 확인했습니다.</label><button className="button-primary" type="button" disabled={busy || replacementBusy || !reviewConfirmed || Boolean(supersedesId && !changeReviewConfirmed) || !title.trim() || accessScope === 'department' && !accessDepartment.trim()} onClick={() => void act('publish')}><CheckCircle2 size={16}/>{busyAction === 'publish' ? '게시 처리 중…' : '문서함에 등록'}</button><label>보완·반려 사유 <textarea rows={3} maxLength={2000} value={decisionReason} onChange={event => setDecisionReason(event.target.value)} placeholder="직원에게 전달할 내용을 적어 주세요" /></label><div className="request-action-row">{item.status === 'submitted' && <button className="button-secondary" disabled={busy} onClick={() => void act('start-review')}>{busyAction === 'start-review' ? '검수 시작 중…' : '검수 시작'}</button>}<button className="button-secondary" disabled={busy || decisionReason.trim().length < 3} onClick={() => void act('request-changes')}>{busyAction === 'request-changes' ? '보완 요청 중…' : '보완 요청'}</button><button className="button-secondary" disabled={busy || decisionReason.trim().length < 3} onClick={() => void act('reject')}>{busyAction === 'reject' ? '반려 처리 중…' : '반려'}</button></div></div>
        </>}
        {adminView && item.status === 'publish_failed' && <div className="request-card"><h2>게시 처리 실패</h2><p>요청 파일은 공개되지 않았습니다. 오류를 확인하고 다시 처리해 주세요.</p><button className="button-primary" disabled={busy} onClick={() => void act('retry-publish')}>{busyAction === 'retry-publish' ? '게시 다시 처리 중…' : '게시 다시 시도'}</button></div>}
        {!adminView && item.requester_id === user.id && ['submitted', 'in_review', 'needs_changes'].includes(item.status) && <div className="request-card"><h2>요청 관리</h2><p>게시 전에는 요청을 철회할 수 있습니다.</p><button className="button-secondary" disabled={busy} onClick={() => void act('withdraw')}>{busyAction === 'withdraw' ? '요청 철회 중…' : '요청 철회'}</button></div>}
      </aside>
    </div>}

    {view === 'legacy' && !loading && <><div className="request-list">{legacy.map(doc => <LegacyReviewCard key={doc.id} doc={doc} busy={busy} active={busyTargetId === doc.id} busyAction={busyAction} onPublish={publishLegacy} onIndex={indexLegacy} onExtract={extractLegacy} />)}</div>{legacy.length === 0 && <div className="request-empty">재검토할 기존 문서가 없습니다.</div>}</>}
  </section>
}
