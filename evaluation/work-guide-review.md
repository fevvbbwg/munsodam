# 상황별 업무 가이드 독립 검수

이 평가는 직원의 상황에 따라 단계가 맞게 표시되는지, 연결한 원문이 그 직원에게 실제로 적용되는지 확인한다. 코드의 문자열 검증만으로 규정의 의미와 예외를 확정할 수 없으므로, 회사 규정을 아는 검수자가 정답을 먼저 기록한다.

## 사례 준비

1. 승인된 실제 문서에서 출장 유형·출발일·부서·예외 조건이 다른 사례를 선택한다. 검수용 사례는 개발자가 만든 예시 문서와 분리한다.
2. 문서 제목과 개정 번호, 시행일을 기록한다. 개인정보와 원문 전체는 평가 JSON에 넣지 않는다.
3. 각 단계에 `expected_status`를 `todo`, `skipped`, `needs_input` 중 하나로 적고, `source_applies`를 독립적으로 판단한다. 조건이 맞더라도 인용 문장이 그 상황에 적용되지 않으면 `false`다.
4. 최소 두 사람이 의견이 다른 사례를 검토하고, 합의된 정답을 고정한 뒤 결과를 계산한다. 새 문서 개정이 게시될 때마다 같은 사례를 다시 실행한다.

복합 조건은 `all`(모두 충족)과 `any`(하나라도 충족)를 각각 검수한다. 입력이 비어 있고 다른 조건이 결과를 확정하지 못할 때는 `needs_input`으로 라벨을 붙인다. `all`의 한 조건이 거짓이면 다른 입력이 비어 있어도 `skipped`, `any`의 한 조건이 참이면 다른 입력이 비어 있어도 `todo`다. 부서 변경, 시행일 전후, 문서 교체 후 기존 개인 가이드도 별도 사례로 확인한다.

입력 형식은 다음과 같다. 아래 문장은 형식 예시이며 성능 근거가 아니다.

```json
{
  "cases": [
    {
      "id": "travel-001",
      "reviewer": "policy-reviewer-1",
      "document_revision": "travel-policy-v3",
      "template_id": "<승인된 템플릿 ID>",
      "inputs": {"destination": "해외"},
      "steps": [
        {
          "id": "0",
          "expected_status": "todo",
          "source_applies": true
        }
      ]
    }
  ]
}
```

관리자 템플릿 응답(`/api/work-guides/admin/templates`)을 인증된 환경에서 JSON으로 내보내고, 프로젝트 루트에서 `python evaluation/review_work_guides.py --templates <템플릿내보내기.json> <검수사례.json> --output <결과.json>`을 실행한다. 검수 사례에는 템플릿의 모든 단계 ID를 한 번씩 기록한다.

결과의 `condition_accuracy`와 함께 `false_applicable_steps` 및 `active_steps_without_applicable_source`를 확인한다. 뒤의 두 값이 하나라도 있으면 해당 템플릿의 공개를 중단하고 원문 적용 범위를 다시 검수한다. 이 저장소에는 실제 회사 문서와 독립 검수 정답이 없으므로 현재 회사 현장 정확도를 주장하지 않는다.
