import unittest
import json
from unittest.mock import MagicMock

from server.app.change_impact import compare_chunks, rank_question_changes, values
from server.app.document_requests import answer_from_change_sources


def row(index, text, section="출장비"):
    return {"index": index, "text": text, "section": section}


class ChangeImpactTests(unittest.TestCase):
    def test_changed_amount_and_deadline_are_paired_to_their_own_clause(self):
        before = [row(1, "수도권 숙박비 한도는 100,000원입니다."),
                  row(2, "출장 종료 후 7일 이내 정산합니다.")]
        after = [row(1, "수도권 숙박비 한도는 120,000원입니다."),
                 row(2, "출장 종료 후 5일 이내 정산합니다.")]
        result = compare_chunks(before, after)
        self.assertEqual(result["total_changes"], 2)
        self.assertEqual([change["kind"] for change in result["changes"]], ["value_changed", "value_changed"])
        self.assertEqual([(change["before_index"], change["after_index"]) for change in result["changes"]], [(1, 1), (2, 2)])
        self.assertEqual(result["changes"][0]["before_values"], ["100,000원"])
        self.assertEqual(result["changes"][0]["after_values"], ["120,000원"])

    def test_unchanged_clause_and_korean_suffix_do_not_hide_values(self):
        self.assertEqual(values("100,000원으로 조정하고 2026-12-01부터 적용"), ["100,000원", "2026-12-01"])
        result = compare_chunks([row(1, "100,000원으로 적용")], [row(1, "100,000원으로 적용")])
        self.assertEqual(result["changes"], [])

    def test_added_and_removed_are_not_claimed_as_confirmed_value_changes(self):
        result = compare_chunks([row(1, "출장자 식비 예외 2만원")], [row(1, "영업 경비 승인 기준")])
        self.assertEqual({change["kind"] for change in result["changes"]}, {"added", "removed"})

    def test_large_unaligned_documents_are_bounded(self):
        before = [row(i + 1, f"이전 정책 {i}의 내용") for i in range(100)]
        after = [row(i + 1, f"새 운영 절차 {i}의 항목") for i in range(100)]
        result = compare_chunks(before, after)
        self.assertTrue(result["truncated"])
        self.assertEqual(result["total_changes"], 200)
        self.assertEqual(len(result["changes"]), 100)

    def test_unrelated_topic_does_not_call_the_answer_model(self):
        changes = compare_chunks(
            [row(1, "출장자는 출장 종료 후 7일 이내에 정산을 신청합니다.", "출장비 정산")],
            [row(1, "출장자는 출장 종료 후 5일 이내에 정산을 신청합니다.", "출장비 정산")],
        )["changes"]
        self.assertEqual(rank_question_changes("재택근무 신청 기한은 언제인가요?", changes), [])
        self.assertEqual(len(rank_question_changes("출장비 정산은 언제까지 신청해야 하나요?", changes)), 1)

    def test_model_claim_with_real_quote_but_fabricated_amount_is_rejected(self):
        client = MagicMock()
        client.post.return_value.json.return_value = {"message": {"content": json.dumps({
            "supported": True, "answer": "숙박비 한도는 999,000원입니다.",
            "source_index": 1, "source_quote": "숙박비 한도는 120,000원입니다.",
        })}}
        result = answer_from_change_sources(client, "숙박비 한도는 얼마인가요?", [
            {"index": 1, "section": "숙박비", "text": "숙박비 한도는 120,000원입니다."},
        ])
        self.assertEqual(result["status"], "unsupported")

    def test_model_quote_must_exist_in_selected_version(self):
        client = MagicMock()
        client.post.return_value.json.return_value = {"message": {"content": json.dumps({
            "supported": True, "answer": "숙박비 한도는 120,000원입니다.",
            "source_index": 1, "source_quote": "숙박비 한도는 120,000원으로 상향됐습니다.",
        })}}
        result = answer_from_change_sources(client, "숙박비 한도는 얼마인가요?", [
            {"index": 1, "section": "숙박비", "text": "숙박비 한도는 120,000원입니다."},
        ])
        self.assertEqual(result["status"], "unsupported")

    def test_unique_exact_quote_repairs_wrong_model_source_index(self):
        client = MagicMock()
        client.post.return_value.json.return_value = {"message": {"content": json.dumps({
            "supported": True, "answer": "출장 종료 후 7일 이내",
            "source_index": 2, "source_quote": "출장자는 출장 종료 후 7일 이내에 정산합니다.",
        })}}
        result = answer_from_change_sources(client, "출장 종료 후 정산은 언제까지?", [
            {"index": 2, "section": "정산", "text": "출장자는 출장 종료 후 7일 이내에 정산합니다."},
            {"index": 1, "section": "숙박", "text": "숙박비 한도는 100,000원입니다."},
        ])
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["source"]["index"], 2)
