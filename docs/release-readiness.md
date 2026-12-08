# 조직용 배포 및 운영

문서담은 한 회사가 독립 인스턴스 하나를 쓰는 구성입니다. 초대받은 직원은 공개 범위가 허용한 문서를 검색하고 원문을 확인하며, 새 문서의 등록을 요청할 수 있습니다. 관리자는 요청 파일과 전 직원·특정 부서 공개 범위를 검수해 게시하고, 게시를 중단·복원하거나 재처리합니다. 여러 회사를 한 인스턴스에 분리하는 기능은 없습니다.

## 어떤 점이 개발 실행과 다른가요?

| 항목 | 로컬 개발 실행 | 릴리스 구성 |
| --- | --- | --- |
| 웹 | Vite 개발 서버 | React·TypeScript를 빌드한 정적 파일을 Nginx가 제공 |
| 데이터베이스 | Windows 로컬은 SQLite 사용 가능 | PostgreSQL·pgvector 필수 |
| API | 로컬 환경 설정 | 비루트 사용자로 실행, 외부 직접 포트 공개 없음 |
| 로그인 쿠키 | HTTP 로컬 개발 허용 | `Secure` 쿠키 필수 |
| 접속 주소 | `localhost` 허용 | HTTPS `APP_ORIGIN` 필수 |
| 데이터 | 로컬 파일 또는 개발 볼륨 | 문서와 DB를 별도 영속 볼륨에 저장 |
| 문서 권한 | 계정별 개인 문서 | 전 직원 또는 지정 부서 열람, 관리자만 변경·부서 배정 |
| DB 변경 | 개발용 자동 테이블 생성 | Alembic 버전별 마이그레이션 |

릴리스 구성은 웹 컨테이너의 8080 포트를 **호스트의 127.0.0.1에만** 연결합니다. 외부 접속에는 별도 HTTPS 역방향 프록시가 필요합니다. 웹의 `/api/` 요청은 내부 API 컨테이너로 전달되며, API와 DB는 호스트 포트를 열지 않습니다.

## 설정 및 실행

1. Docker Desktop과 Ollama를 실행하고 `qwen3:4b-instruct`, `embeddinggemma`를 로컬에 설치합니다.
2. `.env.release.example`을 프로젝트 루트의 `.env.release`로 복사합니다. 이 파일은 Git에서 제외됩니다. `APP_ORIGIN`에는 실제 HTTPS 주소를, `POSTGRES_PASSWORD`에는 20자 이상의 고유한 비밀번호를 넣습니다. 서버가 DB 주소를 만들 때 특수 문자를 인코딩합니다. 예시 값을 그대로 쓰면 API가 시작되지 않습니다.
3. HTTPS 역방향 프록시가 외부 주소를 `127.0.0.1:8080`으로 전달하도록 구성합니다. TLS 인증서와 프록시 운영은 이 저장소 밖에서 관리합니다.
4. 프로젝트 루트에서 실행합니다.

```powershell
docker compose --env-file .env.release -f docker-compose.release.yml up --build -d
docker compose --env-file .env.release -f docker-compose.release.yml ps
```

API 컨테이너 **내부의** `/api/ready?force=true`에서 데이터베이스, Ollama, 두 모델의 `available`·`functional` 값을 확인합니다. `worker` 서비스도 실행 중인지 확인해야 직원 요청의 게시 작업이 완료됩니다. 웹 프록시는 상세 준비 상태와 API 스키마를 공개하지 않습니다. 웹은 로그인 사용자에게 제한된 `/api/capabilities`로 모델 설치 여부와 화면 기능을 판단합니다. `/api/health`는 프로세스 생존만 확인하므로 배포 준비 판정에 사용하지 않습니다. 웹의 회원가입·로그인, 직원 등록 요청·관리자 검수·게시·검색·답변·게시 중단도 HTTPS 주소에서 다시 확인해야 합니다.

최초 관리자 계정은 운영 콘솔에서 발급한 일회용 초대 코드로 가입합니다. 코드는 지정 이메일에만 유효하며 기본 유효기간은 24시간입니다. 직원은 기본 `member` 권한으로 초대합니다. 개인 카카오 앱을 통한 가입은 운영에서 비활성화됩니다.

