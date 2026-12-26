import { apiClient } from './client';
import type { TagWriteResult } from './tagsApi';
import type { TransformAction } from '../types/transform';

export const transformApi = {
  preview: (file_ids: string[], action: TransformAction): Promise<TagWriteResult[]> =>
    apiClient.post('/transform/preview', { file_ids, action }).then((r) => r.data),

  /** Applies an action to one file. `position` is its place among all files, for numbering. */
  apply: (
    file_id: string,
    action: TransformAction,
    backup: boolean,
    position: { offset: number; total_files: number },
  ): Promise<TagWriteResult> =>
    apiClient.post('/transform/apply', { file_ids: [file_id], action, backup, ...position }).then((r) => r.data[0]),
};
