import { useCallback } from 'react';
import type { MouseEvent } from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react';
import { useFileStore, useVisibleFiles } from '../../store/fileStore';
import { useEditStore } from '../../store/editStore';
import { useJobStore } from '../../store/jobStore';
import { usePlayerStore } from '../../store/playerStore';
import type { SortField } from '../../store/visibleFiles';
import { FileFilter } from './FileFilter';
import { FileRow } from './FileRow';

const COLUMNS: { field: SortField; label: string }[] = [
  { field: 'filename', label: 'Filename' },
  { field: 'track_number', label: 'Track' },
  { field: 'title', label: 'Title' },
  { field: 'artist', label: 'Artist' },
  { field: 'album', label: 'Album' },
  { field: 'album_artist', label: 'Album artist' },
  { field: 'year', label: 'Year' },
  { field: 'genre', label: 'Genre' },
  { field: 'id3_version', label: 'ID3' },
  { field: 'duration_seconds', label: 'Duration' },
  { field: 'path', label: 'Path' },
];

export function FileTable({ emptyMessage }: { emptyMessage: string }) {
  const { files, selectedIds, sortField, sortDir, toggleSort, selectAll, clearSelection } = useFileStore();
  const guard = useEditStore((s) => s.guard);
  const visible = useVisibleFiles();
  const pending = useJobStore((s) => s.pending);
  const playingId = usePlayerStore((s) => (s.playing ? s.file?.file_id : undefined));
  const togglePlay = usePlayerStore((s) => s.toggle);

  const handleRowClick = useCallback((id: string, e: MouseEvent) => {
    const s = useFileStore.getState();
    if (e.shiftKey) guard(() => s.selectRangeTo(id));
    else if (e.ctrlKey || e.metaKey) guard(() => s.toggleSelect(id));
    else if (s.selectedIds.size !== 1 || !s.selectedIds.has(id)) guard(() => s.selectOnly(id));
  }, [guard]);

  const handleCheckbox = useCallback((id: string, e: MouseEvent) => {
    const s = useFileStore.getState();
    guard(() => (e.shiftKey ? s.selectRangeTo(id) : s.toggleSelect(id)));
  }, [guard]);

  if (files.length === 0) {
    return <div className="text-center text-gray-500 py-16">{emptyMessage}</div>;
  }

  const allSelected = visible.length > 0 && selectedIds.size === visible.length;
  const SortIcon = sortDir === 'asc' ? ArrowUp : ArrowDown;

  return (
    <>
      <FileFilter shown={visible.length} />
      <div className="overflow-auto flex-1">
        <table className="w-full text-left border-collapse">
          <thead className="bg-gray-800 sticky top-0">
            <tr>
              <th className="px-2 py-1.5 w-8">
                <input
                  type="checkbox"
                  aria-label="Select all shown files"
                  checked={allSelected}
                  onChange={() => guard(allSelected ? clearSelection : selectAll)}
                  className="block h-3.5 w-3.5 accent-blue-500"
                />
              </th>
              {COLUMNS.map(({ field, label }) => (
                <th
                  key={field}
                  className="px-2 py-1.5 text-left text-xs text-gray-400 uppercase cursor-pointer hover:text-gray-200 whitespace-nowrap"
                  onClick={() => toggleSort(field)}
                >
                  <span className="flex items-center gap-1">
                    {label}
                    {field === sortField ? <SortIcon className="h-3 w-3 text-blue-400" /> : <ArrowUpDown className="h-3 w-3" />}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((f) => (
              <FileRow
                key={f.file_id}
                file={f}
                selected={selectedIds.has(f.file_id)}
                saving={pending.has(f.file_id)}
                playing={f.file_id === playingId}
                onRowClick={handleRowClick}
                onCheckbox={handleCheckbox}
                onPlay={togglePlay}
              />
            ))}
          </tbody>
        </table>
        {visible.length === 0 && <p className="text-center text-gray-500 py-16">No files match the filter.</p>}
      </div>
    </>
  );
}
