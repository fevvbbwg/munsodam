# 문서담 현행 시스템 설계서

> 코드 기준: 2026-11-28. 이 문서는 앞으로 만들 기능이 아니라 **현재 저장소에 구현된 동작**을 설명한다. 제품 소개는 [제품 정의서](product-definition.md), 배포 절차는 [배포 준비 문서](release-readiness.md), 장기 개선안은 [상황별 업무 가이드 설계안](situation-guide-design.md)에서 따로 볼 수 있다.

## 1. 어떤 웹인가

문서담은 회사원이 사내 규정과 절차를 질문하고, **관리자가 게시한 문서**에서 답과 원문 근거를 확인하는 웹이다. 직원은 필요한 파일을 등록 요청으로 제출한다. 관리자는 파일의 공식성, 분류, 시행일, 공개 범위를 확인해 게시한다. 두 번째 주기능인 **상황별 업무 가이드**는 승인된 문서의 문장에 연결된 단계와 직원의 상황 입력을 조합해 개인 체크리스트를 만든다.

| 역할 | 주로 하는 일 | 결정할 수 없는 일 |
| --- | --- | --- |
| 직원 | 질문·문서 검색, 허용된 원문 열람, 문서 등록 요청, 자기 업무 가이드 관리 | 문서 직접 게시, 다른 직원 요청 열람, 공식 결재 완료 처리 |
| 관리자 | 등록 요청 검수·게시·중단, 공개 범위와 부서 관리, 업무 가이드 템플릿 승인 | AI 검토 결과만으로 자동 게시 |
| 업무 내용 담당자 | 자신에게 지정된 요청 원본을 열고 내용·예외·시행 기준을 확인해 승인 | 문서 게시·공개 범위 결정 |
| AI | 근거 후보 검색, 질문 답변과 검토용 요약 초안 생성 | 문서 공식성·승인·규정 적용 여부의 최종 결정 |

핵심 규칙은 **등록 요청과 게시 문서를 분리**하는 것이다. 파일에서 글자가 추출돼도 관리자가 게시하기 전에는 직원 검색과 AI 답변의 근거가 되지 않는다.

## 2. 전체 구조

```mermaid
flowchart LR
    E[직원·관리자 브라우저] --> W[React 18 + TypeScript]
    W --> P[같은 출처 API 프록시]
    P --> A[FastAPI]
    A --> D[(PostgreSQL + pgvector)]
    A --> F[(원본 파일 저장소)]
    A --> O[로컬 Ollama]
    O --> Q[qwen3:4b-instruct]
    O --> M[embeddinggemma]
    A --> X[Poppler + Tesseract OCR]
    R[게시 작업자·운영 구성] --> D
    R --> F
    R --> O
```

| 구성 | 실제 선택과 이유 |
| --- | --- |
| 웹 | React, TypeScript, Vite. 화면과 입력 상태를 관리하고 같은 출처의 `/api`를 호출한다. |
| API | Python 3.12, FastAPI. 인증·권한·문서 상태·검색·답변 검증을 서버에서 결정한다. |
| 데이터 | 운영은 PostgreSQL 16 + pgvector, Windows 로컬 개발은 SQLite를 사용한다. SQLite에서는 벡터를 JSON으로 저장하고 Python에서 유사도를 계산한다. |
| 원본 | PDF·DOCX·TXT 바이트를 파일 저장소에 두고, 메타데이터·텍스트 구간·벡터는 DB에 둔다. |
| AI | **로컬 Ollama만** 사용한다. 답변은 `qwen3:4b-instruct`, 768차원 임베딩은 `embeddinggemma`다. 지정 모델이 없으면 다른 모델이나 외부 AI API로 대체하지 않는다. |
| OCR | 글자가 없는 PDF 페이지를 Poppler로 이미지화하고 Tesseract의 한국어·영어 모델로 읽는다. |

운영 Compose에는 `web`, `api`, `worker`, `db` 네 서비스가 있다. `web`은 빌드된 정적 파일을 Nginx로 제공하고 `/api`를 내부 API로 전달한다. `worker`는 관리자 게시 요청을 백그라운드에서 처리한다. 로컬 개발에서는 게시 처리를 API 요청 안에서 수행한다. [운영 구성](../docker-compose.release.yml)과 [로컬 시작 스크립트](../scripts/start-app.ps1)를 참고한다.

## 3. 사용자가 거치는 화면

