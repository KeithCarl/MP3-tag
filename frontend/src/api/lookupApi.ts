import { apiClient } from './client';

export type LookupKind = 'bpm' | 'genre' | 'year' | 'album' | 'album_artist' | 'lyrics' | 'cover';

export interface LookupResult {
  value: string | null;
  /** Why there is no value, or where it comes from. */
  note: string;
  /** No value now, but maybe later. */
  retry: boolean;
  /** Small version, if the value is the address of a picture. */
  thumbnail_url?: string | null;
}

export const lookupApi = {
  /** Only finds; nothing is saved. `first`: a new search starts, so a website that was busy is asked again. */
  find: (kind: LookupKind, fileId: string, first: boolean, signal: AbortSignal): Promise<LookupResult> =>
    apiClient.get(`/lookup/${kind}/${fileId}`, { params: { first }, signal }).then((r) => r.data),
};
