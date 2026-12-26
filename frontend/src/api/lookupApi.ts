import { apiClient } from './client';

export type LookupKind = 'bpm' | 'genre' | 'lyrics';

export interface LookupResult {
  value: string | null;
  /** Why there is no value, or where it comes from. */
  note: string;
}

export const lookupApi = {
  /** Only finds; nothing is saved. */
  find: (kind: LookupKind, fileId: string, signal: AbortSignal): Promise<LookupResult> =>
    apiClient.get(`/lookup/${kind}/${fileId}`, { signal }).then((r) => r.data),
};