| 경로 | 화면과 목적 |
| --- | --- |
| `/`, `/documents`, `/documents/:id` | 질문·검색, 승인 문서함, 페이지·제목 위치와 원본 확인 |
| `/requests/new`, `/requests`, `/requests/:id` | 직원의 문서 등록 요청, 진행 상태와 보완·게시 결과 확인 |
| `/work-guides`, `/work-guides/new`, `/work-guides/:id` | 승인된 절차 선택, 상황 입력, 개인 단계 확인·체크 |
| `/admin`, `/admin/requests`, `/admin/requests/:id` | 관리자의 요청 검수와 게시 결정 |
| `/admin/documents`, `/admin/legacy-documents`, `/admin/work-guide-templates` | 게시 문서 관리, 기존 문서 재검토, 가이드 템플릿 관리 |
| `/favorites`, `/saved`, `/activity` | 현재 브라우저에 저장한 즐겨찾기·근거·질문 기록 |
| `/account`, `/guide`, `/about` | 계정 관리, 사용 안내, 제품 소개 |

로그인·가입·아이디 확인·비밀번호 재설정 화면도 별도로 있다. 브라우저의 즐겨찾기와 검색 기록은 서버의 회사 문서 DB와 분리되며 기기 간 자동 동기화되지 않는다. 화면 경로는 [라우트 코드](../web/src/routePage.mjs), 로그인 화면은 [인증 UI](../web/src/auth.tsx)에서 확인할 수 있다.

## 4. 문서가 게시되기까지

```mermaid
flowchart TD
    U[직원: 파일·제목·등록 이유 제출] --> V[형식·크기·텍스트 추출 검사]
    V --> S[(비공개 요청 파일·미리보기 저장)]
    S --> A[관리자: 원본·추출문·공식성 검수]
    A -->|보완 필요| B[직원 재제출]
    B --> V
    A -->|반려| N[종료]
    A -->|승인| C[분류·시행일·공개 범위 확정]
    C --> J[게시 처리: 원본 해시 재확인·재추출]
    J --> I[구간 분할·임베딩 생성]
    I --> P[게시 상태 전환]
    P --> L[허용된 직원의 문서함·검색·답변에 표시]
    J -->|실패| F[게시 실패·관리자 재시도]
    I -->|실패| F
```

1. 요청은 PDF·DOCX·TXT, 파일당 20MB 이하만 받는다. PDF는 페이지, DOCX는 문단·표와 제목 경로, TXT는 제목과 본문을 추출한다. 기본 검색 구간은 1,000자이고 150자를 겹친다.
2. 스캔 PDF는 글자가 없는 페이지에만 로컬 OCR을 적용한다. OCR 결과가 빈 페이지가 있으면 일부 내용이 빠진 채 게시되지 않도록 거절한다. OCR은 최대 30쪽·전체 180초로 제한한다. **오인식은 가능**하므로 관리자 화면에 원본 대조 안내를 둔다.
3. 요청 원본은 게시 문서와 다른 경로에 저장하고 SHA-256을 기록한다. 관리자에게는 추출 텍스트 앞 12,000자의 미리보기를 제공한다. 게시 직전 원본 해시와 재추출 미리보기의 일치를 확인한다.
4. 관리자가 제목·8개 대분류 중 한 분류와 하위 분류·시행일·공개 범위를 확정한다. 운영에서 새 등록 요청을 게시하려면 지정된 업무 담당자가 자기 계정으로 현재 원본을 승인해야 한다. 재제출하면 다시 승인받는다. 담당자의 직무 적격성은 아직 사내 인사·결재 체계와 연결되지 않았다. 시행 예정 날짜를 현재 규정처럼 미리 게시할 수 없다. 기준 날짜는 한국 시간이다.
5. 요청 상태는 `submitted → in_review → publishing → published`가 기본 경로다. `needs_changes`, `rejected`, `withdrawn`, `publish_failed`도 있다. 상태 변경은 요청의 `version`을 비교해 동시 검수 충돌을 막는다. 운영 작업자가 중단되면 명시적 재시도를 요구한다.
6. 기존 문서를 대체하면 새 문서가 준비된 뒤 이전 문서를 `superseded`로 전환한다. 중단 문서는 검색에서 빠진다. 승인 기록 없는 오래된 직접 등록 문서는 `legacy_review`에 격리해 관리자가 다시 검수한다.