```powershell
docker compose --env-file .env.release -f docker-compose.release.yml exec -T api python -m app.invites create admin@company.example --role admin
docker compose --env-file .env.release -f docker-compose.release.yml exec -T api python -m app.invites create employee@company.example --role member
```

`python -m app.invites list`로 초대 상태를 확인하고 `revoke <code>`로 미사용 코드를 철회할 수 있습니다. 코드는 한 번만 출력되므로 안전한 사내 채널로 전달해야 합니다. 비밀번호 재설정 메일을 쓰려면 회사에서 승인한 SMTP 설정을 `.env.release`에 넣고 실제 수신까지 점검해야 합니다.

2026년 11월 11일에는 별도 임시 Docker 프로젝트에서 정적 웹, PostgreSQL, 두 로컬 모델, 신규·기존 DB 마이그레이션을 확인했습니다. `evaluation/smoke_release.py`로 관리자·일반 사용자 초대, 공용 문서 읽기, 일반 사용자 변경 차단, 계정 비활성화, pgvector 검색, 근거 답변, 삭제를 확인했습니다. 최신 및 이전 스키마 백업을 다른 임시 인스턴스에 복원해 로그인·원본 바이트·검색 인덱스도 검증했습니다. API 단위 테스트 123개, 웹 테스트 78개와 프로덕션 빌드가 통과했습니다. 5명 동시 검색·답변 시험에서는 오류가 없었고 검색 p95 0.09초, 답변 p95 2.79초였습니다. 모두 가상 데이터와 루프백 `.invalid` 주소에서 측정했으므로 실제 회사 문서·사용자 수·HTTPS 성능으로 일반화할 수 없습니다.

2026년 11월 13일의 회사원용 개편에서는 직원 등록 요청·관리자 검수·별도 게시 작업자·게시 문서만 검색하는 경계를 추가했습니다. 격리 SQLite에서 요청→게시→답변을 확인하고, PostgreSQL 16·pgvector에서 개편 마이그레이션과 구버전 문서의 재검토 상태 전환을 확인했습니다. 이어서 별도 임시 Compose 프로젝트의 가상 계정·문서로 **직원 요청→작업자 게시→다른 직원 검색·원문·AI 답변·보류·게시 중단**을 통과했습니다. 새 프로젝트로 복원한 DB와 파일에서 계정 로그인, 게시 원본, 검색 인덱스, 요청 이력과 격리 파일도 검증했습니다. **실제 회사 자료와 운영 규모 검증은 남아 있습니다.** 상세 내용은 [개편 구현 현황](employee-redesign-implementation.md)을 참고하세요.

Windows PowerShell에서 같은 임시 검증을 재현하려면 아래 명령을 사용합니다. 마지막 `down -v`는 **이 명령으로 만든 임시 프로젝트의 계정과 문서만** 제거합니다.

```powershell
$env:POSTGRES_PASSWORD='smoke-test-only-password-123456789'
$env:APP_ORIGIN='https://docs.example.invalid'
$env:RELEASE_WEB_PORT='8081'
docker compose -p munsodam-smoke --env-file .env.release.example -f docker-compose.release.yml up --build -d
.\.venv\Scripts\python.exe evaluation\smoke_release.py
docker compose -p munsodam-smoke --env-file .env.release.example -f docker-compose.release.yml down -v
```

별도 빈 임시 프로젝트를 만들면 `evaluation/load_release.py --project munsodam-load-smoke --base-url http://127.0.0.1:8088 --users 5`로 같은 가상 문서를 검색하는 병렬 시험을 재현할 수 있습니다. 테스트 전용 Compose 프로젝트와 볼륨만 종료·삭제하세요.

## 코드가 강제하는 기본 보호

