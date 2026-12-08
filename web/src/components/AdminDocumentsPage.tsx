import { useEffect, useState } from 'react'
import { ArrowRight, FileText, RefreshCw } from 'lucide-react'
import { CATEGORY_NAMES, subcategoriesFor } from '../documentCategories'

const API = import.meta.env.VITE_API_URL ?? ''

type ManagedDocument = {
  id: string; filename: string; title: string | null; department: string | null; category: string | null; subcategory: string | null
  access_scope: 'company' | 'department'; access_department: string | null
  effective_date: string | null; status: string; index_status: string
  publication_status: string; source_request_id: string | null; supersedes_document_id?: string | null; created_at: string
}
type ManagedUser = { id: string; display_name: string; email: string | null; role: 'admin' | 'member'; department: string | null; is_active: boolean }

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { credentials: 'include', ...options })
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '문서 상태를 변경하지 못했습니다.')
  return body as T
}

const statusLabel: Record<string, string> = {
  published: '게시 중', retired: '게시 중단', superseded: '이전 버전', legacy_review: '재검토 필요', processing: '처리 중',
}

function CategoryEditor({ doc, busy, saving, onSave }: { doc: ManagedDocument; busy: boolean; saving: boolean; onSave: (doc: ManagedDocument, category: string, subcategory: string) => void }) {
  const [category, setCategory] = useState(doc.category || '')
  const [subcategory, setSubcategory] = useState(doc.subcategory || '')
  useEffect(() => { setCategory(doc.category || ''); setSubcategory(doc.subcategory || '') }, [doc.category, doc.subcategory])
  return <div className="admin-category-editor">
    <label>큰 분류 <select value={category} disabled={busy} onChange={event => { setCategory(event.target.value); setSubcategory('') }}><option value="">선택하세요</option>{CATEGORY_NAMES.map(name => <option key={name} value={name}>{name}</option>)}</select></label>
    <label>하위 분류 <select value={subcategory} disabled={busy || !category} onChange={event => setSubcategory(event.target.value)}><option value="">선택하세요</option>{subcategoriesFor(category).map(name => <option key={name} value={name}>{name}</option>)}</select></label>
    <button className="button-secondary" type="button" disabled={busy || !category || !subcategory || category === doc.category && subcategory === doc.subcategory} onClick={() => onSave(doc, category, subcategory)}>{saving ? '저장 중…' : '분류 저장'}</button>
  </div>
}

function MetadataEditor({ doc, busy, onSave }: { doc: ManagedDocument; busy: boolean; onSave: (doc: ManagedDocument, department: string, effectiveDate: string) => void }) {
  const [department, setDepartment] = useState(doc.department || '')
  const [effectiveDate, setEffectiveDate] = useState(doc.effective_date || '')
  useEffect(() => { setDepartment(doc.department || ''); setEffectiveDate(doc.effective_date || '') }, [doc.department, doc.effective_date])
  const changed = department.trim() !== (doc.department || '') || effectiveDate !== (doc.effective_date || '')
  return <div className="admin-category-editor">
    <label>담당 부서 <input maxLength={100} value={department} disabled={busy} onChange={event => setDepartment(event.target.value)} placeholder="원문의 담당 부서" /></label>
    <label>시행일 <input type="date" value={effectiveDate} disabled={busy} onChange={event => setEffectiveDate(event.target.value)} /></label>
    <button className="button-secondary" type="button" disabled={busy || !department.trim() || !effectiveDate || !changed} onClick={() => onSave(doc, department.trim(), effectiveDate)}>정보 저장</button>
  </div>
}

function AccessEditor({ doc, busy, onSave }: { doc: ManagedDocument; busy: boolean; onSave: (doc: ManagedDocument, scope: 'company' | 'department', department: string | null) => void }) {
  const [scope, setScope] = useState<'company' | 'department'>(doc.access_scope)
  const [department, setDepartment] = useState(doc.access_department || '')
  useEffect(() => { setScope(doc.access_scope); setDepartment(doc.access_department || '') }, [doc.access_scope, doc.access_department])
  return <div className="admin-category-editor"><label>열람 범위 <select value={scope} disabled={busy} onChange={event => setScope(event.target.value as 'company' | 'department')}><option value="company">전 직원</option><option value="department">특정 부서</option></select></label>{scope === 'department' && <label>열람 부서 <input maxLength={100} value={department} disabled={busy} onChange={event => setDepartment(event.target.value)} placeholder="예: 인사팀"/></label>}<button className="button-secondary" type="button" disabled={busy || scope === 'department' && !department.trim() || scope === doc.access_scope && (scope === 'company' || department.trim() === doc.access_department)} onClick={() => onSave(doc, scope, scope === 'department' ? department.trim() : null)}>범위 저장</button></div>
}

