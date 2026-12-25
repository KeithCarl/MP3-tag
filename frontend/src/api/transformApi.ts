import { apiClient } from './client';
import type { TagWriteResult } from './tagsApi';
import type { TransformAction } from '../types/transform';

export const transformApi = {
  preview: (file_ids: string[], action: TransformAction): Promise<TagWriteResult[]> =>
    apiClient.post('/transform/preview', { file_ids, action }).then((r) => r.data),

  apply: (file_ids: string[], action: TransformAction, backup: boolean): Promise<TagWriteResult[]> =>
    apiClient.post('/transform/apply', { file_ids, action, backup }).then((r) => r.data),
};
