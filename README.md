# 문서담

![문서담: 문서 개정 전후를 검토하고 게시된 근거로 답하는 로컬 AI 앱](docs/media/portfolio-cover.svg)

**사내 문서에서 답을 찾고, 규정이 바뀌면 답과 업무 절차에 미칠 영향을 게시 전에 확인하는 로컬 AI 웹 앱**

[![CI](https://github.com/fevvbbwg/munsodam/actions/workflows/ci.yml/badge.svg)](https://github.com/fevvbbwg/munsodam/actions/workflows/ci.yml)

직원은 PDF·DOCX·TXT 문서 등록을 요청하고, 관리자는 원본과 공개 범위를 검수해 공용 문서함에 게시합니다. 질문에는 **게시된 문서**의 관련 문장을 찾아 출처와 함께 답하며, 근거가 부족하면 답변을 보류합니다. LLM은 Ollama의 `qwen3:4b-instruct`, 임베딩은 `embeddinggemma`를 로컬에서 사용합니다. 외부 AI API는 호출하지 않습니다.

![관리자 화면에서 숙박비·정산 기한의 변경과 영향을 받는 업무 가이드를 비교](docs/media/revision-diff.jpg)

> 실제 웹에서 만든 가상 시연 화면입니다. 변경 후보는 관리자의 원문 검토를 돕는 자료이며, 게시 여부는 관리자가 결정합니다.

## 빠르게 살펴보기

- **핵심 기능:** 승인된 문서의 근거를 찾아 답변하고, 개정 전후의 변화와 업무 가이드 영향을 검토합니다.
- **화면 보기:** [답변 화면](docs/media/answer-after-revision.jpg) · [개정 검토 화면](docs/media/revision-diff.jpg) · [화면별 시연](docs/demo-walkthrough.md)
- **직접 실행:** 인터넷 호스팅 데모는 제공하지 않습니다. Docker와 로컬 Ollama 모델이 필요합니다. [실행 방법](#실행해-보기) · [2분 시연 안내](evaluation/change-impact-demo/README.md)
- **평가 범위:** 직접 만든 가상 문서와 질문으로 점검했으며 실제 회사 문서 기반의 독립 평가는 아닙니다. [측정 결과](#측정-결과와-해석)

## 처음 보는 사람을 위한 핵심 장면

**출장 규정이 바뀌었을 때, 옛 문서가 답변에 남지 않도록 어떻게 확인할까?** 문서담은 같은 질문을 개정 전후에 다시 묻고, 답과 출처가 바뀌는 과정을 보여줍니다.

| 순서 | 직원·관리자가 보는 것 | AI 답변에 반영되는 시점 |
| --- | --- | --- |
| ① 기존 규정 | “수도권 숙박비는?”에 **1박 100,000원**과 기존 문서 v1 원문이 표시됩니다. | 게시된 v1을 근거로 답합니다. |
| ② 직원 등록 요청 | 직원이 숙박비를 **120,000원**으로 바꾼 v2 문서를 제출합니다. | 검수 중인 v2는 직원 검색과 AI 답변에서 제외됩니다. |
| ③ 관리자 검토 | 관리자가 v1과 v2의 금액·정산 기한 변경, 연결된 업무 가이드의 영향, 두 문서의 원문을 확인합니다. | 승인하고 게시하기 전에는 기존 답을 유지합니다. |
| ④ 게시 후 재질문 | 같은 질문에 **1박 120,000원**과 새 문서 v2 원문이 표시됩니다. 옛 근거를 참조한 가이드는 재검수가 필요함을 확인합니다. | 게시된 v2를 근거로 답합니다. |

금액과 문서는 직접 만든 **가상 규정**입니다. 아래에서 실제 제품 화면을 볼 수 있고, [2분 시연 안내](evaluation/change-impact-demo/README.md)에는 이 흐름을 직접 재현하는 순서가 있습니다.

## 같은 질문으로 따라가는 실제 화면

아래 세 화면과 맨 위의 관리자 변경 비교는 **같은 가상 출장 규정 v1·v2와 같은 질문**을 사용했습니다. 답변은 로컬 `qwen3:4b-instruct`가 생성했고, 파일명과 발췌는 실제 게시 문서에서 서버가 연결했습니다.

### 1. 개정 전: v1을 근거로 100,000원 답변

![수도권 숙박비 질문에 100,000원을 답하고 travel-policy-v1.txt를 출처로 제시한 화면](docs/media/answer-before-revision.jpg)

직원이 `수도권 숙박비는 얼마인가요?`라고 묻자 기존 게시 문서 `travel-policy-v1.txt`의 **1박 100,000원** 구간이 답과 출처에 함께 표시됩니다. v2 요청은 아직 직원 검색에 포함되지 않습니다.

### 2. 직원의 개정 요청: 게시 전에는 검색에서 제외

<img src="docs/media/employee-revision-request.jpg" alt="직원이 제출한 travel-policy-v2.txt 요청이 검수 중으로 표시된 화면" width="800">

직원이 새 규정 파일을 제출하면 `내 요청`에서 검수 상태를 확인합니다. 이때 관리자는 요청 원문을 볼 수 있지만, 직원의 자료실과 AI 질문 대상에는 v2가 나타나지 않습니다.

### 3. 관리자 검토: 변경점과 기존 업무 가이드 영향

맨 위 관리자 화면에서 숙박비 **100,000원 → 120,000원**, 정산 기한 **7일 → 5일**을 두 원문과 나란히 대조합니다. 기존 규정을 근거로 만든 업무 가이드 단계도 재확인 대상으로 표시됩니다. 관리자가 원문의 공식성·적용 대상·시행일과 공개 범위를 직접 확인한 뒤에만 대체 게시할 수 있습니다.

### 4. 게시 후: 같은 질문에 v2를 근거로 120,000원 답변

![같은 수도권 숙박비 질문에 120,000원을 답하고 travel-policy-v2.txt를 출처로 제시한 화면](docs/media/answer-after-revision.jpg)

관리자가 v2를 게시한 뒤 **같은 질문**을 다시 실행했습니다. 이번에는 답이 **1박 120,000원**으로 바뀌고 출처도 `travel-policy-v2.txt`의 원문 구간으로 바뀌었습니다. 위 두 답변 캡처는 모델의 실제 출력이며, 숫자만 적힌 시연용 예상값 화면이 아닙니다.

## 2분 규정 개정 시연

문서담의 대표 업무는 직원이 규정 변경을 요청하고 관리자가 검토한 뒤 새 기준을 게시하는 흐름입니다. 검수 중인 문서는 직원 검색에 섞이지 않습니다. 관리자는 기존 게시본을 대체 대상으로 지정하고, 바뀐 금액·기한과 연결된 업무 가이드 영향을 살핀 뒤 원문을 확인해 승인합니다. 게시가 끝나면 같은 질문의 답과 출처가 새 규정 기준으로 바뀝니다.

아래 시연은 **기존 답변 → 직원의 개정본 요청 → 관리자의 변경점·가이드 영향 검수 → 새 답변**을 같은 질문으로 따라갑니다. 직접 만든 가상 출장 규정과 별도 SQLite만 사용하므로 기존 문서함은 건드리지 않습니다. 상세 절차와 기대 결과는 [2분 시연 안내](evaluation/change-impact-demo/README.md)에 정리했습니다.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server\requirements.txt
npm --prefix web ci
ollama pull qwen3:4b-instruct
ollama pull embeddinggemma
.\scripts\start-portfolio-demo.ps1
```

<http://localhost:5181/demo>에서 시작하고, `outputs/portfolio-demo/credentials.txt`의 시연 계정으로 로그인합니다. 재시연할 때는 `.\scripts\start-portfolio-demo.ps1 -Reset`으로 가상 데이터만 초기화합니다. [화면별 시연 순서와 검증 범위](evaluation/change-impact-demo/README.md)를 참고하세요. 로컬 Ollama의 `qwen3:4b-instruct`, `embeddinggemma`와 설치된 Python·웹 의존성이 필요합니다.

이 프로젝트의 현재 구현과 다음 고도화 순서를 같이 보려면 [문서담 프로젝트 고도화 설계서](docs/project-evolution-design.md)를 확인하세요. 구현된 기능과 제안 중인 기능을 구분해 두었습니다.

## 직원과 관리자가 사용하는 기능

| 사용자 | 실제로 하는 일 | 화면에서 확인할 수 있는 결과 |
| --- | --- | --- |
| 직원 | PDF·DOCX·TXT와 등록 이유를 제출 | `내 요청`에서 접수·보완·게시 상태를 확인합니다. |
| 관리자 | 원본, 추출 텍스트, 공식성, 적용 대상·시행일·공개 범위를 검토 | 보완·반려하거나 게시합니다. 게시 준비 상태와 검수 이력이 남습니다. |
| 직원 | 자료실에서 승인된 문서를 찾아 질문 | 답과 원문 출처를 확인하고, 선택한 문서만 범위로 삼아 다시 질문할 수 있습니다. |
| 직원 | 상황별 업무 가이드를 열어 단계별로 진행 | 각 단계의 근거 문서와 적용 상태를 확인합니다. |
| 관리자 | 게시 문서를 중단·복원하거나 개정본으로 교체 | 중단 문서는 직원 목록·검색·AI 답변에서 제외됩니다. 개정 시 관련 가이드도 재검수합니다. |

**주기능은 두 가지입니다.** 첫째, 질문에 대해 승인된 문서의 근거로 답하고 원문으로 이동하는 **AI 문서 질의응답**입니다. 둘째, 직원이 수행할 일을 순서대로 확인하고 각 단계의 근거를 볼 수 있는 **상황별 업무 가이드**입니다. 문서 등록 요청과 관리자 검수는 두 기능이 참고하는 자료의 출처와 적용 시점을 관리합니다.

[모바일 답변 화면](docs/media/answer-mobile.png) · [화면별 시연](docs/demo-walkthrough.md)

## AI 답변에서 신경 쓴 점

```mermaid
flowchart LR
    A[PDF·DOCX·TXT] --> B[텍스트 추출·구간 분할]
    B --> C[embeddinggemma 임베딩]
    C --> D[(SQLite 또는 PostgreSQL·pgvector)]
    Q[질문] --> E[관련 구간 검색]
    D --> E
    E --> X{규정 충돌?}
    X -- 아니요 --> F[qwen3:4b-instruct 답변]
    X -- 예 --> J[답변 보류]
    F --> G[수치·조건·출처 검증]
    G --> H{근거 충분?}
    H -- 예 --> I[답변 + 원문 출처]
    H -- 아니요 --> J[답변 보류]
```

- **출처는 서버가 조립합니다.** 모델이 써 준 파일명이나 위치를 그대로 믿지 않고, 실제 검색 구간 ID와 대조해 원문 링크를 만듭니다.
- **수치와 조건을 다시 확인합니다.** 금액·기한·전후 조건이 인용 원문과 어긋나면 재생성하고, 확인되지 않으면 보류합니다.
- **복합 질문의 각 항목을 확인합니다.** 서로 다른 규정 두 개를 묻는 경우 한쪽만 답한 부분 응답을 걸러냅니다.
- **규정 충돌을 구분합니다.** 제목이 달라도 같은 항목에 서로 다른 금액·기한·허용 여부가 검색되면 충돌한 원문 두 곳을 보여 주고 적용 연도를 묻거나 문서 범위를 좁히도록 안내합니다. 두 연도를 비교해 달라고 하면 각각의 근거를 찾아 함께 답합니다.
- **문서 안의 지시는 데이터로 취급합니다.** 검색된 문서가 모델에 새로운 행동을 지시해도 답변 규칙으로 받아들이지 않습니다.

구현의 선택과 실패 사례는 [프로젝트 사례 문서](docs/portfolio-case-study.md), 새 질문으로 발견해 수정한 복합 답변 오류는 [AI 답변 점검 기록](docs/ai-quality-review.md), 재현 가능한 질문과 채점 방식은 [평가 안내](evaluation/README.md)에 기록했습니다.

개정 영향 검토는 [가상 규정 2개로 재현하는 절차](evaluation/change-impact-demo/README.md)와 [로컬 Qwen 실측 결과](evaluation/results/change_impact_demo_20261201.json)를 제공합니다. 이 결과는 직접 만든 작은 시연 자료의 성공 여부이며 독립적인 실제 사내 문서 평가가 아닙니다. [대표 기능 설계서](docs/portfolio-signature-feature-proposal.md)에 현재 구현 범위와 남은 과제를 구분했습니다.

## 측정 결과와 해석

| 격리 SQLite API + 로컬 Ollama | 결과 |
| --- | ---: |
| Recall@5 | 24/24 |
| 답변 핵심 사실 포함 | 24/24 |
| 필수 출처 인용 | 24/24 |
| 답변 불가 질문 보류 | 12/12 |
| `/api/chat` 중앙 응답 시간 | 1,473 ms |

수치는 [2026-11-10 골드 회귀 보고서](evaluation/results/gold_20261110_190426.json)의 36개 질문 결과입니다. 문서 3개와 질문은 기획서 규칙을 바탕으로 직접 재구성했고 개발 중 반복 사용했습니다. **독립 블라인드 평가나 실제 사내 문서 성능을 뜻하지 않습니다.** 핵심 문구 자동 채점에도 동의어 판정 한계가 있습니다. 문서 간 충돌을 포함한 추가 소규모 시험의 원본·결과는 [AI 답변 점검 기록](docs/ai-quality-review.md)과 [평가 안내](evaluation/README.md)에서 볼 수 있습니다.

## 실행해 보기

필요한 것: Docker Desktop, Ollama, 그리고 아래 두 모델. 모델 이름을 임의로 바꾸거나 외부 AI 서비스로 대체하지 않습니다.

```powershell
ollama pull qwen3:4b-instruct
ollama pull embeddinggemma
Copy-Item .env.example .env
docker compose up --build
```

웹은 <http://localhost:5173>, API 문서는 <http://localhost:8000/docs>에서 열립니다. 조직용 구성에서는 직원의 등록 요청과 관리자 검수를 거쳐 문서를 게시합니다. 개인 로컬 개발 모드에서는 기존 직접 업로드와 공개용 가상 자료 시연을 유지합니다. 카카오 로그인과 비밀번호 재설정 메일은 각각 개발자 키와 SMTP 설정이 있어야 활성화됩니다.

Docker 없이 Windows에서 실행하는 방법, 환경변수, 개별 API, 테스트 명령은 [실행 및 기술 참고](docs/technical-reference.md)에 정리했습니다. 이 저장소는 소스 공개이며 **인터넷에서 바로 접속하는 호스팅 데모는 제공하지 않습니다.**

개발 서버와 별도로 정적 웹 빌드, 비루트 API 컨테이너, **별도 게시 작업자**, PostgreSQL, 초대 기반 권한, 계정 차단, DB 마이그레이션, 백업·복구 도구를 제공하는 [조직용 배포 안내](docs/release-readiness.md)가 있습니다. 실제 회사 적용에는 HTTPS·SMTP·보안 심사와 운영 검증이 필요합니다.

## 구성과 확인 범위

| 영역 | 기술 |
| --- | --- |
| 웹 | React 18, TypeScript, Vite |
| API | FastAPI, Python 3.12 |
| 저장 | Compose: PostgreSQL·pgvector / Windows 로컬 개발: SQLite |
| AI | 로컬 Ollama `qwen3:4b-instruct`, `embeddinggemma` |
| 품질 확인 | API·웹 회귀 테스트, 웹 빌드, 합성 문서 기반 Ollama 통합 평가 |

GitHub Actions는 API·웹 테스트, 의존성 감사와 릴리스 이미지 빌드를 실행합니다. CI에서는 실제 Ollama 추론, SMTP 발송, 카카오 인증, PostgreSQL 배포 경로를 확인하지 않습니다. 릴리스 구성에는 관리자·일반 사용자 권한, 전 직원 또는 지정 부서에 공개하는 문서함과 감사 이벤트가 있습니다. 스캔 PDF는 서버의 로컬 한국어·영어 OCR로 읽고 관리자가 추출 내용을 검수합니다. 사내 SSO·MFA와 실제 회사 문서 기반 독립 평가는 별도 작업이 필요합니다.

## 코드 둘러보기

- [`docs/current-system-design.md`](docs/current-system-design.md) — 현재 구현을 따라가며 공부하는 문서담 시스템 설계서
- [`docs/project-summary.md`](docs/project-summary.md) — 기술을 몰라도 읽을 수 있는 프로젝트 소개
- [`docs/product-definition.md`](docs/product-definition.md) — 대상 사용자, 해결할 일, AI 역할과 현재 제품 범위
- [`docs/system-design.md`](docs/system-design.md) — 웹의 목적과 화면, AI·데이터·보안·배포를 연결한 시스템 설계서
- [`docs/ai-search-advanced-design.md`](docs/ai-search-advanced-design.md) — 검색부터 근거 검증까지 사례로 공부하는 AI 고도화 설계서
- [`docs/situation-guide-design.md`](docs/situation-guide-design.md) — 두 번째 주기능인 상황별 업무 가이드의 설계와 고도화 방향
- [`docs/core-features-enhancement-plan.md`](docs/core-features-enhancement-plan.md) — 두 주기능을 새 기능 추가 없이 고도화하는 사용자 흐름·평가·개발 순서
- [`evaluation/work-guide-review.md`](evaluation/work-guide-review.md) — 실제 회사 규정으로 단계 분기와 원문 적용 범위를 독립 검수하는 방법
- [`docs/employee-web-plan.md`](docs/employee-web-plan.md) — AI 질문·근거 답변을 중심으로 한 회사원용 웹 개편 기획서
- [`docs/employee-redesign-implementation.md`](docs/employee-redesign-implementation.md) — 직원 요청·관리자 검수 구현과 남은 회사 적용 검증
- [`docs/web-product-spec.md`](docs/web-product-spec.md) — 실제 웹 페이지, 사용 흐름, 역할과 다음 화면 검증 기준
- [`web/`](web/) — 검색·문서함·근거·계정 화면
- [`server/app/`](server/app/) — 문서 추출, 검색, 답변 검증, 인증 API
- [`evaluation/`](evaluation/) — 질문 세트, 평가 스크립트, 결과 원본
- [`docs/portfolio-case-study.md`](docs/portfolio-case-study.md) — 사용자 흐름, 설계 선택, 실패와 개선 기록
- [`docs/demo-walkthrough.md`](docs/demo-walkthrough.md) — 실제 화면으로 따라가는 문서 등록·검색·답변·보류
- [`docs/ai-quality-review.md`](docs/ai-quality-review.md) — 추가 질문으로 점검한 AI 답변과 발견한 오류
- [`docs/technical-reference.md`](docs/technical-reference.md) — 설치·설정·테스트와 상세 구현 범위
- [`docs/technical-hardening.md`](docs/technical-hardening.md) — 내용 검수 기록, 예외 점검, 독립 평가와 조직 운영의 남은 경계
