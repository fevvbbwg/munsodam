import { Fragment, useState } from 'react'
import {
  ArrowLeft,
  ArrowUpRight,
  Braces,
  BookOpen,
  Check,
  Copy,
  ChevronDown,
  Database,
  FileUp,
  ListChecks,
  Network,
  ShieldCheck,
  Timer,
  Files,
  ScanSearch,
  RotateCcw,
  Search,
  FileText,
} from 'lucide-react'

type ProjectOverviewProps = {
  sharedLibrary: boolean
  canManageDocuments: boolean
  onBack: () => void
  onOpenDocuments: () => void
  onOpenDemo: () => void
  onTryExample: () => void
  canTryExample: boolean
  exampleActionLabel: string
}

const architecture = [
  {
    step: '01',
    title: '문서 등록',
    description: 'PDF, DOCX, TXT에서 페이지와 제목 정보를 살려 텍스트를 추출합니다. DOCX는 상위·하위 제목도 함께 기록합니다.',
    icon: <FileUp size={18} />,
  },
  {
    step: '02',
    title: '구간과 임베딩',
    description: '문서를 작은 구간으로 나누고 embeddinggemma로 768차원 벡터를 만듭니다.',
    icon: <Braces size={18} />,
  },
  {
    step: '03',
    title: '관련 문서 검색',
    description: '의미·키워드·하이브리드 방식으로 질문과 가까운 근거를 찾습니다.',
    icon: <Database size={18} />,
  },
  {
    step: '04',
    title: '답변과 출처',
    description: 'qwen3:4b-instruct의 답을 항목·수치·기한·허용 여부·이름까지 인용 원문과 대조합니다. 틀린 항목은 구체적으로 알려 한 번 더 답하게 하고, 끝내 확인되지 않으면 보류합니다.',
    icon: <BookOpen size={18} />,
  },
]

const metrics = [
  { label: 'Recall@5', result: '24 / 24', detail: '100% · 목표 85%', progress: 100 },
  { label: '답변 정답성', result: '24 / 24', detail: '100% · 목표 80%', progress: 100 },
  { label: '출처 정확도', result: '24 / 24', detail: '100% · 목표 90%', progress: 100 },
  { label: '보류 정확도', result: '12 / 12', detail: '100% · 목표 90%', progress: 100 },
  { label: '중앙 응답 시간', result: '1.44초', detail: '목표 10초 이하', progress: 86 },
]

const principles = [
  {
    title: '질문한 주제마다 근거를 확인',
    description: '복합 질문을 주제별로 검색하고 각 답변 항목을 원문과 확인합니다. 숫자·기한, 허용 방향, 승인 주체, 서비스명도 검사합니다.',
    icon: <ListChecks size={18} />,
  },
  {
    title: '로컬 모델만 사용',
    description: '답변은 qwen3:4b-instruct, 임베딩은 embeddinggemma로 처리합니다. 외부 유료 AI API로 대체하지 않습니다.',
    icon: <ShieldCheck size={18} />,
  },
  {
    title: '미기재와 미확인을 구분',
    description: '비용이나 기간의 미기재는 같은 주제의 원문이 명시할 때만 답합니다. 승인 주체나 서비스명을 문서에서 확인할 수 없으면 답변을 보류합니다.',
    icon: <Timer size={18} />,
  },
]

const workflows = [
  {
    title: '문서함에서 상태까지 확인',
    description: '형식·처리 상태로 문서를 찾고, 읽기 실패와 검색 준비 실패를 구분합니다. 재처리는 문서를 관리할 수 있는 계정에서 실행합니다.',
    icon: <Files size={17} />,
  },
  {
    title: '답변에서 원문 위치로',
    description: '답변의 근거 카드에서 앞뒤 문맥을 읽고 해당 페이지나 구간으로 이동합니다. 문서 상세에서는 목차와 문서 안 검색으로 이어 볼 수 있습니다.',
    icon: <ScanSearch size={17} />,
  },
  {
    title: '중요한 근거를 다시 찾기',
    description: '검색 기록과 즐겨찾기로 작업을 이어가고, 근거 발췌를 저장하거나 Markdown으로 내보낼 수 있습니다. 이 개인 기록은 현재 브라우저에 보관됩니다.',
    icon: <RotateCcw size={17} />,
  },
]

