import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, BookOpen, Check, Circle, Clock3, Plus, RefreshCw, ShieldCheck, Trash2 } from 'lucide-react'

const API = import.meta.env.VITE_API_URL ?? ''
type Source = { available: boolean; document_id?: string; document_title?: string; chunk_id?: string; excerpt?: string; effective_date?: string | null }
type AtomicCondition = { field: string; equals?: string; operator?: 'before' | 'on_or_after'; value?: string }
type Condition = AtomicCondition | { all: AtomicCondition[] } | { any: AtomicCondition[] }
type Step = { id: string; title: string; detail: string; owner_label: string; timing: string; source_chunk_id: string; source_quote?: string; condition?: Condition | null; status?: 'todo' | 'waiting' | 'done' | 'skipped' | 'needs_input'; needs_review?: boolean; source: Source }
type InputField = { key: string; label: string; kind: 'text' | 'date' | 'choice'; required: boolean; choices: string[] }
type Template = { id: string; family_id: string; title: string; description: string; category: string; status: string; revision: number; input_schema: InputField[]; steps: Step[]; created_at: string }
type Plan = { id: string; title: string; template_id: string; template_revision: number; latest_template_id?: string | null; latest_revision: number; new_steps_added: boolean; inputs_changed: boolean; input_schema: InputField[]; inputs: Record<string, string>; steps: Step[]; status: string; stale: boolean; created_at: string; notice: string }
type Doc = { id: string; filename: string; title?: string | null; status: string; index_status: string }
type Chunk = { id: string; content: string; chunk_index: number }
type View = 'list' | 'new' | 'detail' | 'admin'

function conditionAtoms(condition: Condition): AtomicCondition[] {
  return 'all' in condition ? condition.all : 'any' in condition ? condition.any : [condition]
}

function conditionText(condition: Condition, fields: InputField[]): string {
  const join = 'any' in condition ? ' 또는 ' : ' 그리고 '
  return conditionAtoms(condition).map(atom => `${fields.find(field => field.key === atom.field)?.label || atom.field}: ${atom.equals ?? `${atom.value} ${atom.operator === 'before' ? '이전' : '이후'}`}`).join(join)
}

function previewCondition(condition: Condition | null | undefined, inputs: Record<string, string>): string {
  if (!condition) return '공통'
  const results = conditionAtoms(condition).map(atom => {
    const value = inputs[atom.field]
    if (!value) return null
    return atom.equals !== undefined ? value === atom.equals : atom.operator === 'before' ? value < (atom.value || '') : value >= (atom.value || '')
  })
  if ('all' in condition) return results.includes(false) ? '해당 없음' : results.includes(null) ? '상황 확인 필요' : '해당'
  if ('any' in condition) return results.includes(true) ? '해당' : results.includes(null) ? '상황 확인 필요' : '해당 없음'
  return results[0] === null ? '상황 확인 필요' : results[0] ? '해당' : '해당 없음'
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { credentials: 'include', ...init })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '요청을 처리하지 못했습니다.')
  return data as T
}

