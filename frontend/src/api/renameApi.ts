import { apiClient } from './client';
import type { RenameRule, RenamePreviewItem, RenameApplyResult } from '../types/rename';

const toBody = (file_ids: string[], rule: RenameRule) =>
  rule.mode === 'template'
    ? { file_ids, template: rule.pattern }
    : { file_ids, regex_match: rule.pattern, regex_replace: rule.replacement ?? '' };

export const renameApi = {
  preview: (file_ids: string[], rule: RenameRule): Promise<RenamePreviewItem[]> =>
    apiClient.post('/rename/preview', toBody(file_ids, rule)).then((r) => r.data.items),

  apply: (file_ids: string[], rule: RenameRule): Promise<RenameApplyResult[]> =>
    apiClient.post('/rename/apply', toBody(file_ids, rule)).then((r) => r.data),
};
