import { apiClient, BASE_URL } from './client';
import type { MP3FileInfo } from '../types/mp3File';

export interface CoverCandidate {
  release_id: string;
  title: string;
  artist: string;
  year: string | null;
  country: string | null;
  thumbnail_url: string;
}

export const coversApi = {
  /** The cover id in the address makes the browser reload a changed picture. */
  url: (file: MP3FileInfo, download = false): string =>
    `${BASE_URL}/api/v1/covers/${file.file_id}?v=${file.cover_id}${download ? '&download=true' : ''}`,

  upload: (fileId: string, picture: Blob, backup: boolean): Promise<void> =>
    apiClient.put(`/covers/${fileId}`, picture, {
      params: { backup },
      headers: { 'Content-Type': 'application/octet-stream' },
    }),

  remove: (fileId: string, backup: boolean): Promise<void> =>
    apiClient.delete(`/covers/${fileId}`, { params: { backup } }),

  search: (album: string, artist: string): Promise<CoverCandidate[]> =>
    apiClient.get('/covers/search', { params: { album, artist: artist || undefined } }).then((r) => r.data),

  saveFromRelease: (fileId: string, releaseId: string, backup: boolean): Promise<void> =>
    apiClient.post(`/covers/${fileId}/from-release`, { release_id: releaseId, backup }),

  /** Saves a cover that lookupApi found. */
  saveFromAddress: (fileId: string, url: string, backup: boolean): Promise<void> =>
    apiClient.post(`/covers/${fileId}/from-address`, { url, backup }),
};
