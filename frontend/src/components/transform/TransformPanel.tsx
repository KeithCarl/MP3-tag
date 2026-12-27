import { useMemo } from 'react';
import type { ReactNode } from 'react';
import { X } from 'lucide-react';
import { useShallow } from 'zustand/react/shallow';
import { transformApi } from '../../api/transformApi';
import { useDebouncedPreview } from '../../hooks/useDebouncedPreview';
import { useEditStore } from '../../store/editStore';
import { useFileStore } from '../../store/fileStore';
import { useJobStore, useSelectionPending } from '../../store/jobStore';
import { useUIStore } from '../../store/uiStore';
import { getVisibleFiles } from '../../store/visibleFiles';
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
  // In the order shown, which is what track numbering follows. useShallow keeps the
  // same array while a scan adds other files, so the preview does not restart.
  const selectedFiles = useFileStore(
    useShallow((s) => getVisibleFiles(s.files.filter((f) => s.selectedIds.has(f.file_id)), s)),
  );
  const { backup, setBackup } = useEditStore();
  const { setPanel } = useUIStore();
  const addJob = useJobStore((s) => s.add);
  // The preview has to wait for the new tags
  const busy = useSelectionPending();

  const fileIds = useMemo(() => selectedFiles.map((f) => f.file_id), [selectedFiles]);
  const input = useMemo(() => (action && fileIds.length > 0 && !busy ? { fileIds, action } : null), [fileIds, action, busy]);
  const { preview, loading, error } = useDebouncedPreview(input, load);

  const changed = preview?.filter((r) => r.diff.length > 0) ?? [];
  const problems = preview?.filter((r) => !r.success) ?? [];

  const handleApply = () => {
    if (!input || changed.length === 0) return;
    const { fileIds: all, action: agreed } = input;
    const ids = new Set(changed.map((r) => r.file_id));
    addJob({
      label: title,
      files: selectedFiles.filter((f) => ids.has(f.file_id)),
      summary: (n) => `Changed ${n} file${n !== 1 ? 's' : ''}`,
      work: async (id) => {
        const position = { offset: all.indexOf(id), total_files: all.length };
        const result = await transformApi.apply(id, agreed, backup, position);
        if (!result.success) throw new Error(`${result.filename}: ${result.error}`);
      },
    });
    setPanel(null);
  };

  return (
    <section aria-label={title} className="flex flex-col gap-4 p-4 bg-gray-800 rounded-lg">
      <div className="flex justify-between items-center">
        <h2 className="font-semibold text-gray-100">{title} — {fileIds.length} selected</h2>
        <button onClick={() => setPanel(null)} aria-label="Close"><X className="h-5 w-5 text-gray-400 hover:text-gray-200" /></button>
      </div>
      <div className="flex flex-col gap-4">{children}</div>
      {busy && <p className="text-xs text-gray-400">These songs are being saved. The preview is shown when that is done.</p>}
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
      <div className="flex items-center justify-between gap-4">
        <label className="flex items-center gap-2 text-sm text-gray-300 cursor-pointer">
          <input type="checkbox" checked={backup} onChange={(e) => setBackup(e.target.checked)} className="accent-blue-500" />
          Keep a backup of the original
        </label>
        <button
          disabled={changed.length === 0}
          onClick={handleApply}
          className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded text-sm font-medium disabled:opacity-50"
        >
          {`Apply to ${changed.length} file${changed.length !== 1 ? 's' : ''}`}
        </button>
      </div>
    </section>
  );
}