관련 코드: [요청·게시 상태](../server/app/document_requests.py), [텍스트 추출·OCR](../server/app/extraction.py), [게시 작업자](../server/app/publication_worker.py), [분류표](../server/app/document_categories.py).

자료실 분류는 관리자가 게시할 때 대분류와 하위 분류를 함께 확정한다. 현재 대분류는 **인사·근태, 출장·경비, 재무·구매, IT·보안, 총무·시설, 영업·고객, 업무 운영, 법무·준법**의 8개다. 이 분류는 문서를 찾기 쉽게 하는 탐색 기준이고, 실제 열람 허가는 별도의 `access_scope`와 `access_department`가 결정한다.

## 5. 질문과 답변의 처리

```mermaid
flowchart TD
    Q[직원 질문] --> A[로그인·문서 공개 범위 검사]
    A --> R[게시·시행·검색 준비된 구간 검색]
    R --> E[embeddinggemma 의미 검색 + 단어 검색]
    E --> G[관련성·연도·상충 규정 검사]
    G -->|근거 부족·충돌| H[보류와 이유 표시]
    G -->|근거 후보 있음| L[qwen3:4b-instruct 답변 후보]
    L --> C[출처 ID·수치·기한·승인자·허용 여부 대조]
    C -->|검증 실패| H
    C -->|검증 통과| O[짧은 답 또는 자세한 답 + 근거·원문 링크]
```

검색 API는 `vector`(의미), `keyword`(단어), `hybrid`(두 순위 결합)를 제공한다. 운영 환경의 의미 검색은 pgvector 코사인 거리를 사용한다. 질문의 뜻과 다른 가까운 문서가 근거처럼 보이지 않도록 거리 기준과 단어 일치 기준을 적용한다. 결과에는 문서, 발췌, PDF 쪽 또는 제목 경로가 포함된다.

답변 API는 승인·게시되고 오늘 적용되며 사용자에게 공개된 구간만 사용한다. 질문에 여러 항목이 있으면 항목별 근거를 확인하고, 요약 요청은 관련 구간을 모아 짧게 정리한다. 모델에는 문서 내용을 **검토 대상 데이터**로 전달하고, 문서 안에 섞인 모델 지시문을 제거한다. 모델이 돌려준 출처 순번·금액·기한·승인자·허용/금지 결론을 서버가 원문과 대조한다. 예외를 명시적으로 묻는 질문에서 관련 원문의 예외를 답변이 완전히 생략하면 검증을 통과하지 못한다. 잘못된 답변은 제한적으로 재시도하거나 원문에서 확인 가능한 문장만 사용하며, 끝내 검증되지 않으면 보류한다. 이 검사가 규정의 모든 의미를 증명하는 것은 아니다.

예를 들어 “출장비는 얼마야?”에 정해진 금액이 없다면 다른 숫자를 골라 답하지 않는다. “출장비 관련 규정을 요약해 줘”처럼 넓게 묻는 경우에는 관련 절차·조건을 요약하고 근거를 붙인다. “문서 전체를 보여 줘”는 원문으로 이동하는 흐름을 사용한다.

관련 코드: [검색·답변 API](../server/app/main.py), [근거 검사](../server/app/answer_grounding.py), [문서 지시문 처리](../server/app/evidence_safety.py).

## 6. 상황별 업무 가이드

관리자가 승인 문서의 **실제 문장 구간**에 각 단계를 연결해 템플릿을 만든다. 단계 제목·설명·시점과 조건 값은 연결한 인용문 안에서 확인되어야 한다. 관리자는 적용 대상과 시행일을 확인한 뒤 템플릿을 승인한다. 직원에게는 자기 부서에서 읽을 수 있고 현재 유효한 근거가 모두 연결된 템플릿만 보인다.

직원이 날짜·선택형 상황을 입력하면 서버가 단계별로 `todo`(해당), `skipped`(비해당), `needs_input`(입력 필요)을 계산한다. 한 단계에 최대 5개의 선택·날짜 조건을 `all`(모두) 또는 `any`(하나라도)로 묶을 수 있다. 아직 모르는 입력을 거짓으로 단정하지 않는다. 직원의 `waiting`·`done` 체크는 **개인 진행 기록**이며 실제 결재나 비용 지급 결과를 뜻하지 않는다.