- 프로덕션 모드는 HTTPS 주소, Secure 쿠키, PostgreSQL의 고유 비밀번호, 절대 경로 저장소가 아니면 시작하지 않습니다.
- 상태를 바꾸는 API 요청은 설정한 웹 주소의 `Origin`이 있어야 합니다. 기본 개발 주소에서 온 요청은 프로덕션에서 거부합니다.
- 운영은 이메일에 묶인 일회용 초대를 요구합니다. 관리자는 문서 공개 범위와 직원 부서를 지정하고 직원은 허용된 문서만 읽습니다. 비활성화된 계정의 세션과 로그인은 차단하고 마지막 활성 관리자 제거도 막습니다.
- 운영자는 `python -m app.users list|disable|enable|role`로 계정을 관리할 수 있습니다. `python -m app.audit`는 계정 ID·작업·문서 ID·시각의 감사 CSV를 출력하며 질문과 원문은 감사 이벤트에 저장하지 않습니다.
- API 응답에는 `no-store`, `nosniff`, `no-referrer` 헤더를 적용합니다. 웹은 CSP와 프레임 차단 헤더를 보내고, 정적 자산은 파일명 해시를 이용해 장기 캐시하며 HTML은 캐시하지 않습니다.
- CI는 API·웹 검사 외에 두 릴리스 이미지의 빌드도 확인합니다. 모델 추론 및 DB 통합 동작은 로컬에서 별도 검증해야 합니다.
- CI는 Python과 웹 의존성의 알려진 취약점도 검사합니다. 2026-11-11 점검에서는 업데이트한 릴리스 의존성에서 알려진 취약점이 보고되지 않았습니다. 새 취약점은 이후에 다시 공개될 수 있으므로 정기 갱신이 필요합니다.

