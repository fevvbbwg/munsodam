# 공개 문서 질의응답 점검

2026-12-14 한국 시간, OpenAI 고객센터의 공개 문서 세 개를 로컬 Ollama와 격리 SQLite API에서 점검했다. 회사 내부 자료가 아닌 공개 서비스 안내 문서다.

- [대화·파일 보존 정책](https://help.openai.com/en/articles/8983778-chat-and-file-retention-policies-in-chatgpt)
- [데이터 내보내기 안내](https://help.openai.com/en/articles/7260999-how-do-i-export-my-chatgpt-history-and-data)
- [임시 대화 안내](https://help.openai.com/en/articles/8914046-temporary-chat-in-chatgpt)

문서마다 내용이 있는 질문 두 개와 문서에 없는 구독 가격 질문 한 개를 사용했다. 최종 실행에서 내용이 있는 질문 여섯 개는 출처와 함께 답했고, 근거 없는 세 질문은 보류했다. 보관 기간, 내보내기 링크 유효 시간, 임시 대화 저장 등 핵심 내용을 수동으로 원문과 대조했다. 원문과 모델 답변은 시간이 지나거나 실행을 반복하면 달라질 수 있다.

초기 실행에서는 영어 일반 단어를 고유명사로 오인해 근거 있는 답변을 보류했다. 해당 사례를 보며 검사를 수정했으므로 이 결과는 개발 중 회귀 점검이며 독립 블라인드 성능이 아니다. 문서 3개와 9문항은 실제 회사 문서 전체를 대표하지 않는다. 영문 수치가 인용 구간에 있는지 확인하는 검사도 단위·문맥의 의미까지 보장하지 않는다.

아래 명령은 공개 문서를 새로 읽어 격리된 임시 DB에 등록하고 질문한다. 인터넷, Python 의존성과 지정 Ollama 모델이 필요하다. 결과 JSON은 `evaluation/results/public_documents_review_latest.json`에 저장되며 자동 정답 점수가 아니라 사람이 원문과 대조할 자료다. 평가 원문은 저장소에 추가하지 않는다.

```powershell
.\.venv\Scripts\python.exe evaluation/run_public_documents_review.py
```