문서가 중단·대체되거나 직원 부서가 바뀌어 근거를 읽을 수 없으면 해당 단계의 체크를 막고 인용문을 숨긴다. 새 템플릿 개정이 승인되면 기존 계획의 달라진 단계를 재확인 대상으로 표시한다. 관리자가 문서의 의미와 예외까지 직접 검수해야 하며, 현재 코드는 자유 입력을 AI가 해석해 새로운 업무 단계를 자동으로 만드는 구조가 아니다. [가이드 API와 조건 계산](../server/app/work_guides.py), [가이드 화면](../web/src/components/WorkGuidesPage.tsx).

## 7. 데이터와 권한 경계

```mermaid
erDiagram
    USER ||--o{ USER_SESSION : has
    USER ||--o{ DOCUMENT_REQUEST : submits
    DOCUMENT_REQUEST ||--o{ DOCUMENT_REQUEST_EVENT : records
    DOCUMENT_REQUEST ||--o| DOCUMENT : publishes
    DOCUMENT ||--o{ DOCUMENT_CHUNK : splits
    USER ||--o{ WORK_GUIDE_PLAN : owns
    WORK_GUIDE_TEMPLATE ||--o{ WORK_GUIDE_PLAN : snapshots
    USER ||--o{ ANSWER_FEEDBACK : writes
    USER ||--o{ USER_DEPARTMENT_EVENT : audited
```

| 데이터 | 중요한 필드와 규칙 |
| --- | --- |
| `users`, `user_sessions` | 역할, 부서, 활성 여부; 서버 세션은 HttpOnly 쿠키로 연결한다. |
| `document_requests`, `document_request_events` | 제출 원본·제안 메타데이터, 관리자 결정, 상태 버전과 변경 기록을 보관한다. |
| `documents`, `document_chunks` | 게시·추출·인덱싱 상태, 공개 범위, 시행일, 원본 경로, 위치별 텍스트와 768차원 벡터를 저장한다. |
| `work_guide_templates`, `work_guide_plans` | 승인된 절차와 개인 입력·단계 체크를 분리한다. 계획에는 생성 시점의 단계 스냅샷이 들어간다. |
| `audit_events`, `user_department_events`, `answer_feedback` | 문서·검색 행동 감사, 부서 변경 기록, 사용자의 답변 평가를 보관한다. |

운영에서 일반 직원은 `company` 공개 문서와 **자기 부서가 지정된** `department` 공개 문서만 읽는다. 관리자는 공개 범위를 변경할 수 있고, 제한 문서를 전 직원으로 넓히거나 다른 부서로 옮길 때 별도 확인을 요구한다. 문서 목록·상세·원본 받기·검색·답변·가이드 근거에 같은 접근 규칙을 적용한다. 공개 권한이 사라진 개인 가이드 응답은 이전 원문 인용과 단계 제목을 가린다. 요청 원본은 요청자와 관리자만 볼 수 있다. [권한 규칙](../server/app/document_acl.py), [계정 부서 관리](../server/app/admin_users.py).

## 8. 계정과 실행 모드

- 이메일 가입·로그인은 PBKDF2 비밀번호 해시와 서버 세션 쿠키를 사용한다. 비밀번호 변경·재설정과 복구 코드가 있다. SMTP를 설정하면 재설정 메일을 보낼 수 있다.
- 운영에서는 이메일에 묶인 일회용 초대로 가입하고 일반 직원은 `member` 역할을 받는다. 로컬 개발 모드는 별도 시연용 가입과 계정별 문서 경계를 허용한다.
- 카카오 로그인은 키를 설정한 **로컬 개발 모드에서만** 가능하다. 조직용 운영 모드에서는 비활성화한다.
- 운영은 HTTPS 웹 주소와 Secure 쿠키를 요구한다. 상태 변경 요청의 `Origin`을 확인하고, API 응답 캐시를 막는다. Nginx는 운영 진단 `/api/ready`와 API 스키마를 외부에서 숨긴다.

관련 코드: [인증·세션](../server/app/auth.py), [인증 API](../server/app/main.py), [운영 환경 검사](../server/app/config.py), [Nginx 설정](../web/nginx.release.conf).

## 9. 대표 API 지도

