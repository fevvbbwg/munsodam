import re

from .answer_grounding import asks_for_money_amount, policy_value_mentions


def keyword_tokens(value: str) -> set[str]:
    return {
        token for token in re.findall(r"[0-9]+|[a-zA-Z]+|[가-힣]+", value.casefold())
        if len(token) > 1
    }


def split_compound_question(query: str) -> list[str]:
    """Split explicit topic lists so retrieval checks evidence for every requested item."""
    # Two attributes of one procedure share a single policy sentence. Splitting
    # "언제, 누구에게 신청" loses the subject of the second fragment.
    if re.search(r"(?:언제|몇\s*시|기한)\s*[,，]\s*(?:누구에게|어디에|어디로)|(?:누구에게|어디에|어디로)\s*[,，]\s*(?:언제|몇\s*시|기한)", query):
        return [query]
    year_comparison = re.search(
        r"(?<!\d)((?:19|20)\d{2})\s*년\s*(?:과|와|및|/|·)\s*"
        r"((?:19|20)\d{2})\s*년(?:의)?\s*(.+?)\s*(?:각각\s*)?"
        r"(?:비교|차이|다른\s*점|어떻게\s*달라|알려|정리)",
        query,
    )
    if year_comparison and year_comparison.group(1) != year_comparison.group(2):
        subject = re.sub(r"(?:을|를)$", "", year_comparison.group(3).strip())
        if subject and keyword_tokens(subject):
            return [f"{year}년 {subject}" for year in year_comparison.group(1, 2)]

    overview_suffix = re.compile(
        r"(?:에서\s*)?(?:알아둘|유의할|주의할|확인할|기억할)\s*점(?:은|이|을)?[?.!！。？]*$"
    )
    overview_question = overview_suffix.search(query.rstrip()) is not None

    def clean_part(value: str) -> str:
        value = value.strip(" \t\r\n,，;；·•-")
        value = re.sub(
            r"(?:을|를|은|는|에|와|과)?\s*(?:함께\s*)?(?:알려\s*주세요|설명해\s*주세요|정리해\s*주세요|비교해\s*주세요|알려주세요|알려줘|해주세요|해\s*주세요|되나요|인가요|뭔가요|뭐예요)[?.!！。？]*$",
            "",
            value,
        )
        value = overview_suffix.sub("", value)
        return value.strip(" \t\r\n,，;；·•-")

    def split_particles(value: str) -> list[str]:
        parts = []
        remainder = value
        left_boundary = r"(?<=[가-힣]{2})" if overview_question else r"(?<=[가-힣])"
        gap = r"\s+" if overview_question else r"\s*"
        particle = re.compile(
            left_boundary + r"(?:와|과)" + gap
            + r"(?!(?:마감|기한|시점|방법|장소|곳|조건|기준|이유|한도|대상|절차|규칙|내용|여부))[가-힣]+"
        )
        while match := particle.search(remainder):
            left = clean_part(remainder[:match.start()])
            if left:
                parts.append(left)
            remainder = remainder[match.start() + 1:]
        tail = clean_part(remainder)
        if tail:
            parts.append(tail)
        return parts

    explicit_parts = re.split(r"(?:[,，;；·•\n]+|\s*(?:그리고|또한|및)\s*)", query)
    parts = [part for segment in explicit_parts for part in split_particles(segment)]
    if len(parts) < 2 or any(not keyword_tokens(part) for part in parts):
        return [query]

    intent_terms = {
        "기한", "마감", "언제", "언제까지", "시점", "시각", "시간", "기간", "며칠",
        "방법", "절차", "대상", "누구", "누구에게", "장소", "위치", "곳", "한도",
        "금액", "비용", "수량", "횟수", "조건", "기준", "규칙", "여부", "가능",
        "허용", "금지", "이월", "신청", "등록", "취소", "연락", "신고", "보고",
        "승인", "정산", "증빙", "영수증", "저장", "보관", "잠금", "상한", "하한", "비율", "요율",
    }
    axis_terms = {
        "기한", "마감", "언제까지", "언제", "시점", "시각", "시간", "기간", "며칠",
        "방법", "절차", "대상", "누구에게", "누구", "장소", "위치", "한도", "금액",
        "비용", "수량", "횟수", "조건", "기준", "규칙", "여부", "가능", "허용",
        "금지", "이월", "상한", "하한", "비율", "요율",
    }
    # A conjunction can connect two attributes of one topic ("연차 기한과 사용 방법")
    # as well as two distinct topics. Only fan out when every side names a topic of
    # its own; otherwise a fragment such as "사용 방법" would become a weak query.
    generic_terms = {
        "신청", "사용", "처리", "진행", "안내", "내용", "확인", "관련", "규정", "정리",
        "정확한", "어떻게", "돼요", "돼", "됩니까", "있나요", "있습니까", "인가요",
        "결제", "승인자", "결재자",
    }
    particles = re.compile(r"(?:으로|에서|에게|까지|부터|은|는|이|가|을|를|에|와|과|로|도)$")

    def normalized_part_tokens(part: str) -> set[str]:
        normalized = set()
        for token in keyword_tokens(part):
            stem = particles.sub("", token)
            normalized.add(stem if len(stem) > 1 else token)
        return normalized

    part_tokens = [normalized_part_tokens(part) for part in parts]
    topic_tokens = [tokens - intent_terms - generic_terms for tokens in part_tokens]
    axis_pattern = re.compile("|".join(re.escape(term) for term in sorted(axis_terms, key=len, reverse=True)))
    trailing_axes = list(dict.fromkeys(match.group() for match in axis_pattern.finditer(parts[-1])))
    if trailing_axes and all(topic_tokens):
        parts = [
            f"{part} {' '.join(trailing_axes)}" if index < len(parts) - 1 and not axis_pattern.search(part) else part
            for index, part in enumerate(parts)
        ]
        part_tokens = [normalized_part_tokens(part) for part in parts]
    has_distinct_topics = all(tokens - intent_terms - generic_terms for tokens in part_tokens)
    has_intent_per_part = all(tokens.intersection(intent_terms) for tokens in part_tokens)
    if not has_distinct_topics or not (overview_question or has_intent_per_part):
        return [query]
    return parts


