export async function revokeSession(fetcher = fetch) {
  let response
  try {
    response = await fetcher('/api/auth/logout', { method: 'POST' })
  } catch {
    throw new Error('로그아웃을 완료하지 못했어요. 연결을 확인하고 다시 시도해 주세요.')
  }
  if (!response.ok) throw new Error('로그아웃을 완료하지 못했어요. 잠시 후 다시 시도해 주세요.')
}