function UserDepartmentEditor({ user, busy, onSave }: { user: ManagedUser; busy: boolean; onSave: (user: ManagedUser, department: string | null) => void }) {
  const [department, setDepartment] = useState(user.department || '')
  useEffect(() => setDepartment(user.department || ''), [user.department])
  return <div className="admin-person-row"><div><strong>{user.display_name}</strong><small>{user.email || '이메일 없음'} · {user.role === 'admin' ? '관리자' : '직원'}{!user.is_active ? ' · 비활성' : ''}</small></div><label>소속 부서 <input maxLength={100} value={department} disabled={busy} onChange={event => setDepartment(event.target.value)} placeholder="미지정 · 전사 문서만 열람" /></label><button className="button-secondary" type="button" disabled={busy || (department.trim() || null) === user.department} onClick={() => onSave(user, department.trim() || null)}>저장</button></div>
}

export default function AdminDocumentsPage({ onDocumentsChanged }: { onDocumentsChanged?: () => Promise<unknown> }) {
  const [documents, setDocuments] = useState<ManagedDocument[]>([])
  const [users, setUsers] = useState<ManagedUser[]>([])
  const [filter, setFilter] = useState('published')
  const [page, setPage] = useState(1)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [busyAction, setBusyAction] = useState<'retire' | 'restore' | 'index' | 'category' | 'metadata' | 'access' | 'department' | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [comparisons, setComparisons] = useState<Record<string, { changes: string[]; truncated: boolean; note: string }>>({})

  async function load() {
    setLoading(true); setError('')
    try { const [docs, people] = await Promise.all([api<ManagedDocument[]>('/api/admin/documents'), api<{ items: ManagedUser[] }>('/api/admin/users')]); setDocuments(docs); setUsers(people.items) }
    catch (cause) { setError(cause instanceof Error ? cause.message : '문서 목록을 불러오지 못했습니다.') }
    finally { setLoading(false) }
  }

  useEffect(() => { void load() }, [])

  async function compare(doc: ManagedDocument) {
    try {
      const result = await api<{ changes: string[]; truncated: boolean; note: string }>(`/api/admin/documents/${doc.id}/comparison`)
      setComparisons(current => ({ ...current, [doc.id]: result }))
    } catch (cause) { setError(cause instanceof Error ? cause.message : '개정 내용을 비교하지 못했습니다.') }
  }

  async function change(doc: ManagedDocument, action: 'retire' | 'restore' | 'index') {
    setBusyId(doc.id); setBusyAction(action); setError(''); setNotice('')
    try {
      const path = action === 'index' ? `/api/documents/${doc.id}/index` : `/api/admin/documents/${doc.id}/${action}`
      const updated = await api<Partial<ManagedDocument> & { id: string }>(path, { method: 'POST' })
      setDocuments(current => current.map(item => item.id === doc.id ? { ...item, ...updated } : item))
      setNotice(action === 'retire' ? `${doc.title || doc.filename} 게시를 중단했습니다. 필요하면 복원할 수 있습니다.` :
        action === 'restore' ? `${doc.title || doc.filename} 문서를 다시 게시했습니다.` : '검색 준비가 완료됐습니다.')
      void onDocumentsChanged?.()
    } catch (cause) { setError(cause instanceof Error ? cause.message : '처리하지 못했습니다.') }
    finally { setBusyId(null); setBusyAction(null) }
  }

  async function saveCategory(doc: ManagedDocument, category: string, subcategory: string) {
    setBusyId(doc.id); setBusyAction('category'); setError(''); setNotice('')
    try {
      const updated = await api<{ id: string; category: string; subcategory: string }>(`/api/admin/documents/${doc.id}/category`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ category, subcategory }) })
      setDocuments(current => current.map(item => item.id === doc.id ? { ...item, category: updated.category, subcategory: updated.subcategory } : item))
      setNotice(`${doc.title || doc.filename} 분류를 ${category} / ${subcategory}(으)로 저장했습니다.`)
      void onDocumentsChanged?.()
    } catch (cause) { setError(cause instanceof Error ? cause.message : '분류를 저장하지 못했습니다.') }
    finally { setBusyId(null); setBusyAction(null) }
  }

  async function saveMetadata(doc: ManagedDocument, department: string, effectiveDate: string) {
    setBusyId(doc.id); setBusyAction('metadata'); setError(''); setNotice('')
    try {
      const updated = await api<{ department: string; effective_date: string }>(`/api/admin/documents/${doc.id}/metadata`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ department, effective_date: effectiveDate }) })
      setDocuments(current => current.map(item => item.id === doc.id ? { ...item, ...updated } : item))
      setNotice(`${doc.title || doc.filename} 담당 부서와 시행일을 저장했습니다.`)
      void onDocumentsChanged?.()
    } catch (cause) { setError(cause instanceof Error ? cause.message : '문서 정보를 저장하지 못했습니다.') }
    finally { setBusyId(null); setBusyAction(null) }
  }

  async function saveAccess(doc: ManagedDocument, scope: 'company' | 'department', department: string | null) {
    const broadens = doc.access_scope === 'department' && (scope === 'company' || department !== doc.access_department)
    if (broadens && !window.confirm('이 문서의 열람 대상이 바뀝니다. 새 공개 범위를 원문과 함께 검토했나요?')) return
    setBusyId(doc.id); setBusyAction('access'); setError(''); setNotice('')
    try {
      const updated = await api<{ access_scope: 'company' | 'department'; access_department: string | null }>(`/api/admin/documents/${doc.id}/access`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ access_scope: scope, access_department: department, confirm_broaden: broadens }) })
      setDocuments(current => current.map(item => item.id === doc.id ? { ...item, ...updated } : item))
      setNotice('문서 열람 범위를 저장했습니다. 검색과 AI 답변에도 즉시 적용됩니다.')
      void onDocumentsChanged?.()
    } catch (cause) { setError(cause instanceof Error ? cause.message : '열람 범위를 저장하지 못했습니다.') }
    finally { setBusyId(null); setBusyAction(null) }
  }

  async function saveUserDepartment(person: ManagedUser, department: string | null) {
    setBusyId(person.id); setBusyAction('department'); setError(''); setNotice('')
    try {
      const updated = await api<{ department: string | null }>(`/api/admin/users/${person.id}/department`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ department }) })
      setUsers(current => current.map(item => item.id === person.id ? { ...item, department: updated.department } : item))
      setNotice(`${person.display_name}님의 소속 부서를 저장했습니다. 문서 열람 권한에 즉시 적용됩니다.`)
    } catch (cause) { setError(cause instanceof Error ? cause.message : '소속 부서를 저장하지 못했습니다.') }
    finally { setBusyId(null); setBusyAction(null) }
  }

  const matching = filter === 'all' ? documents : documents.filter(doc => doc.publication_status === filter)
  const pageCount = Math.max(1, Math.ceil(matching.length / 40))
  const activePage = Math.min(page, pageCount)
  const shown = matching.slice((activePage - 1) * 40, activePage * 40)
  const counts = { published: 0, retired: 0, superseded: 0, legacy_review: 0 }
  for (const doc of documents) if (doc.publication_status in counts) counts[doc.publication_status as keyof typeof counts] += 1
  const documentById = new Map(documents.map(doc => [doc.id, doc]))
  const replacedBy = new Map<string, ManagedDocument>()
  for (const doc of documents) if (doc.supersedes_document_id && !replacedBy.has(doc.supersedes_document_id)) replacedBy.set(doc.supersedes_document_id, doc)
  return <section className="request-page">
    <div className="request-page-head"><div><span className="section-overline">관리 · 공식 문서함</span><h1>게시 문서 관리</h1><p>직원에게 공개되는 자료와 이전 버전을 확인합니다. 게시를 중단하면 즉시 검색과 AI 답변에서 제외됩니다.</p></div><div className="request-page-head-actions"><a className="button-secondary" href="/admin/requests">검수 대기함</a><a className="button-secondary" href="/admin/legacy-documents">기존 문서 재검토</a></div></div>
    {error && <div className="request-alert error" role="alert">{error}</div>}
    {notice && <div className="request-alert success" role="status">{notice}</div>}
    {!loading && <div className="admin-document-counts" aria-label="문서 상태별 건수"><span><strong>{counts.published}</strong> 게시 중</span><span><strong>{counts.retired}</strong> 게시 중단</span><span><strong>{counts.superseded}</strong> 이전 버전</span><span><strong>{counts.legacy_review}</strong> 재검토 필요</span></div>}
    <div className="request-list-toolbar"><label>상태 보기 <select value={filter} onChange={event => { setFilter(event.target.value); setPage(1) }}><option value="published">게시 중</option><option value="retired">게시 중단</option><option value="superseded">이전 버전</option><option value="legacy_review">재검토 필요</option><option value="all">전체</option></select></label><button className="button-secondary" type="button" disabled={loading || Boolean(busyId)} onClick={() => void load()}><RefreshCw size={14}/> 새로고침</button></div>
    {loading ? <div className="request-empty"><RefreshCw size={22}/> 문서를 불러오는 중입니다…</div> : shown.length ? <div className="request-list">{shown.map(doc => {
      const previous = doc.supersedes_document_id ? documentById.get(doc.supersedes_document_id) : null
      const replacement = replacedBy.get(doc.id)
      return <article className="request-list-item admin-document-item" key={doc.id}><span className={`request-status status-${doc.publication_status}`}>{statusLabel[doc.publication_status] || doc.publication_status}</span><div className="request-list-main"><strong>{doc.title || doc.filename}</strong><small><FileText size={13}/>{doc.filename} · {new Date(doc.created_at).toLocaleDateString('ko-KR')}</small><small>{doc.department || '담당 부서 미확인'}{doc.effective_date ? ` · 시행 ${doc.effective_date}` : ''} · {doc.index_status === 'ready' ? '검색 준비 완료' : '검색 준비 필요'}</small>{previous && <small>대체한 이전 문서 · {previous.title || previous.filename}{previous.effective_date ? ` · 시행 ${previous.effective_date}` : ''}</small>}{replacement && <small>이 문서를 대체한 최신 문서 · {replacement.title || replacement.filename}{replacement.effective_date ? ` · 시행 ${replacement.effective_date}` : ''}</small>}<small>열람 범위 · {doc.access_scope === 'department' ? `${doc.access_department} 소속 직원` : '전 직원'}</small>{doc.publication_status !== 'legacy_review' && <CategoryEditor doc={doc} busy={Boolean(busyId)} saving={busyId === doc.id && busyAction === 'category'} onSave={(item, category, subcategory) => void saveCategory(item, category, subcategory)} />}{doc.publication_status !== 'legacy_review' && <MetadataEditor doc={doc} busy={Boolean(busyId)} onSave={(item, department, effectiveDate) => void saveMetadata(item, department, effectiveDate)} />}{doc.publication_status === 'published' && <AccessEditor doc={doc} busy={Boolean(busyId)} onSave={(item, scope, department) => void saveAccess(item, scope, department)} />}</div><div className="request-action-row">{doc.publication_status === 'published' && <><a className="button-secondary" href={`/documents/${doc.id}`}>문서 보기 <ArrowRight size={14}/></a>{doc.status === 'completed' && doc.index_status !== 'ready' && <button className="button-secondary" type="button" disabled={Boolean(busyId)} onClick={() => void change(doc, 'index')}>{busyId === doc.id && busyAction === 'index' ? '검색 준비 중…' : '검색 재처리'}</button>}<button className="button-secondary" type="button" disabled={Boolean(busyId)} onClick={() => void change(doc, 'retire')}>{busyId === doc.id && busyAction === 'retire' ? '게시 중단 중…' : '게시 중단'}</button></>}{doc.publication_status === 'retired' && <button className="button-primary" type="button" disabled={Boolean(busyId) || doc.status !== 'completed' || doc.index_status !== 'ready'} onClick={() => void change(doc, 'restore')}>{busyId === doc.id && busyAction === 'restore' ? '복원 중…' : '다시 게시'}</button>}{doc.publication_status === 'legacy_review' && <a className="button-secondary" href="/admin/legacy-documents">재검토 <ArrowRight size={14}/></a>}{doc.source_request_id && <a className="button-secondary" href={`/admin/requests/${doc.source_request_id}`}>요청 이력</a>}{previous && <div><button className="button-secondary" type="button" onClick={() => void compare(doc)}>이전 버전과 비교</button>{comparisons[doc.id] && <div><small>{comparisons[doc.id].note}{comparisons[doc.id].truncated ? ' · 일부만 표시' : ''}</small><pre className="request-preview">{comparisons[doc.id].changes.join('\n') || '추출 텍스트에서 차이를 찾지 못했습니다.'}</pre></div>}</div>}</div></article>
    })}</div> : <div className="request-empty"><FileText size={24}/><strong>해당 상태의 문서가 없습니다.</strong></div>}
    {pageCount > 1 && <nav className="admin-document-pagination" aria-label="게시 문서 페이지"><button type="button" disabled={activePage <= 1} onClick={() => setPage(Math.max(1, activePage - 1))}>이전</button><span>{activePage} / {pageCount}쪽 · {matching.length}개 문서</span><button type="button" disabled={activePage >= pageCount} onClick={() => setPage(Math.min(pageCount, activePage + 1))}>다음</button></nav>}
    <section className="admin-people-section"><h2>직원 소속 부서</h2><p>부서 공개 문서는 같은 부서로 지정된 직원과 관리자만 열람합니다. 소속을 비우면 전사 공개 문서만 볼 수 있습니다.</p>{users.map(person => <UserDepartmentEditor key={person.id} user={person} busy={Boolean(busyId)} onSave={(target, department) => void saveUserDepartment(target, department)} />)}</section>
  </section>
}
