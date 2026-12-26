import { apiClient } from './client';
import { isTagField } from '../types/frames';
import type { Edits } from '../types/frames';
import type { TagDiffResult } from '../types/musicbrainz';

export interface TagWriteResult extends TagDiffResult {
  success: boolean;
}

export interface BatchTagWriteRequest {
  file_ids: string[];
  tags: Edits;
  dry_run?: boolean;
  backup?: boolean;
}

/** Tags with their own field and other frames are sent separately. */
function toBody({ tags, ...req }: BatchTagWriteRequest) {
  const entries = Object.entries(tags);
  return {
    ...req,
    tags: Object.fromEntries(entries.filter(([key]) => isTagField(key))),
    frames: Object.fromEntries(entries.filter(([key]) => !isTagField(key))),
  };
}

export const tagsApi = {
  batchWrite: (req: BatchTagWriteRequest): Promise<TagWriteResult[]> =>
    apiClient.post('/tags/batch', toBody(req)).then((r) => r.data),

  preview: (req: BatchTagWriteRequest): Promise<TagDiffResult[]> =>
    apiClient.post('/tags/preview', { ...toBody(req), dry_run: true }).then((r) => r.data),
};