const nextChecks = [
  {
    title: '조직별 접근 범위 정하기',
    description: '조직용 구성은 초대 가입, 관리자·일반 사용자 역할, 공용 문서함과 접근 감사 기록을 제공합니다. 부서별 비공개 문서, 사내 SSO와 MFA는 아직 별도 설계가 필요합니다.',
    icon: <ShieldCheck size={18} />,
  },
  {
    title: '스캔 PDF는 별도 범위',
    description: '지금은 PDF에 포함된 텍스트를 추출합니다. 이미지로 된 문서까지 지원하려면 로컬 OCR의 정확도와 페이지 연결을 따로 설계하고 평가해야 합니다.',
    icon: <FileUp size={18} />,
  },
  {
    title: '새 문서로 다시 평가',
    description: '현재 점수는 자체 작성한 문서와 회귀 질문에서 측정했습니다. 실제 회사 문서, 새 주제, 큰 자료실과 동시 사용자의 정확도·속도는 별도로 측정해야 합니다.',
    icon: <ListChecks size={18} />,
  },
]

export default function ProjectOverview({ sharedLibrary, canManageDocuments, onBack, onOpenDocuments, onOpenDemo, onTryExample, canTryExample, exampleActionLabel }: ProjectOverviewProps) {
  const [commandCopyStatus, setCommandCopyStatus] = useState<'copied' | 'failed' | ''>('')
  const evaluationCommand = 'python evaluation/run_evaluation.py --isolated --suite gold'

  async function copyEvaluationCommand() {
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard unavailable')
      await navigator.clipboard.writeText(evaluationCommand)
      setCommandCopyStatus('copied')
    } catch {
      setCommandCopyStatus('failed')
    }
  }

  return (
    <section className="project-page">
      <div className="project-hero">
        <div className="project-hero-copy">
          <button className="back-link" onClick={onBack}>
            <ArrowLeft size={16} /> 서비스로 돌아가기
          </button>
          <span className="page-kicker">문서담 프로젝트</span>
          <h1 tabIndex={-1}>
            사내 문서를
            <br />
            필요한 순간에<span className="project-mobile-title-break"><br /></span>{' '}찾을 수 있게.
          </h1>
          <p>
            PDF·DOCX·TXT를 찾아볼 수 있는 문서함, 근거를 확인하는 검색과 답변,
            원문으로 돌아가는 경로를 한곳에 묶었습니다. 답변과 임베딩은 로컬 모델에서 처리합니다.
          </p>
          <div className="project-tags">
            <span>React · FastAPI</span>
            <span>Ollama 로컬 모델</span>
            <span>외부 AI API 미사용</span>
          </div>
          <button type="button" className="button-primary project-demo-link" onClick={onOpenDemo}>규정 개정 시연 보기 <ArrowUpRight size={15}/></button>
        </div>
        <aside className="project-preview" aria-label="답변 화면 예시">
          <div className="project-preview-heading"><span>가상 문서 예시</span><BookOpen size={15} /></div>
          <div className="project-preview-question"><Search size={15} /><span>출장 정산은 언제까지야?</span></div>
          <div className="project-preview-answer">
            <strong>문서에서 확인한 내용</strong>
            <p>출장 비용은 복귀 후 7일 이내 정산합니다.</p>
          </div>
          <div className="project-preview-source"><FileText size={14} /><span>EXP-01.txt</span><small>정산 기한과 증빙 · 구간 2</small><ArrowUpRight size={13} /></div>
          <button className="project-preview-action" type="button" onClick={canTryExample ? onTryExample : onOpenDocuments}>{canTryExample ? exampleActionLabel : sharedLibrary ? '사내 문서 둘러보기' : '내 문서 둘러보기'} <ArrowUpRight size={14}/></button>
        </aside>
      </div>

      <nav className="project-toc" aria-label="프로젝트 소개 바로가기">
        <a href="#project-process">처리 흐름</a>
        <a href="#project-evaluation">회귀 평가</a>
        <a href="#project-principles">설계 원칙</a>
        <a href="#project-workflow">사용 흐름</a>
        <a href="#project-next-checks">다음 검증</a>
      </nav>

      <section className="project-block">
        <div className="project-block-heading">
          <div>
            <span className="section-overline">처리 흐름</span>
            <h2 id="project-process" tabIndex={-1}>파일에서 근거 있는 답변까지</h2>
          </div>
          <span>개발은 SQLite, 조직용 릴리스는 PostgreSQL/pgvector를 사용하며 두 구성 모두 지정된 로컬 Ollama 모델에 연결합니다.</span>
        </div>
        <div className="architecture-flow">
          {architecture.map((step, index) => (
            <Fragment key={step.step}>
              <article className="architecture-card">
                <span className="architecture-step">{step.step}</span>
                <div className="architecture-icon">{step.icon}</div>
                <h3>{step.title}</h3>
                <p>{step.description}</p>
              </article>
              {index < architecture.length - 1 && <span className="flow-arrow" aria-hidden="true">→</span>}
            </Fragment>
          ))}
        </div>
        <div className="stack-line">
          <Network size={15} />
          <span>React + Vite</span><i />
          <span>FastAPI</span><i />
          <span>배포: PostgreSQL + pgvector</span><i />
          <span>개발: SQLite</span><i />
          <span>Ollama</span>
        </div>
      </section>

      <section className="project-block evaluation-block">
        <div className="project-block-heading">
          <div>
            <span className="section-overline">개발용 회귀 평가</span>
          <h2 id="project-evaluation" tabIndex={-1}>기준 세트와 새 문서를 나눠 확인했습니다</h2>
          </div>
        <span>2026. 11. 11. · 로컬 Ollama · 격리된 평가 DB</span>
        </div>
        <div className="evaluation-context">
          <ListChecks size={16} />
          <p>기획서 기준으로 재구성한 가상 문서 3개와 36문항(답변 가능 24, 보류 12)을 로컬 모델로 다시 실행했습니다. 개발 중 같은 문항으로 보강했으므로 블라인드 성능 점수가 아닌 회귀 확인입니다.</p>
        </div>
        <div className="metric-grid">
          {metrics.map(metric => (
            <article className="metric-card" key={metric.label}>
              <span>{metric.label}</span>
              <strong>{metric.result}</strong>
              <small>{metric.detail}</small>
              <div className="metric-track" aria-hidden="true">
                <i style={{ width: `${metric.progress}%` }} />
              </div>
            </article>
          ))}
        </div>
        <div className="evaluation-comparison">
          <span>검색 방식별 Recall@5</span>
          <p>검색·답변·출처 24/24 <i /> 근거 없는 질문 보류 12/12 <i /> 중앙값 1.44초</p>
        </div>
        <div className="evaluation-context">
          <ListChecks size={16} />
          <p>
            별도 가상 문서에는 답변을 바꾸라는 지시문과 비슷한 기한, 명시되지 않은 비용을 넣었습니다. 최종 10문항에서 답변 가능 9/9의 답변·출처를 확인하고, 근거 없는 1문항은 보류했습니다. 금지 문구는 답변과 근거 발췌에서 노출되지 않았습니다.
            {' '}<a className="evaluation-report-link" href="/evaluation/injection_boundary_v17_20261111_194903.json" download="munsodam-injection-challenge.json">새 문서 점검 결과 JSON</a>
          </p>
        </div>
        <details className="evaluation-method-details">
          <summary><BookOpen size={15} aria-hidden="true"/><span>측정 방식과 한계</span><ChevronDown size={14} aria-hidden="true"/></summary>
          <div className="evaluation-note">
            <div>
              <p>
                골드 문항은 기획서 규칙으로 재구성했으며 최종 실행에서 검색·답변·출처 24/24, 보류 12/12였습니다. 복합 답변과 미기재 정책 처리 개선에 사용했으므로 블라인드 점수가 아닙니다. 개발 세트 12문항도 같은 코드로 다시 실행했습니다.
              </p>
              <p>
                결과는 자체 작성한 소규모 자료에 한정됩니다. 응답 시간은 이 PC의 한 번 실행 결과이며 동시 접속이나 실제 회사 문서의 성능을 뜻하지 않습니다. 핵심 문구 자동 채점은 동의어를 놓칠 수 있어 원문 출처를 함께 살펴야 합니다.
              </p>
              <span>
                <a className="evaluation-report-link" href="/evaluation/gold_20261111_195044.json" download="munsodam-gold-evaluation.json">골드 회귀 JSON</a>
                {' · '}
                <a className="evaluation-report-link" href="/evaluation/dev_20261111_194935.json" download="munsodam-dev-evaluation.json">개발 회귀 JSON</a>
                {' · '}
                <a className="evaluation-report-link" href="/evaluation/injection_boundary_v17_20261111_194903.json" download="munsodam-injection-challenge.json">새 문서 점검 JSON</a>
                {' · '}2026. 11. 11.
              </span>
            </div>
          </div>
        </details>
      </section>

      <section className="project-block decisions-block">
        <div className="project-block-heading">
          <div>
            <span className="section-overline">설계 원칙</span>
            <h2 id="project-principles" tabIndex={-1}>답보다 먼저 근거를 확인합니다</h2>
          </div>
        </div>
        <div className="decision-grid">
          {principles.map(principle => (
            <article key={principle.title}>
              {principle.icon}
              <h3>{principle.title}</h3>
              <p>{principle.description}</p>
            </article>
          ))}
        </div>
        <div className="repro-command">
          <span>같은 골드 세트 다시 실행</span>
          <code>{evaluationCommand}</code>
          <button type="button" onClick={() => void copyEvaluationCommand()} aria-label="평가 명령어 복사">
            {commandCopyStatus === 'copied' ? <Check size={13} /> : <Copy size={13} />}
            {commandCopyStatus === 'copied' ? '복사됨' : '명령어 복사'}
          </button>
          {commandCopyStatus && <span className={`repro-command-status ${commandCopyStatus}`} role="status" aria-live="polite" aria-atomic="true">
            {commandCopyStatus === 'copied' ? '복사했습니다.' : '복사할 수 없어요. 명령어를 직접 선택해 복사해 주세요.'}
          </span>}
        </div>
      </section>

      <section className="project-block workflow-block">
        <div className="project-block-heading">
          <div>
            <span className="section-overline">사용 흐름</span>
            <h2 id="project-workflow" tabIndex={-1}>찾은 다음에 확인하고 정리할 수 있게</h2>
          </div>
          <span>검색 화면뿐 아니라 문서를 읽고 관리하는 단계까지 연결했습니다.</span>
        </div>
        <div className="workflow-grid">
          {workflows.map(item => (
            <article key={item.title}>
              <span className="workflow-icon">{item.icon}</span>
              <div>
                <h3>{item.title}</h3>
                <p>{item.description}</p>
              </div>
            </article>
          ))}
        </div>
        <p className="workflow-footnote">
          {sharedLibrary
            ? `조직용 문서함은 초대받은 직원에게 공유됩니다. ${canManageDocuments ? '관리자만 파일을 변경하며 삭제 전에는 대상과 범위를 확인합니다.' : '일반 사용자는 원문 읽기·검색·질문만 할 수 있습니다.'}`
            : '개발용 문서함은 계정별로 분리됩니다. 삭제 전에는 대상 파일과 범위를 확인하며, 사용자가 추가한 파일만 검색 대상에 들어갑니다.'}
        </p>
      </section>

      <section className="project-block next-checks-block">
        <div className="project-block-heading">
          <div>
            <span className="section-overline">범위와 다음 검증</span>
            <h2 id="project-next-checks" tabIndex={-1}>다음 단계도 분명하게</h2>
          </div>
          <span>현재 구현의 한계와 확장 전에 확인할 일을 함께 적었습니다.</span>
        </div>
        <div className="decision-grid">
          {nextChecks.map(item => (
            <article key={item.title}>
              {item.icon}
              <h3>{item.title}</h3>
              <p>{item.description}</p>
            </article>
          ))}
        </div>
      </section>
    </section>
  )
}