| 영역 | 주요 경로 |
| --- | --- |
| 인증·상태 | `GET /api/auth/me`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/health`, `GET /api/ready` |
| 직원 요청 | `POST /api/document-requests`, `GET /api/document-requests`, `POST /api/document-requests/{id}/resubmit` |
| 내용 확인 | `GET /api/content-reviews`, `POST /api/document-requests/{id}/approve-content`, `POST /api/admin/document-requests/{id}/assign-content-reviewer` |
| 관리자 검수 | `GET /api/admin/document-requests`, `POST /api/admin/document-requests/{id}/publish`, `POST /api/admin/document-requests/{id}/retry-publish` |
| 게시 문서 | `GET /api/documents`, `GET /api/documents/{id}`, `GET /api/documents/{id}/file`, `GET /api/documents/{id}/outline` |
| 검색·답변 | `POST /api/search`, `POST /api/chat`, `POST /api/answer-feedback` |
| 검수·개정 | `GET /api/admin/answer-feedback`, `POST /api/admin/answer-feedback/{id}/resolve`, `GET /api/admin/documents/{id}/comparison`, `GET /api/document-changes` |
| 업무 가이드 | `GET /api/work-guides/templates`, `POST /api/work-guides/plans`, `PATCH /api/work-guides/plans/{id}/inputs`, `GET /api/work-guides/admin/templates` |

운영 API 계약은 실행 중인 FastAPI의 OpenAPI로 확인할 수 있지만, 운영 웹 프록시에서는 이 경로를 숨긴다. 새 기능을 붙일 때는 화면 버튼뿐 아니라 **요청 상태, 권한 검사, DB 변경, 실패 후 재시도**를 함께 설계해야 한다.

## 10. 실행과 검증

로컬 PC에서는 Ollama와 지정 모델을 준비한 뒤 저장소 루트에서 `./scripts/start-app.ps1`을 실행한다. 기본 웹 주소는 `http://127.0.0.1:5173/`, API는 `http://127.0.0.1:8000/`이다. 운영 구성은 [배포 준비 문서](release-readiness.md)의 Compose·HTTPS 프록시 절차를 따른다. `/api/health`는 API 생존만, `/api/ready?force=true`는 DB·Ollama·지정 모델의 실제 동작을 확인한다.

2026-11-18 기준으로 API 회귀 테스트 **174개**, 웹 테스트 **86개**와 웹 빌드가 통과했다. 이전 PostgreSQL 리비전에서 현재 리비전으로의 마이그레이션과 릴리스 이미지의 한국어 OCR도 임시 환경에서 확인했다. 테스트 자료는 주로 개발자가 만든 가상 문서이므로 실제 회사 규정의 정확도나 운영 부하를 보증하지 않는다. 평가 명령과 결과 형식은 [AI 평가](../evaluation/README.md), 실제 규정의 독립 검수 절차는 [업무 가이드 평가](../evaluation/work-guide-review.md)에 있다.

## 11. 현재 남은 경계

1. 실제 회사 문서와 독립 검수 정답으로 검색·답변·가이드 적용 정확도를 측정해야 한다. 현재 저장소에는 그 자료가 없다.
2. 스캔 PDF OCR은 글자를 잘못 읽을 수 있다. 관리자가 원본과 미리보기를 확인해야 하며, 미리보기는 앞 12,000자만 제공한다.
3. 권한은 전 직원 또는 한 부서 공개까지다. 직급·프로젝트별 정책, 사내 SSO·MFA, 입퇴사 자동 연동은 구현되지 않았다.
4. 생산 환경에는 HTTPS 프록시·SMTP·백업 보관·모니터링·목표 동시 사용자 수에 맞춘 부하 시험과 보안 심사가 별도로 필요하다.
5. 브라우저에 저장한 검색 기록·즐겨찾기·근거는 서버에 동기화되지 않는다.

### 코드를 공부하는 순서

1. [화면 경로](../web/src/routePage.mjs)에서 어떤 페이지가 있는지 본다.
2. [요청 상태 전환](../server/app/document_requests.py)과 [DB 모델](../server/app/models.py)로 승인 경계를 확인한다.
3. [추출·OCR](../server/app/extraction.py) → [임베딩·검색·답변](../server/app/main.py) 순서로 AI 처리 경로를 따라간다.
4. [문서 권한](../server/app/document_acl.py)과 [가이드 조건](../server/app/work_guides.py)에서 결과가 사용자마다 달라지는 이유를 본다.
5. [테스트](../server/tests/)와 [평가 안내](../evaluation/README.md)로 어떤 동작을 확인했고 무엇이 아직 검증되지 않았는지 대조한다.
