import { useMemo } from 'react';
import { renameApi } from '../api/renameApi';
import type { RenameRule } from '../types/rename';
import { useDebouncedPreview } from './useDebouncedPreview';

interface Input {
  fileIds: string[];
  rule: RenameRule;
}

const load = ({ fileIds, rule }: Input) => renameApi.preview(fileIds, rule);

/** `fileIds` and `rule` must be memoized. */
export function useRenamePreview(fileIds: string[], rule: RenameRule) {
  const input = useMemo(
    () => (rule.pattern && fileIds.length > 0 ? { fileIds, rule } : null),
    [fileIds, rule],
  );
  return useDebouncedPreview(input, load);
}