def answer_covers_question_parts(question_parts: list[str], answer: str) -> bool:
    """Require a visible answer element for every independently retrieved topic."""
    if len(question_parts) < 2:
        return True
    answer_terms = keyword_tokens(answer)
    generic = {
        "신청", "사용", "처리", "진행", "안내", "내용", "확인", "관련", "규정", "정리",
        "정확한", "어떻게", "돼요", "돼", "됩니까", "있나요", "있습니까", "인가요", "결제",
        "승인", "승인자", "결재자", "기한", "마감", "언제", "언제까지", "시점", "시각",
        "시간", "기간", "며칠", "방법", "절차", "대상", "누구에게", "누구", "장소", "위치",
        "곳", "한도", "금액", "비용", "수량", "횟수", "조건", "기준", "규칙", "여부",
        "가능", "허용", "금지", "이월", "취소", "연락", "신고", "보고", "정산", "증빙",
        "영수증", "저장", "보관", "잠금", "상한", "하한", "비율", "요율",
    }
    action_aliases = (
        ("취소", "취소", "해제"),
        ("신고", "신고", "알리", "알린다", "보고"),
        ("연락", "연락", "통보"),
        ("제출", "제출", "등록"),
        ("신청", "신청", "등록"),
        ("정산", "정산", "청구"),
        ("예약", "예약", "신청"),
    )
    for part in question_parts:
        terms = keyword_tokens(part)
        # Keep topic nouns in each part; separately check any explicit operation.
        topic_terms = terms - generic
        if topic_terms and not any(
            topic in response or response in topic
            for topic in topic_terms
            for response in answer_terms
            if len(topic) >= 2 and len(response) >= 2
        ):
            return False
        for canonical, *aliases in action_aliases:
            if canonical in terms and not any(
                alias in answer for alias in aliases
            ):
                return False
        if asks_for_money_amount(part) and not (
            any(value[0][1] in {"원", "%"} for value in policy_value_mentions(answer))
            or re.search(r"(?:정하지|정해져\s*있지|명시하지|기재하지|규정하지|따로.{0,8}없|확인되지)", answer)
        ):
            return False
        if re.search(r"(?:언제|마감|기한|며칠|몇\s*(?:근무일|영업일|달력일|일|주|개월|달|년|시간|시|분))", part):
            has_temporal_answer = bool(
                policy_value_mentions(answer)
                or re.search(r"(?:정하지|정해져\s*있지|명시하지|기재하지|규정하지|따로.{0,8}없|확인되지)", answer)
            )
            if not has_temporal_answer:
                return False
    return True


def scenario_clock_hints(query: str) -> list[str]:
    """Make Korean 12-hour clock expressions explicit when applying a rule threshold."""
    hints = []
    pattern = re.compile(r"(?P<period>오전|오후|아침|저녁|밤)\s*(?P<hour>\d{1,2})\s*시")
    for match in pattern.finditer(query):
        period = match["period"]
        hour = int(match["hour"])
        converted = hour
        if period in {"오후", "저녁", "밤"} and 1 <= hour < 12:
            converted += 12
        elif period in {"오전", "아침"} and hour == 12:
            converted = 0
        if converted != hour:
            hints.append(
                f"질문에 나온 상황 시각 '{match.group()}'은 {converted}시로 환산해 문서의 시각 기준과 비교하세요. "
                "이는 사용자가 제시한 상황이지 정책 기준 자체가 아닙니다."
            )
    return hints


def scenario_amount_hints(query: str) -> list[str]:
    """Clarify that an amount in an approver question is a scenario input."""
    has_amount = bool(re.search(r"\d[\d,]*(?:\.\d+)?\s*(?:원|만원|천원|만\s*원|천\s*원)", query))
    asks_approver = bool(re.search(r"누가|누구|승인자|결재자|승인해야|결재해야", query))
    if has_amount and asks_approver:
        return [
            "질문에 적힌 구매 금액은 사용자가 제시한 상황 값입니다. 문서의 금액 구간과 경계 포함 여부를 비교해 해당 승인자를 답하세요. "
            "상황 금액만 반복하고 승인자를 빠뜨리지 마세요."
        ]
    return []


