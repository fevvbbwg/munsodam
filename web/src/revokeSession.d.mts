export declare function revokeSession(
  fetcher?: (path: string, init: RequestInit) => Promise<{ ok: boolean }>,
): Promise<void>
