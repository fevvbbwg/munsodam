export declare function readCurrentAccount<T = unknown>(
  fetcher?: (path: string) => Promise<{ status: number; ok: boolean; json: () => Promise<T> }>,
): Promise<T | null>
