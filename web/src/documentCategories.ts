export const DOCUMENT_CATEGORIES = {
  '인사·근태': ['휴가', '출퇴근', '복지', '교육'],
  '출장·경비': ['출장 신청', '교통·숙박', '비용 정산'],
  '재무·구매': ['예산', '구매 요청', '계약', '지급'],
  'IT·보안': ['계정', '기기', '접근 권한', '정보 보호'],
  '총무·시설': ['비품', '자산', '공간', '안전'],
  '영업·고객': ['영업 절차', '고객 응대'],
  '업무 운영': ['결재', '보고', '협업 절차'],
  '법무·준법': ['개인정보', '감사', '준법 규정'],
} as const

export type DocumentCategory = keyof typeof DOCUMENT_CATEGORIES
export const CATEGORY_NAMES = Object.keys(DOCUMENT_CATEGORIES) as DocumentCategory[]

export function subcategoriesFor(category: string) {
  return DOCUMENT_CATEGORIES[category as DocumentCategory] ?? []
}

export function categoryForTitle(title: string) {
  if (title.includes('출장비') || title.includes('정산')) return { category: '출장·경비', subcategory: '비용 정산' }
  if (title.includes('출장')) return { category: '출장·경비', subcategory: '출장 신청' }
  if (title.includes('휴가')) return { category: '인사·근태', subcategory: '휴가' }
  if (title.includes('근태') || title.includes('출퇴근')) return { category: '인사·근태', subcategory: '출퇴근' }
  return { category: '', subcategory: '' }
}
