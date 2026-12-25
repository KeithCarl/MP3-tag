import { useState, useEffect } from 'react';
import { renameApi } from '../api/renameApi';
import type { RenameRule, RenamePreviewItem } from '../types/rename';

interface Outcome {
  fileIds: string[];
  rule: RenameRule;
  preview: RenamePreviewItem[] | null;
  error: string | null;
}

/** `fileIds` and `rule` must be memoized: a new reference triggers a new preview. */
export function useRenamePreview(fileIds: string[], rule: RenameRule | null, debounceMs = 400) {
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const active = !!rule?.pattern && fileIds.length > 0;

  useEffect(() => {
    if (!rule || !active) return;
    let cancelled = false;
    const timer = setTimeout(async () => {
      let preview: RenamePreviewItem[] | null = null;
      let error: string | null = null;
      try {
        preview = await renameApi.preview(fileIds, rule);
      } catch (e) {
        error = e instanceof Error ? e.message : 'Preview failed';
      }
      if (!cancelled) setOutcome({ fileIds, rule, preview, error });
    }, debounceMs);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [fileIds, rule, active, debounceMs]);

  // Never show a preview that belongs to an earlier rule or selection
  const current = active && outcome?.fileIds === fileIds && outcome.rule === rule ? outcome : null;
  return { preview: current?.preview ?? null, loading: active && !current, error: current?.error ?? null };
}
