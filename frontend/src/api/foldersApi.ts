import { apiClient } from './client';
import type { MusicFolder, ServerFolder } from '../types/mp3File';

export const foldersApi = {
  list: (): Promise<MusicFolder[]> => apiClient.get('/folders').then((r) => r.data),

  add: (path: string): Promise<MusicFolder> => apiClient.post('/folders', { path }).then((r) => r.data),

  /** Only takes it off the list; no files are deleted. */
  remove: (path: string): Promise<void> => apiClient.delete('/folders', { params: { path } }),

  /** Folders on the server. Without a path, its drives. */
  look: (path = ''): Promise<ServerFolder> =>
    apiClient.get('/folders/look', { params: { path } }).then((r) => r.data),
};