export default function WorkGuidesPage({ view, planId, isAdmin, onNavigate }: { view: View; planId?: string; isAdmin: boolean; onNavigate: (path: string) => void }) {
  const [templates, setTemplates] = useState<Template[]>([])
  const [plans, setPlans] = useState<Plan[]>([])
  const [plan, setPlan] = useState<Plan | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [editingInputs, setEditingInputs] = useState(false)
  const [draftInputs, setDraftInputs] = useState<Record<string, string>>({})
  const [refresh, setRefresh] = useState(0)
  const load = useCallback(async () => {
    try {
      setError('')
      if (view === 'admin') {
        const data = await api<{ items: Template[] }>('/api/work-guides/admin/templates')
        setTemplates(data.items)
      } else if (view === 'detail' && planId) setPlan(await api<Plan>(`/api/work-guides/plans/${planId}`))
      else {
        const [templateData, planData] = await Promise.all([
          api<{ items: Template[] }>('/api/work-guides/templates'),
          api<{ items: Plan[] }>('/api/work-guides/plans'),
        ])
        setTemplates(templateData.items)
        setPlans(planData.items)
      }
    } catch (e) { setError(e instanceof Error ? e.message : '업무 가이드를 불러오지 못했습니다.') }
  }, [view, planId])
  useEffect(() => { void load() }, [load, refresh])

  async function changeStep(step: Step, status: 'todo' | 'waiting' | 'done') {
    if (!plan) return
    setBusy(true); setError('')
    try { setPlan(await api<Plan>(`/api/work-guides/plans/${plan.id}/steps/${step.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status }) })) }
    catch (e) { setError(e instanceof Error ? e.message : '단계 상태를 저장하지 못했습니다.') }
    finally { setBusy(false) }
  }
  async function saveInputs() {
    if (!plan) return
    setBusy(true); setError('')
    try { setPlan(await api<Plan>(`/api/work-guides/plans/${plan.id}/inputs`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ inputs: draftInputs }) })); setEditingInputs(false) }
    catch (e) { setError(e instanceof Error ? e.message : '상황을 저장하지 못했습니다.') }
    finally { setBusy(false) }
  }
  async function removePlan() {
    if (!plan || !window.confirm('이 개인 업무 가이드와 진행 체크를 삭제할까요?')) return
    setBusy(true); setError('')
    try { await api<void>(`/api/work-guides/plans/${plan.id}`, { method: 'DELETE' }); onNavigate('/work-guides') }
    catch (e) { setError(e instanceof Error ? e.message : '가이드를 삭제하지 못했습니다.') }
    finally { setBusy(false) }
  }

  if (view === 'admin') return <>{error && <div className="work-guide-page guide-alert" role="alert">{error}<button onClick={() => setError('')}>닫기</button></div>}<AdminTemplates templates={templates} busy={busy} onError={setError} onRefresh={() => setRefresh(n => n + 1)} /></>
  if (view === 'new') return <>{error && <div className="work-guide-page guide-alert" role="alert">{error}<button onClick={() => setError('')}>닫기</button></div>}<NewPlan templates={templates} busy={busy} setBusy={setBusy} setError={setError} onCreated={id => onNavigate(`/work-guides/${id}`)} onBack={() => onNavigate('/work-guides')} /></>
  if (view === 'detail') return <section className="work-guide-page">
    <button className="text-back" onClick={() => onNavigate('/work-guides')}><ArrowLeft size={15}/> 내 업무 가이드</button>
    {error && <div className="guide-alert" role="alert">{error}<button onClick={() => setRefresh(n => n + 1)}>다시 불러오기</button></div>}
    {!plan && !error && <p className="guide-loading" role="status"><RefreshCw size={15}/> 가이드를 불러오는 중…</p>}
    {plan && <>
      <header className="work-guide-header work-guide-list-header"><div><span className="section-overline">내 진행 기록 · {new Date(plan.created_at).toLocaleDateString('ko-KR')}</span><h1>{plan.title}</h1><p>확인된 회사 문서를 기준으로 정리한 개인 체크리스트입니다.</p></div><button className="guide-delete-button" type="button" disabled={busy} onClick={removePlan}><Trash2 size={14}/> 이 가이드 삭제</button></header>
      {plan.stale && <div className="guide-alert"><strong>{plan.steps.some(step => !step.source.available) ? '근거 문서를 현재 확인할 수 없어요.' : '가이드가 업데이트됐어요.'}</strong><span>{plan.new_steps_added ? '새 단계가 추가됐습니다. ' : ''}{plan.inputs_changed ? '상황 입력 항목이 변경됐습니다. ' : ''}재확인이 필요한 단계는 체크할 수 없습니다. 기존 진행 기록은 유지됩니다.</span>{plan.latest_template_id && <button type="button" onClick={() => onNavigate(`/work-guides/new?template=${plan.latest_template_id}`)}>최신 버전으로 새 가이드 만들기</button>}</div>}
      <div className="guide-input-summary"><strong>내가 확인한 상황</strong>{Object.entries(plan.inputs).filter(([, value]) => value).length ? Object.entries(plan.inputs).filter(([, value]) => value).map(([key, value]) => <span key={key}>{plan.input_schema.find(field => field.key === key)?.label || key} · {value}</span>) : <span>아직 확인한 상황이 없습니다.</span>}{plan.input_schema.length > 0 && <button type="button" className="button-secondary" onClick={() => { setDraftInputs(plan.inputs); setEditingInputs(value => !value) }}>상황 수정</button>}</div>
      {editingInputs && <div className="guide-input-editor">{plan.input_schema.map(field => <label className="guide-field" key={field.key}><span>{field.label}{field.required ? ' · 필수' : ''}</span>{field.kind === 'choice' ? <select value={draftInputs[field.key] || ''} onChange={event => setDraftInputs(value => ({ ...value, [field.key]: event.target.value }))}><option value="">아직 모름</option>{field.choices.map(choice => <option key={choice} value={choice}>{choice}</option>)}</select> : <input type={field.kind === 'date' ? 'date' : 'text'} value={draftInputs[field.key] || ''} onChange={event => setDraftInputs(value => ({ ...value, [field.key]: event.target.value }))}/>}</label>)}<p>상황이 바뀐 조건부 단계는 완료 체크를 다시 확인하게 됩니다.</p><button className="button-primary" type="button" disabled={busy} onClick={saveInputs}>상황 저장 · 단계 다시 계산</button></div>}
      <div className="guide-section-heading"><div><span className="section-overline">진행 순서</span><h2>해야 할 일</h2></div><span>{plan.steps.filter(step => step.status === 'done' && !step.needs_review).length} / {plan.steps.filter(step => step.status !== 'skipped').length} 완료</span></div>
      <ol className="guide-steps">{plan.steps.map((step, index) => <li key={step.id} className={`guide-step ${step.status === 'done' && !step.needs_review ? 'is-done' : ''}`}>
        <div className="guide-step-number">{step.status === 'done' && !step.needs_review ? <Check size={16}/> : String(index + 1).padStart(2, '0')}</div>
        <div className="guide-step-main"><div className="guide-step-meta"><span>{step.owner_label}</span><span><Clock3 size={13}/> {step.timing}</span></div><h3>{step.title}</h3>{step.status === 'skipped' && <p className="guide-step-state">현재 입력한 상황에는 해당하지 않는 단계입니다.</p>}{step.status === 'needs_input' && <p className="guide-step-state">상황을 선택하면 이 단계가 필요한지 확인할 수 있습니다.</p>}{step.needs_review && <p className="guide-step-state">문서 또는 가이드가 바뀌어 이 단계는 재확인이 필요합니다.</p>}{step.detail && <p>{step.detail}</p>}
          {step.source.available ? <details className="guide-evidence"><summary><BookOpen size={14}/> 왜 해야 하나요? · {step.source.document_title}</summary><blockquote>{step.source.excerpt}</blockquote><a href={`/documents/${step.source.document_id}`} target="_blank" rel="noreferrer">원문 문서 열기 <ArrowRight size={13}/></a></details> : <p className="guide-source-missing">원문 근거를 현재 확인할 수 없어 이 단계는 진행할 수 없습니다.</p>}
        </div>
        <div className="guide-step-actions"><button type="button" disabled={busy || !!step.needs_review || !step.source.available || step.status === 'skipped' || step.status === 'needs_input'} aria-pressed={step.status === 'done' && !step.needs_review} onClick={() => changeStep(step, step.status === 'done' ? 'todo' : 'done')} className={step.status === 'done' && !step.needs_review ? 'guide-done-button' : 'button-secondary'}>{step.needs_review ? '재검토 대기' : step.status === 'done' ? <><Check size={14}/> 내 체크 완료</> : <><Circle size={14}/> 완료로 표시</>}</button><button className="guide-wait-button" type="button" disabled={busy || !!step.needs_review || step.status === 'skipped' || step.status === 'needs_input'} onClick={() => changeStep(step, step.status === 'waiting' ? 'todo' : 'waiting')}>{step.status === 'waiting' ? '대기 중 · 해제' : '결과 기다리기'}</button></div>
      </li>)}</ol>
      <p className="guide-disclaimer"><ShieldCheck size={15}/>{plan.notice}</p>
    </>}
  </section>

  return <section className="work-guide-page">
    <header className="work-guide-header work-guide-list-header"><div><span className="section-overline">업무 흐름을 차근차근</span><h1>내 업무 가이드</h1><p>검수된 사내 문서를 바탕으로 다음 순서와 근거를 확인하고, 내 진행 상황을 이어서 관리합니다.</p></div><button className="button-primary" onClick={() => onNavigate('/work-guides/new')}><Plus size={16}/> 새 가이드 만들기</button></header>
    {error && <div className="guide-alert" role="alert">{error}<button onClick={() => setRefresh(n => n + 1)}>다시 시도</button></div>}
    {plans.length > 0 && <><div className="guide-section-heading"><div><span className="section-overline">내 기록</span><h2>진행 중인 업무</h2></div><span>{plans.length}개</span></div><div className="guide-plan-list">{plans.map(item => <button key={item.id} className="guide-plan-card" onClick={() => onNavigate(`/work-guides/${item.id}`)}><span className="guide-card-icon"><BookOpen size={18}/></span><span className="guide-card-copy"><strong>{item.title}</strong><small>{item.stale ? '재확인 필요' : item.status === 'completed' ? '내 체크 완료' : '진행 중'} · {item.steps.filter(step => step.status === 'done' && !step.needs_review).length}/{item.steps.filter(step => step.status !== 'skipped').length} 단계 완료</small><span>{item.steps.find(step => step.status !== 'done' || step.needs_review)?.title || '모든 개인 체크를 마쳤어요'}</span></span><ArrowRight size={17}/></button>)}</div></>}
    <div className="guide-section-heading"><div><span className="section-overline">관리자가 검수한 절차</span><h2>어떤 일을 시작할까요?</h2></div><button className="guide-refresh" onClick={() => setRefresh(n => n + 1)} aria-label="가이드 새로고침"><RefreshCw size={15}/></button></div>
    {templates.length === 0 ? <div className="guide-empty"><BookOpen size={24}/><strong>아직 이용할 수 있는 업무 가이드가 없습니다.</strong><p>{isAdmin ? '직원이 볼 수 있는 가이드를 만들려면 게시 문서의 근거를 연결하고 검수 후 승인하세요.' : '관리자가 출장·휴가 같은 승인 절차를 준비하면 이곳에서 상황별 단계와 근거를 확인할 수 있어요.'}</p><div className="guide-empty-actions">{isAdmin ? <button className="button-secondary" onClick={() => onNavigate('/admin/work-guide-templates')}>가이드 템플릿 만들기 <ArrowRight size={14}/></button> : <><button className="button-secondary" onClick={() => onNavigate('/documents')}>게시 문서 둘러보기 <ArrowRight size={14}/></button><button className="button-secondary" onClick={() => onNavigate('/requests/new')}>필요한 문서 요청하기 <ArrowRight size={14}/></button></>}</div></div> : <div className="guide-template-grid">{templates.map(template => <button className="guide-template-card" key={template.id} onClick={() => onNavigate(`/work-guides/new?template=${template.id}`)}><span className="guide-template-category">{template.category}</span><strong>{template.title}</strong><p>{template.description || `${template.steps.length}단계로 진행 순서를 확인합니다.`}</p><span className="guide-template-footer">{template.steps.length}단계 · 근거 문서 {new Set(template.steps.map(step => step.source.document_id).filter(Boolean)).size}개 <ArrowRight size={14}/></span></button>)}</div>}
    <p className="guide-disclaimer"><ShieldCheck size={15}/>업무 가이드의 체크는 개인 기록입니다. 실제 신청, 결재, 지급 완료를 대신 확인하지 않습니다.</p>
    {isAdmin && <a className="guide-admin-link" href="/admin/work-guide-templates">관리자 · 가이드 템플릿 검수 <ArrowRight size={14}/></a>}
  </section>
}

function NewPlan({ templates, busy, setBusy, setError, onCreated, onBack }: { templates: Template[]; busy: boolean; setBusy: (value: boolean) => void; setError: (value: string) => void; onCreated: (id: string) => void; onBack: () => void }) {
  const [selected, setSelected] = useState(new URLSearchParams(location.search).get('template') || '')
  const [inputs, setInputs] = useState<Record<string, string>>({})
  const [preview, setPreview] = useState(false)
  const template = templates.find(item => item.id === selected)
  useEffect(() => { if (!selected && templates.length) setSelected(templates[0].id) }, [templates, selected])
  async function submit(event: React.FormEvent) {
    event.preventDefault(); if (!template) return
    if (!preview) { setPreview(true); return }
    setBusy(true); setError('')
    try {
      const plan = await api<Plan>('/api/work-guides/plans', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': crypto.randomUUID() }, body: JSON.stringify({ template_id: template.id, inputs }) })
      onCreated(plan.id)
    } catch (e) { setError(e instanceof Error ? e.message : '가이드를 만들지 못했습니다.') }
    finally { setBusy(false) }
  }
  return <section className="work-guide-page"><button className="text-back" onClick={onBack}><ArrowLeft size={15}/> 내 업무 가이드</button><header className="work-guide-header"><span className="section-overline">새 가이드</span><h1>어떤 일을 시작할까요?</h1><p>관리자가 검수해 공개한 절차만 사용할 수 있어요. 입력한 내용은 내 진행 기록에만 저장됩니다.</p></header>
    {!templates.length ? <div className="guide-empty"><BookOpen size={24}/><strong>사용 가능한 승인 가이드가 없습니다.</strong><p>관리자가 먼저 업무 가이드 템플릿을 승인해야 합니다.</p></div> : <form className="guide-create-form" onSubmit={submit}>
      <label className="guide-field"><span>상황 선택</span><select required value={selected} onChange={event => { setSelected(event.target.value); setInputs({}); setPreview(false) }}>{templates.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
      {template && <><div className="guide-selected-template"><span>{template.category}</span><p>{template.description}</p><small>{template.steps.length}개 단계 · 근거 문서에 연결됨</small></div>
        {template.input_schema.map(field => <label className="guide-field" key={field.key}><span>{field.label}{field.required && <em>필수</em>}</span>{field.kind === 'choice' ? <select required={field.required} value={inputs[field.key] || ''} onChange={event => { setInputs(value => ({ ...value, [field.key]: event.target.value })); setPreview(false) }}><option value="">선택해 주세요</option>{field.choices.map(choice => <option key={choice}>{choice}</option>)}</select> : <input required={field.required} type={field.kind === 'date' ? 'date' : 'text'} value={inputs[field.key] || ''} onChange={event => { setInputs(value => ({ ...value, [field.key]: event.target.value })); setPreview(false) }} />}</label>)}
        <div className="guide-preview-note"><ShieldCheck size={16}/><span>가이드의 단계와 근거는 관리자가 승인한 내용 그대로 표시됩니다. 확실하지 않은 값은 비워 두세요.</span></div>
        {preview && <section className="guide-preview-panel" aria-label="가이드 미리보기"><span className="section-overline">저장 전 미리보기</span><h2>{template.title}</h2><p>입력한 상황에 해당하는 단계와 근거를 확인한 뒤 저장하세요.</p>{Object.entries(inputs).filter(([, value]) => value.trim()).length > 0 && <div className="guide-preview-inputs"><strong>내가 입력한 내용</strong>{Object.entries(inputs).filter(([, value]) => value.trim()).map(([key, value]) => <span key={key}>{template.input_schema.find(field => field.key === key)?.label || key} · {value}</span>)}</div>}<ol>{template.steps.map(step => { const state = previewCondition(step.condition, inputs); return <li key={step.id}><strong>{step.title} · {state}</strong><span>{step.timing} · {step.source.document_title}</span></li> })}</ol></section>}
        <div className="guide-form-actions"><button type="button" className="button-secondary" disabled={busy} onClick={preview ? () => setPreview(false) : onBack}>{preview ? '입력 수정' : '취소'}</button><button type="submit" className="button-primary" disabled={busy}>{busy ? '가이드 만드는 중…' : preview ? '확인하고 내 가이드 저장' : '단계 미리보기'} <ArrowRight size={15}/></button></div>
      </>}
    </form>}
  </section>
}

function AdminTemplates({ templates, busy, onError, onRefresh }: { templates: Template[]; busy: boolean; onError: (value: string) => void; onRefresh: () => void }) {
  const [docs, setDocs] = useState<Doc[]>([])
  const [chunks, setChunks] = useState<Chunk[]>([])
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [category, setCategory] = useState('출장·경비')
  const [docId, setDocId] = useState('')
  const [chunkId, setChunkId] = useState('')
  const [sourceQuote, setSourceQuote] = useState('')
  const [stepTitle, setStepTitle] = useState('')
  const [stepDetail, setStepDetail] = useState('')
  const [timing, setTiming] = useState('필요한 시점에 확인')
  const [inputs, setInputs] = useState<InputField[]>([])
  const [inputLabel, setInputLabel] = useState('')
  const [inputKey, setInputKey] = useState('')
  const [inputKind, setInputKind] = useState<'text' | 'date' | 'choice'>('text')
  const [inputChoices, setInputChoices] = useState('')
  const [inputRequired, setInputRequired] = useState(false)
  const [stepConditionField, setStepConditionField] = useState('')
  const [stepConditionValue, setStepConditionValue] = useState('')
  const [stepConditionOperator, setStepConditionOperator] = useState<'before' | 'on_or_after'>('on_or_after')
  const [stepConditionRules, setStepConditionRules] = useState<AtomicCondition[]>([])
  const [stepConditionJoin, setStepConditionJoin] = useState<'all' | 'any'>('all')
  const [revisionOf, setRevisionOf] = useState('')
  const [steps, setSteps] = useState<Array<{ title: string; detail: string; owner_label: string; timing: string; source_chunk_id: string; source_quote: string; condition?: Condition; excerpt: string }>>([])
  const [localBusy, setLocalBusy] = useState(false)
  useEffect(() => { api<Doc[]>('/api/documents').then(setDocs).catch(e => onError(e.message)) }, [onError])
  useEffect(() => { if (!docId) { setChunks([]); return }; api<{ chunks: Chunk[] }>(`/api/documents/${docId}?limit=100`).then(data => setChunks(data.chunks)).catch(e => onError(e.message)) }, [docId, onError])
  const documentSelect = (id: string) => { setDocId(id); setChunkId(''); setSourceQuote('') }
  async function addStep() {
    const chunk = chunks.find(item => item.id === chunkId)
    if (!chunk || !stepTitle.trim() || !sourceQuote.trim()) { onError('단계 문구와 원문 근거를 선택해 주세요.'); return }
    const normalize = (value: string) => value.normalize('NFKC').replace(/\s+/gu, ' ').trim()
    const quote = normalize(sourceQuote)
    if (!normalize(chunk.content).includes(quote) || !quote.includes(normalize(stepTitle))
        || stepDetail.trim() && !quote.includes(normalize(stepDetail))
        || timing.trim() !== '필요한 시점에 확인' && !quote.includes(normalize(timing))) {
      onError('제목·설명·시점은 선택한 원문 문장에서 그대로 복사해 주세요.'); return
    }
    if (stepConditionField && !stepConditionValue) { onError('단계 표시 조건의 선택지나 기준일을 지정해 주세요.'); return }
    const pending: AtomicCondition | undefined = stepConditionField ? inputs.find(field => field.key === stepConditionField)?.kind === 'date' ? { field: stepConditionField, operator: stepConditionOperator, value: stepConditionValue } : { field: stepConditionField, equals: stepConditionValue } : undefined
    const rules = [...stepConditionRules, ...(pending ? [pending] : [])]
    if (rules.length > 5) { onError('단계 조건은 최대 5개까지 지정할 수 있습니다.'); return }
    if (rules.some(rule => rule.equals !== undefined && !quote.includes(normalize(rule.equals)))) { onError('조건의 선택값도 근거 문장에 있어야 합니다.'); return }
    const condition: Condition | undefined = rules.length === 0 ? undefined : rules.length === 1 ? rules[0] : stepConditionJoin === 'all' ? { all: rules } : { any: rules }
    setSteps(value => [...value, { title: stepTitle.trim(), detail: stepDetail.trim(), owner_label: '직원', timing: timing.trim() || '필요한 시점에 확인', source_chunk_id: chunk.id, source_quote: sourceQuote.trim(), ...(condition ? { condition } : {}), excerpt: sourceQuote.trim() }])
    setStepTitle(''); setStepDetail(''); setStepConditionRules([]); setStepConditionField(''); setStepConditionValue('')
  }
  function addConditionRule() {
    if (!stepConditionField || !stepConditionValue || stepConditionRules.length >= 4) { onError('조건 항목과 값을 지정해 주세요. 한 단계에는 최대 5개까지 넣을 수 있습니다.'); return }
    const rule: AtomicCondition = inputs.find(field => field.key === stepConditionField)?.kind === 'date'
      ? { field: stepConditionField, operator: stepConditionOperator, value: stepConditionValue }
      : { field: stepConditionField, equals: stepConditionValue }
    setStepConditionRules(value => [...value, rule]); setStepConditionField(''); setStepConditionValue('')
  }
  async function create() {
    onError(''); setLocalBusy(true)
    try {
      await api(revisionOf ? `/api/work-guides/admin/templates/${revisionOf}/versions` : '/api/work-guides/admin/templates', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, description, category, input_schema: inputs, steps: steps.map(({ excerpt, ...step }) => step) }) })
      setTitle(''); setDescription(''); setSteps([]); setInputs([]); setRevisionOf(''); onRefresh()
    } catch (e) { onError(e instanceof Error ? e.message : '템플릿을 저장하지 못했습니다.') }
    finally { setLocalBusy(false) }
  }
  async function decision(template: Template, action: 'approve' | 'suspend') {
    if (action === 'approve' && !window.confirm('각 단계의 원문이 실제 적용 대상과 조건을 뒷받침하는지, 문서 시행일이 현재 유효한지 직접 확인했나요? 승인하면 직원에게 공개됩니다.')) return
    setLocalBusy(true); onError('')
    try { await api(`/api/work-guides/admin/templates/${template.id}/${action}`, { method: 'POST', ...(action === 'approve' ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ source_scope_confirmed: true, effective_date_confirmed: true }) } : {}) }); onRefresh() }
    catch (e) { onError(e instanceof Error ? e.message : '템플릿 상태를 바꾸지 못했습니다.') }
    finally { setLocalBusy(false) }
  }
  function addInput() {
    const normalized = inputKey.trim().toLowerCase().replace(/[^a-z0-9_]/gu, '_')
    if (!normalized || !inputLabel.trim() || inputs.some(field => field.key === normalized)) { onError('입력 항목 이름과 중복되지 않는 영문 키를 확인해 주세요.'); return }
    const choices = inputKind === 'choice' ? inputChoices.split(',').map(value => value.trim()).filter(Boolean) : []
    if (inputKind === 'choice' && (choices.length < 2 || new Set(choices).size !== choices.length)) { onError('선택지를 쉼표로 구분해 2개 이상 입력해 주세요.'); return }
    setInputs(value => [...value, { key: normalized, label: inputLabel.trim(), kind: inputKind, required: inputRequired, choices }]); setInputKey(''); setInputLabel(''); setInputChoices(''); setInputRequired(false)
  }
  function beginRevision(template: Template) {
    setRevisionOf(template.id); setTitle(template.title); setDescription(template.description); setCategory(template.category)
    setInputs(template.input_schema.map(field => ({ ...field })))
    setSteps(template.steps.map(step => ({ title: step.title, detail: step.detail, owner_label: step.owner_label, timing: step.timing, source_chunk_id: step.source_chunk_id, source_quote: step.source_quote || step.source.excerpt || '', ...(step.condition ? { condition: step.condition } : {}), excerpt: step.source.excerpt || '' })))
    document.querySelector('.guide-admin-form')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
  return <section className="work-guide-page admin-work-guide-page"><header className="work-guide-header"><span className="section-overline">관리자 설정</span><h1>업무 가이드 검수</h1><p>게시된 문서의 실제 구간을 단계마다 연결하고, 검토가 끝난 템플릿만 직원에게 공개합니다.</p></header>
    <div className="guide-admin-rule"><ShieldCheck size={17}/><span>단계 체크는 직원 개인 기록입니다. 실제 승인이나 신청 결과를 대신하지 않습니다.</span></div>
    <div className="guide-section-heading"><div><span className="section-overline">현재 템플릿</span><h2>승인과 중단 관리</h2></div><button className="guide-refresh" onClick={onRefresh}><RefreshCw size={15}/></button></div>
    {templates.length ? <div className="guide-admin-list">{templates.map(template => <article className="guide-admin-card" key={template.id}><div className="guide-admin-card-top"><span className={`guide-status status-${template.status}`}>{template.steps.some(step => !step.source.available) ? '근거 재검토 필요' : template.status === 'approved' ? '직원에게 공개' : template.status === 'suspended' ? '중단됨' : '초안'}</span><small>개정 {template.revision}</small></div><h3>{template.title}</h3><p>{template.description}</p><ul>{template.steps.map((step, i) => <li key={i}><strong>{i + 1}. {step.title}</strong><span>{step.source.document_title || '근거 재검토 필요 · 새 템플릿으로 다시 작성하세요'}{step.condition ? ` · ${conditionText(step.condition, template.input_schema)}` : ''}</span><details><summary>연결된 근거 보기</summary><blockquote>{step.source.excerpt || '근거 문장 또는 시행일을 확인할 수 없습니다.'}</blockquote></details></li>)}</ul><div className="guide-admin-actions">{template.status !== 'approved' && <button className="button-primary" disabled={localBusy || template.steps.some(step => !step.source.available)} onClick={() => decision(template, 'approve')}><Check size={14}/> 검토 완료 · 직원에게 공개</button>}{template.status === 'approved' && <button className="button-secondary" disabled={localBusy} onClick={() => decision(template, 'suspend')}>직원 공개 중단</button>}{!templates.some(other => other.family_id === template.family_id && other.revision > template.revision) && <button className="button-secondary" type="button" onClick={() => beginRevision(template)}>이 버전 개정하기</button>}</div></article>)}</div> : <p className="guide-empty-inline">등록된 템플릿이 없습니다. 아래에서 첫 가이드를 만들어 주세요.</p>}
    <div className="guide-section-heading"><div><span className="section-overline">{revisionOf ? '새 개정본' : '새 템플릿'}</span><h2>{revisionOf ? '기존 절차 개정하기' : '업무 절차 만들기'}</h2></div>{revisionOf && <button className="button-secondary" type="button" onClick={() => { setRevisionOf(''); setTitle(''); setDescription(''); setInputs([]); setSteps([]) }}>개정 취소</button>}</div>
    <div className="guide-admin-form">
      <label className="guide-field"><span>가이드 이름</span><input value={title} onChange={event => setTitle(event.target.value)} placeholder="예: 국내 출장 준비" /></label>
      <label className="guide-field"><span>짧은 설명</span><textarea value={description} onChange={event => setDescription(event.target.value)} rows={2} placeholder="이 가이드가 도와주는 일" /></label>
      <label className="guide-field"><span>분류</span><select value={category} onChange={event => setCategory(event.target.value)}>{['인사·근태','출장·경비','재무·구매','IT·보안','총무·시설','영업·고객','업무 운영','법무·준법'].map(name => <option key={name}>{name}</option>)}</select></label>
      <div className="guide-admin-subform"><h3>직원에게 확인할 항목 <small>확정되지 않은 값은 필수 항목으로 강제하지 마세요</small></h3><div className="guide-inline-fields"><input value={inputLabel} onChange={event => setInputLabel(event.target.value)} placeholder="표시 이름 · 예: 출장 유형"/><input value={inputKey} onChange={event => setInputKey(event.target.value)} placeholder="고유 키 · 예: travel_type"/><select aria-label="입력 형식" value={inputKind} onChange={event => setInputKind(event.target.value as 'text' | 'date' | 'choice')}><option value="text">짧은 내용</option><option value="date">날짜</option><option value="choice">선택 항목</option></select><button className="button-secondary" onClick={addInput} type="button"><Plus size={14}/> 항목 추가</button></div>{inputKind === 'choice' && <label className="guide-field"><span>선택지 · 쉼표로 구분</span><input value={inputChoices} onChange={event => setInputChoices(event.target.value)} placeholder="예: 국내, 해외"/></label>}<label className="guide-required-choice"><input type="checkbox" checked={inputRequired} onChange={event => setInputRequired(event.target.checked)}/> 이 항목은 반드시 확인해야 합니다</label>{inputs.map(field => <span className="guide-input-chip" key={field.key}>{field.label} · {field.kind === 'date' ? '날짜' : field.kind === 'choice' ? field.choices.join(' / ') : '내용'}{field.required ? ' · 필수' : ''}<button type="button" onClick={() => setInputs(value => value.filter(item => item.key !== field.key))}>삭제</button></span>)}</div>
      <div className="guide-admin-subform"><h3>단계와 근거 연결 <small>단계 제목·설명·시점은 원문의 표현을 그대로 사용하세요</small></h3><label className="guide-field"><span>근거 문서</span><select value={docId} onChange={event => documentSelect(event.target.value)}><option value="">게시 문서 선택</option>{docs.map(doc => <option value={doc.id} key={doc.id}>{doc.title || doc.filename}</option>)}</select></label><label className="guide-field"><span>원문 구간</span><select value={chunkId} onChange={event => { const id = event.target.value; setChunkId(id); setSourceQuote(chunks.find(chunk => chunk.id === id)?.content.slice(0, 2000) || '') }} disabled={!chunks.length}><option value="">근거 구간 선택</option>{chunks.map(chunk => <option key={chunk.id} value={chunk.id}>구간 {chunk.chunk_index + 1} · {chunk.content.slice(0, 100).replaceAll('\n', ' ')}</option>)}</select></label>{chunkId && <label className="guide-field"><span>직원에게 보여 줄 원문 문장</span><textarea rows={4} value={sourceQuote} onChange={event => setSourceQuote(event.target.value)} /><small>선택한 구간에 실제 있는 연속 문장을 복사하세요. 제목·설명은 이 문장의 일부여야 합니다.</small></label>}
        <label className="guide-field"><span>직원이 할 일</span><input value={stepTitle} onChange={event => setStepTitle(event.target.value)} placeholder="원문에 근거한 행동을 짧게 작성" /></label><label className="guide-field"><span>설명</span><textarea rows={2} value={stepDetail} onChange={event => setStepDetail(event.target.value)} placeholder="원문이 말하는 범위 안에서 설명" /></label><label className="guide-field"><span>시점 안내</span><input value={timing} onChange={event => setTiming(event.target.value)} placeholder="예: 예약 전에 확인" /></label><div className="guide-inline-fields"><label className="guide-field"><span>이 단계를 보여 줄 상황</span><select value={stepConditionField} onChange={event => { setStepConditionField(event.target.value); setStepConditionValue('') }}><option value="">모든 직원에게 표시</option>{inputs.filter(field => field.kind === 'choice' || field.kind === 'date').map(field => <option key={field.key} value={field.key}>{field.label}</option>)}</select></label>{stepConditionField && (inputs.find(field => field.key === stepConditionField)?.kind === 'date' ? <><label className="guide-field"><span>날짜 비교</span><select value={stepConditionOperator} onChange={event => setStepConditionOperator(event.target.value as 'before' | 'on_or_after')}><option value="on_or_after">기준일 이후</option><option value="before">기준일 이전</option></select></label><label className="guide-field"><span>원문에 있는 기준일</span><input type="date" value={stepConditionValue} onChange={event => setStepConditionValue(event.target.value)}/></label></> : <label className="guide-field"><span>선택값이 다음과 같을 때</span><select value={stepConditionValue} onChange={event => setStepConditionValue(event.target.value)}><option value="">선택</option>{inputs.find(field => field.key === stepConditionField)?.choices.map(choice => <option key={choice} value={choice}>{choice}</option>)}</select></label>)}</div><div className="guide-condition-compose"><button className="button-secondary" type="button" disabled={!stepConditionField || !stepConditionValue || stepConditionRules.length >= 4} onClick={addConditionRule}>조건 추가</button>{stepConditionRules.length > 0 && <><label className="guide-field"><span>여러 조건의 관계</span><select value={stepConditionJoin} onChange={event => setStepConditionJoin(event.target.value as 'all' | 'any')}><option value="all">모두 충족</option><option value="any">하나라도 충족</option></select></label><div className="guide-condition-rules">{stepConditionRules.map((rule, index) => <span className="guide-input-chip" key={`${rule.field}-${index}`}>{conditionText(rule, inputs)}<button type="button" onClick={() => setStepConditionRules(current => current.filter((_, i) => i !== index))}>삭제</button></span>)}</div></>}</div><button className="button-secondary" type="button" onClick={addStep}><Plus size={14}/> 근거 단계 추가</button>
        {steps.map((step, index) => <article className="guide-draft-step" key={`${step.source_chunk_id}-${index}`}><strong>{index + 1}. {step.title}</strong><p>{step.detail || step.excerpt}</p><small>근거 연결됨{step.condition ? ` · ${conditionText(step.condition, inputs)}` : ' · 공통 단계'}</small><button type="button" onClick={() => setSteps(value => value.filter((_, i) => i !== index))}>삭제</button></article>)}
      </div>
      <button type="button" className="button-primary" disabled={localBusy || !title.trim() || !steps.length} onClick={create}>{localBusy ? '저장 중…' : revisionOf ? '개정 초안 저장' : '초안 저장'} <ArrowRight size={14}/></button>
    </div>
  </section>
}
