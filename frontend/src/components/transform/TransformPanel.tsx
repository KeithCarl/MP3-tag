import { useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { X } from 'lucide-react';
import { transformApi } from '../../api/transformApi';
import { useDebouncedPreview } from '../../hooks/useDebouncedPreview';
import { useEditStore } from '../../store/editStore';
import { useFileStore, useVisibleFiles } from '../../store/fileStore';
import { refreshFiles } from '../../store/refreshFiles';
import { useUIStore } from '../../store/uiStore';
import type { TransformAction } from '../../types/transform';
import { LoadingSpinner } from '../common/LoadingSpinner';
import { DryRunDiff } from '../tags/DryRunDiff';

interface Input {
  fileIds: string[];
  action: TransformAction;
}

const load = ({ fileIds, action }: Input) => transformApi.preview(fileIds, action);

interface TransformPanelProps {
  title: string;
  /** Must be memoized; null while the form is incomplete. */
  action: TransformAction | null;
  children: ReactNode;
}

/** Form around an action, with a live preview that must be shown before applying. */
export function TransformPanel({ title, action, children }: TransformPanelProps) {
  const { selectedIds } = useFileStore();
  const visible = useVisibleFiles();
  const { backup, setBackup } = useEditStore();
  const { setPanel, addToast } = useUIStore();
  const [applying, setApplying] = useState(false);

  // In the order shown, which is what track numbering follows
  const fileIds = useMemo(
    () => visible.filter((f) => selectedIds.has(f.file_id)).map((f) => f.file_id),
    [visible, selectedIds],
  );
  const input = useMemo(() => (action && fileIds.length > 0 ? { fileIds, action } : null), [fileIds, action]);
  const { preview, loading, error } = useDebouncedPreview(input, load);

  const changed = preview?.filter((r) => r.diff.length > 0) ?? [];
  const problems = preview?.filter((r) => !r.success) ?? [];

  const handleApply = async () => {
    if (!input || changed.length === 0) return;
    setApplying(true);
    try {
      const ids = changed.map((r) => r.file_id);
      const results = await transformApi.apply(input.fileIds, input.action, backup);
      const failed = results.filter((r) => !r.success && ids.includes(r.file_id));
      await refreshFiles(ids);
      const done = ids.length - failed.length;
      const summary = `Changed ${done} file${done !== 1 ? 's' : ''}`;
      if (failed.length > 0) {
        addToast(`${summary}, ${failed.length} failed. ${failed[0].filename}: ${failed[0].error}`, 'error');
      } else {
        addToast(`${summary}!`, 'success');
        setPanel(null);
      }
    } catch (e) {
      addToast(e instanceof Error ? e.message : 'Could not apply the changes', 'error');
    } finally {
      setApplying(false);
    }
  };

  return (
    <section aria-label={title} className="flex flex-col gap-4 p-4 bg-gray-800 rounded-lg">
      <div className="flex justify-between items-center">
        <h2 className="font-semibold text-gray-100">{title} — {fileIds.length} selected</h2>
        <button onClick={() => setPanel(null)} aria-label="Close"><X className="h-5 w-5 text-gray-400 hover:text-gray-200" /></button>
      </div>
      {children}
      {loading && <div className="flex justify-center"><LoadingSpinner size="sm" /></div>}
      {error && <p className="text-red-400 text-sm">{error}</p>}
      {problems.length > 0 && (
        <div className="text-amber-400 text-xs">
          <p>⚠ {problems.length} of {fileIds.length} files will be left as they are:</p>
          <ul className="max-h-24 overflow-y-auto">
            {problems.map((r) => <li key={r.file_id}>{r.filename || 'Unknown file'}: {r.error}</li>)}
          </ul>
        </div>
      )}
      {preview && <DryRunDiff diffs={preview} />}
      <div className="flex items-center justify-between">
        <label className="flex items-center gap-2 text-sm text-gray-300 cursor-pointer">
          <input type="checkbox" checked={backup} onChange={(e) => setBackup(e.target.checked)} className="accent-blue-500" />
          Keep a backup of the original
        </label>
        <button
          disabled={changed.length === 0 || applying}
          onClick={handleApply}
          className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded text-sm font-medium disabled:opacity-50"
        >
          {applying ? 'Applying...' : `Apply to ${changed.length} file${changed.length !== 1 ? 's' : ''}`}
        </button>
      </div>
    </section>
  );
}
