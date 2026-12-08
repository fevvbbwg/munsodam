import { useEffect, useState } from 'react'
import { ArrowRight, BookOpen, Check, FileText, RefreshCw, ShieldCheck } from 'lucide-react'
import type { Doc } from '../types'

const QUESTION = '수도권 숙박비는 얼마인가요?'
type Request = { id: string; filename: string; status: string; supersedes_document_id: string | null }
type SavedReview = { status: 'none' | 'outdated' | 'current'; reviewed_at: string | null }

export default function PortfolioDemoPage({ isAdmin, onAsk }: { isAdmin: boolean; onAsk: (question: string) => void }) {
  const [documents, setDocuments] = useState<Doc[]>([])
  const [requests, setRequests] = useState<Request[]>([])
  const [review, setReview] = useState<SavedReview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true); setError('')
    try {
      const [documentResponse, requestResponse] = await Promise.all([
        fetch('/api/documents', { credentials: 'include' }),
        fetch(isAdmin ? '/api/admin/document-requests' : '/api/document-requests', { credentials: 'include' }),
      ])
      if (!documentResponse.ok || !requestResponse.ok) throw new Error('시연 상태를 불러오지 못했습니다.')
      const nextDocuments = await documentResponse.json() as Doc[]
      const nextRequests = await requestResponse.json() as Request[]
      setDocuments(nextDocuments); setRequests(nextRequests)
      const candidate = nextRequests.find(item => item.filename === 'travel-policy-v2.txt')
      if (isAdmin && candidate && ['submitted', 'in_review'].includes(candidate.status)) {
        const response = await fetch(`/api/admin/document-requests/${candidate.id}/change-impact/saved`, { credentials: 'include' })
        setReview(response.ok ? await response.json() as SavedReview : null)
      } else setReview(null)
    } catch (cause) { setError(cause instanceof Error ? cause.message : '시연 상태를 불러오지 못했습니다.') }
    finally { setLoading(false) }
  }

  useEffect(() => { void load() }, [isAdmin])

  const current = documents.find(item => item.filename === 'travel-policy-v1.txt')
  const published = documents.find(item => item.filename === 'travel-policy-v2.txt')
  const candidate = requests.find(item => item.filename === 'travel-policy-v2.txt')
  const pending = candidate && ['submitted', 'in_review'].includes(candidate.status)
  const reviewed = review?.status === 'current' && Boolean(review.reviewed_at)

  return <section className="portfolio-demo" aria-labelledby="portfolio-demo-title">
    <header className="portfolio-demo-hero">
      <div><span className="page-kicker">실제 기능으로 따라가는 가상 시연</span>
        <h1 id="portfolio-demo-title">규정이 바뀌면<br />답은 어떻게 달라질까?</h1>
        <p>직원 요청부터 관리자 검토, 새 규정 게시 후 답변까지 같은 질문으로 확인합니다. 아래 상태는 현재 로그인한 계정이 API에서 읽은 실제 결과입니다.</p>
        <div className="portfolio-demo-tags"><span>가상 출장비 규정</span><span>로컬 Ollama</span><span>{isAdmin ? '관리자 화면' : '직원 화면'}</span></div>
      </div>
      <div className="portfolio-demo-example"><small>비교할 질문</small><strong>{QUESTION}</strong><div><span>기존 규정 <b>100,000원</b></span><ArrowRight size={17} /><span>개정 규정 <b>120,000원</b></span></div><p>위 값은 가상 원문의 정답입니다. 실제 AI 답변과 근거는 질문 화면에서 직접 확인해 주세요.</p></div>
    </header>

    <div className="portfolio-demo-toolbar"><p><ShieldCheck size={15} /> 이 시연은 실제 회사 규정이나 기존 자료를 자동으로 변경하지 않습니다.</p><button type="button" onClick={() => void load()} disabled={loading}><RefreshCw size={15} /> {loading ? '확인 중…' : '현재 상태 새로고침'}</button></div>
    {error && <p className="request-alert error" role="alert">{error}</p>}

    <div className="portfolio-demo-steps">
      <article className="portfolio-demo-step">
        <span className="portfolio-demo-number">01</span><div><div className="portfolio-demo-step-head"><h2>기존 규정으로 질문</h2><span className={current || published ? 'done' : ''}>{current || published ? '자료 확인' : '자료 준비'}</span></div>
          <p>현재 게시 문서에서 숙박비를 묻습니다. 개정 요청이 접수돼도 게시 전에는 기존 규정이 계속 검색돼야 합니다.</p>
          <div className="portfolio-demo-actions">{current && <a href={`/documents/${current.id}`}>현재 원문 보기 <ArrowRight size={14}/></a>}<button type="button" disabled={!current || Boolean(published)} onClick={() => onAsk(QUESTION)}>같은 질문으로 답변 보기 <ArrowRight size={14}/></button></div>
          {!current && !published && <p className="portfolio-demo-hint">먼저 <a href="/demo-files/travel-policy-v1.txt" download>가상 v1 파일</a>을 등록 요청하고 관리자가 게시해 주세요.</p>}
        </div>
      </article>
      <article className="portfolio-demo-step">
        <span className="portfolio-demo-number">02</span><div><div className="portfolio-demo-step-head"><h2>직원이 개정본 등록 요청</h2><span className={candidate ? 'done' : ''}>{candidate ? '요청 확인' : '요청 대기'}</span></div>
          <p>직원은 <a href="/demo-files/travel-policy-v2.txt" download>가상 v2 파일</a>을 요청합니다. 승인 전 v2가 직원 자료실·AI 답변에 나타나지 않는지 확인합니다.</p>
          <div className="portfolio-demo-actions">{candidate ? <a href={isAdmin ? `/admin/requests/${candidate.id}` : `/requests/${candidate.id}`}>요청 상태 보기 <ArrowRight size={14}/></a> : <a href="/requests/new">문서 등록 요청 <ArrowRight size={14}/></a>}{pending && <span className="portfolio-demo-inline"><Check size={14}/> v2는 아직 게시 전</span>}</div>
        </div>
      </article>
      <article className="portfolio-demo-step">
        <span className="portfolio-demo-number">03</span><div><div className="portfolio-demo-step-head"><h2>관리자가 개정 영향 검토</h2><span className={reviewed || published ? 'done' : ''}>{published ? '검토 후 게시 완료' : reviewed ? '원문 확인 완료' : review?.status === 'current' ? '분석 저장됨' : '검토 필요'}</span></div>
          <p>v1을 대체 문서로 선택해 <b>100,000원 → 120,000원</b>, <b>7일 → 5일</b>과 영향을 받는 업무 가이드 단계를 봅니다. 검토 확인 전에는 대체 게시가 차단됩니다.</p>
          <div className="portfolio-demo-actions">{isAdmin && candidate ? <a href={`/admin/requests/${candidate.id}`}>{pending ? '관리자 검수 열기' : '검수 기록 보기'} <ArrowRight size={14}/></a> : !isAdmin ? <span className="portfolio-demo-inline">관리자 계정에서 이어서 확인해 주세요.</span> : <a href="/admin/requests">관리자 요청 목록 <ArrowRight size={14}/></a>}</div>
        </div>
      </article>
      <article className="portfolio-demo-step">
        <span className="portfolio-demo-number">04</span><div><div className="portfolio-demo-step-head"><h2>게시 후 같은 질문</h2><span className={published ? 'done' : ''}>{published ? '개정본 게시 확인' : '게시 대기'}</span></div>
          <p>관리자 확인 후 v2를 게시합니다. 같은 질문의 답과 원문 출처가 새 규정으로 바뀌고, 예전 가이드 근거는 재확인 대상으로 남아야 합니다.</p>
          <div className="portfolio-demo-actions">{published && <><a href={`/documents/${published.id}`}><FileText size={14}/> 새 원문 보기</a><button type="button" onClick={() => onAsk(QUESTION)}>같은 질문 다시 하기 <ArrowRight size={14}/></button><a href="/work-guides"><BookOpen size={14}/> 업무 가이드 보기</a></>}</div>
          {published && <p className="portfolio-demo-hint">실제 답변에 120,000원과 v2 원문 출처가 연결되는지 확인해 주세요. v1에 연결됐던 가이드는 새 근거로 재검수하기 전까지 직원 화면에 나오지 않습니다.</p>}
        </div>
      </article>
    </div>
    <footer className="portfolio-demo-footnote">시연 데이터는 직접 만든 가상 TXT 두 개입니다. 실제 회사 문서의 정확도나 모든 규정 개정 사례를 입증하는 결과로 해석하지 않습니다.</footer>
  </section>
}
