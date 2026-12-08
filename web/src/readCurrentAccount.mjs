export async function readCurrentAccount(fetcher = fetch) {
  const response = await fetcher('/api/auth/me')
  if (response.status === 401) return null
  if (!response.ok) throw new Error('Account lookup failed')
  return await response.json()
}
