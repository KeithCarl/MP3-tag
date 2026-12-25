import { apiClient } from './client';
import type { MBRecording } from '../types/musicbrainz';
import type { TagDiffResult } from '../types/musicbrainz';

export const musicbrainzApi = {
  search: (params: { title?: string; artist?: string; album?: string; limit?: number }): Promise<MBRecording[]> =>
    apiClient.get('/musicbrainz/search', { params }).then((r) => r.data),

  apply: (params: {
    file_id: string;
    recording_id: string;
    dry_run?: boolean;
    backup?: boolean;
  }): Promise<TagDiffResult> =>
    apiClient.post('/musicbrainz/apply', params).then((r) => r.data),
};