2026년 11월 12일에는 의존성 자동 감사와 유지관리자 보안 공지를 함께 대조했습니다. 자동 감사 결과만으로 안전을 단정할 수 없었습니다. [pypdf 보안 공지](https://github.com/py-pdf/pypdf/security/advisories/GHSA-fhff-j4m8-439h)는 기존 `6.21.4`가 영향 범위에 있고 `7.0.1`에서 수정됐다고 명시해, 해당 버전으로 올렸습니다. PDF 300쪽, 추출 텍스트 100만 자, TXT 2만 줄, 문서 구획 5,000개, 검색 구간 2,000개와 DOCX 내부 항목·압축 해제 크기에 상한을 추가했습니다. 제한을 넘긴 새 파일은 원본을 저장하기 전에 413으로 거절하고, 저장 중 실패해 일부만 기록된 파일은 제거합니다. 이메일·초대 주소와 업로드 파일명에서 제어 문자를 거절하며, 잘못된 검색 구간 설정은 서버 시작 단계에서 막습니다. 새 릴리스 이미지의 PostgreSQL/pgvector·로컬 Ollama·문서 지시문·보류 스모크 테스트가 통과했습니다.

같은 날 운영 프록시가 숨기는 `/api/ready`와 `/openapi.json`에 웹 화면이 의존하던 문제를 수정했습니다. 로그인 사용자는 `/api/capabilities`에서 문서함·지정 모델 설치·원본 다운로드 지원만 확인합니다. 실제 모델 생성·임베딩 검사는 운영자용 `/api/ready`와 통합 시험에서 수행합니다. 새 릴리스 스모크 테스트는 프록시 경계와 기능 상태를 확인합니다. 카카오 프로필의 비정상적인 이메일·표시 이름을 제한하고 중지된 계정의 카카오 연결도 거절합니다.

웹의 로그아웃은 서버에서 세션 폐기 응답을 받은 뒤에만 계정 화면을 닫습니다. 요청 실패 시에는 로그인 종료를 가장하지 않고 오류와 재시도를 표시합니다. 첫 세션 확인에서 네트워크 오류나 서버 오류가 나면 비로그인으로 오인하지 않고 연결 재시도 화면을 표시합니다.

운영 검색·답변·인덱싱 실패 응답과 문서 상태에는 내부 예외 문자열을 그대로 담지 않습니다. 자세한 실패 원인은 서버 로그에서 확인하며, 웹에는 재시도 가능한 일반 오류를 표시합니다.

Compose는 DB 비밀번호를 API에 별도로 전달하고 서버가 연결 주소를 안전하게 만듭니다. `/`, `+`, `@`, `?`, `:`가 포함된 테스트 비밀번호로 새 릴리스 스택을 올려 초대·업로드·검색·답변·삭제를 확인했습니다. 최종 회귀 검사에서는 API 테스트 147개, 웹 테스트 84개와 웹 프로덕션 빌드가 통과했습니다.

이 상한은 일반적인 과도한 처리만 제한합니다. 악의적으로 만든 PDF의 모든 CPU·메모리 사용을 보장된 시간 안에 끝내는 격리 작업자는 아직 없으므로, 신뢰할 수 없는 외부 파일을 받는 운영 환경에서는 별도 격리·시간 제한을 추가해야 합니다.

## 실제 조직 적용 전에 필요한 검증

전 직원 또는 한 부서에 문서를 공개하는 권한은 구현했습니다. 직급·프로젝트별 세부 권한, MFA·사내 SSO, 입·퇴사 자동 연동, 자동 백업·외부 장애 알림, 실제 회사 문서로 하는 독립 정확도 평가, 회사 목표 규모에 맞춘 부하 시험은 남아 있습니다. 스캔 PDF는 로컬 Tesseract OCR로 읽지만 오인식 가능성이 있으므로 관리자가 원본과 추출 미리보기를 함께 확인해야 합니다. 회사의 보안 심사와 운영 승인 전에 범위와 요구사항을 확정해야 합니다.

### 스캔 PDF 처리

릴리스 API 이미지에는 Poppler와 한국어·영어 Tesseract를 설치합니다. 텍스트가 없는 PDF 페이지에만 OCR을 적용하며 페이지 번호를 유지합니다. OCR 대상은 문서당 최대 30쪽, 전체 180초, 이미지 변환 20초·인식 30초로 제한합니다. 글자가 있는 다른 페이지가 있어도 한 페이지의 OCR 결과가 비면 문서 등록을 거절해 일부 규정이 빠진 채 게시되지 않게 합니다. Windows 로컬 실행은 Poppler와 Tesseract 및 `kor`·`eng` 언어 데이터가 필요합니다. 로컬 시험에서는 이미지 PDF의 한국어 문장이 인식됐지만 첫 글자를 오인식했으므로 추출 미리보기를 반드시 검수해야 합니다.

2026년 11월 18일에는 API 테스트 174개와 웹 테스트 86개·프로덕션 빌드가 통과했습니다. PostgreSQL 16·pgvector 임시 인스턴스에서 이전 리비전 `20261117_guide_revisions`부터 최신 `20261118_document_visibility`까지 올리고 운영 스키마 검사를 통과했습니다. 새 API 릴리스 이미지를 빌드해 실제 이미지 PDF의 한국어 OCR을 확인했습니다. 실행 중인 로컬 웹·API에서 SQLite, Ollama `qwen3:4b-instruct`, `embeddinggemma`의 기능 상태도 정상입니다. 이 시험은 가상 문서 기반이며 실제 회사 문서의 독립 검수 결과는 아닙니다.

## 계정 차단과 백업·복구

퇴사자나 유출 의심 계정은 아래 명령으로 즉시 비활성화합니다. 기존 세션도 폐기됩니다. `enable <email>`로 다시 활성화할 수 있고 `role <email> admin|member`로 권한을 변경합니다.

```powershell
docker compose --env-file .env.release -f docker-compose.release.yml exec -T api python -m app.users disable employee@company.example
```

아래 백업 도구는 웹·API·게시 작업자를 잠시 정지하고 PostgreSQL 덤프와 업로드 원본을 같은 시점에 복사한 뒤 해시를 기록하고 서비스를 재시작합니다. 백업에는 **평문 문서와 계정 정보**가 있으므로 접근 제한된 암호화 저장소에 옮겨야 합니다. 복구는 새롭고 비어 있는 Compose 프로젝트에만 허용하며, 기존 운영 DB를 덮어쓰지 않습니다.

```powershell
.\.venv\Scripts\python.exe scripts\release_data.py backup D:\secure-backups\munsodam-2026-11-11 --project munsodam --env-file .env.release
.\.venv\Scripts\python.exe scripts\release_data.py restore D:\secure-backups\munsodam-2026-11-11 --project munsodam-recovery --env-file .env.release
```

복구 후에는 로그인·문서 원본·검색·답변을 확인한 다음 프록시 대상을 전환합니다. RPO·RTO, 보관 기간, 암호화 키, 주기적 복구 훈련은 회사 운영 정책에 맞춰 결정해야 합니다.
