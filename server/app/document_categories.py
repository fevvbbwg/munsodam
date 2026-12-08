"""Stable business taxonomy for the approved document library."""

CATEGORIES: dict[str, tuple[str, ...]] = {
    "인사·근태": ("휴가", "출퇴근", "복지", "교육"),
    "출장·경비": ("출장 신청", "교통·숙박", "비용 정산"),
    "재무·구매": ("예산", "구매 요청", "계약", "지급"),
    "IT·보안": ("계정", "기기", "접근 권한", "정보 보호"),
    "총무·시설": ("비품", "자산", "공간", "안전"),
    "영업·고객": ("영업 절차", "고객 응대"),
    "업무 운영": ("결재", "보고", "협업 절차"),
    "법무·준법": ("개인정보", "감사", "준법 규정"),
}


def valid_category_pair(category: str | None, subcategory: str | None, *, required: bool = False) -> bool:
    if not category and not subcategory:
        return not required
    if category in CATEGORIES and not subcategory:
        return not required
    return bool(category in CATEGORIES and subcategory in CATEGORIES[category])
