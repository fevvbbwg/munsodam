import re

from .answer_grounding import policy_values


def contains_internal_citation_metadata(answer: str) -> bool:
    return bool(re.search(r"\bsource_(?:index|indices)\b|출처\s*(?:배열|순번)|근거\s*배열", answer, re.IGNORECASE))


def clean_internal_citation_metadata(answer: str) -> str:
    redundant_close = re.search(
        r"\s*[^.!?。！？]{1,100}(?:은|는)\s+이와 같은 절차를 따르는 것입니다[.!?。！？]\s*$",
        answer,
    )
    if redundant_close and answer[:redundant_close.start()].strip():
        answer = answer[:redundant_close.start()].rstrip()
    answer = re.sub(
        r"\s*이는\s+[^\n]{0,120}?\.(?:pdf|docx|txt)\s*(?:파일|문서)?의\s+[^\n]{0,120}?(?:섹션|항목)[^\n]{0,60}?(?:명시|기재|확인)[^\n]{0,40}?[.!?。！？]",
        "",
        answer,
        flags=re.IGNORECASE,
    )
    answer = re.sub(
        r"(?im)^\s*[-*•]?\s*.*\bsource_(?:index|indices)\s*\[[^\]]*\].*$\n?",
        "",
        answer,
    )
    answer = re.sub(
        r"\s*\(?\s*source_(?:index|indices)\s*:\s*\[[^\]]*\]\s*\)?\s*\}?",
        "",
        answer,
        flags=re.IGNORECASE,
    )
    answer = re.sub(
        r"\s*\(?\s*source_(?:index|indices)\s*:\s*\d+(?:\s*,\s*\d+)*\s*\)?\s*\}?",
        "",
        answer,
        flags=re.IGNORECASE,
    )
    answer = re.sub(r"[ \t]{2,}", " ", answer)
    answer = re.sub(r"\s+([,.])", r"\1", answer)
    return answer.strip()


def clean_redundant_comparison(answer: str, query: str) -> str:
    if "비교" not in query:
        return answer
    parts = re.split(r"\n\s*\n(?=\s*[-*•]\s)", answer, maxsplit=1)
    if len(parts) != 2:
        return answer
    summary, bullets = parts
    bullets = re.sub(r"(?<=[.!?。！？])(?=\s*[-*•]\s)", "\n", bullets)
    if len(re.findall(r"(?m)^\s*[-*•]\s", bullets)) < 2:
        return answer
    if not set(policy_values(summary)).issubset(set(policy_values(bullets))):
        return answer
    return bullets.strip()


def refers_to_previous_question(query: str) -> bool:
    return bool(
        re.search(r"(?:그|이)\s*(?:건|거|것|중|기준|내용|부분|항목|절차|금액|한도|문서|경우)|^(?:앞서|위에서|방금|이어서)", query)
        or re.search(r"^(?:더|좀\s*더)\s*(?:자세히|구체적으로)", query)
    )


def contextual_chat_question(query: str, context_query: str) -> str:
    if not context_query:
        return query
    previous = [line.strip() for line in context_query.splitlines() if line.strip()]
    if not previous:
        return query
    anchor = next((line for line in reversed(previous) if not re.search(r"^(?:그|이\s*(?:중|기준|내용|금액|부분|항목|절차)|앞서|위에서|이어서)", line)), previous[-1])
    return f"{anchor[:500].rstrip(' ?!？。.!')} — {query}"


