import { memo, useCallback, useRef } from 'react';
import type { MouseEvent } from 'react';
import { useFileStore, useVisibleFiles } from '../../store/fileStore';
import { useEditStore } from '../../store/editStore';
import { useJobStore } from '../../store/jobStore';
import { usePlayerStore } from '../../store/playerStore';
import { columnWidth, describeColumn, useColumnStore } from '../../store/columnStore';
import type { ColumnId } from '../../store/columnStore';
import { columnText } from '../../store/visibleFiles';
import type { MP3FileInfo } from '../../types/mp3File';
import { useRowWindow } from '../../hooks/useRowWindow';
import { ColumnHeader } from './ColumnHeader';
import { FileFilter } from './FileFilter';
import { FileRow } from './FileRow';

const CHECKBOX_WIDTH = 52;
const MAX_FIT = 1500;

interface RowsProps {
  files: MP3FileInfo[];
  /** Only these rows are drawn, with empty space for the others. */
  start: number;
  end: number;
  before: number;
  after: number;
  columns: ColumnId[];
  selectedIds: Set<string>;
  pending: Map<string, unknown>;
  playingId: string | undefined;
  onRowClick: (id: string, e: MouseEvent) => void;
  onCheckbox: (id: string, e: MouseEvent) => void;
  onPlay: (file: MP3FileInfo) => void;
}

// Memoized, so resizing a column does not go through all rows
const Rows = memo(function Rows({ files, start, end, before, after, selectedIds, pending, playingId, ...rest }: RowsProps) {
  return (
    <tbody>
      {before > 0 && <tr aria-hidden style={{ height: before }} />}
      {files.slice(start, end).map((f) => (
        <FileRow
          key={f.file_id}
          file={f}
          selected={selectedIds.has(f.file_id)}
          saving={pending.has(f.file_id)}
          playing={f.file_id === playingId}
          {...rest}
        />
      ))}
      {after > 0 && <tr aria-hidden style={{ height: after }} />}
    </tbody>
  );
});

export function FileTable({ emptyMessage }: { emptyMessage: string }) {
  const { files, selectedIds, sortField, sortDir, toggleSort, selectAll, clearSelection } = useFileStore();
  const guard = useEditStore((s) => s.guard);
  const visible = useVisibleFiles();
  const pending = useJobStore((s) => s.pending);
  const { shown, widths, setWidth } = useColumnStore();
  const tableRef = useRef<HTMLTableElement>(null);
  const { scrollRef, ...rowWindow } = useRowWindow(visible.length);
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

  /** Makes a column as wide as its longest text. */
  const fit = (id: string) => {
    const table = tableRef.current;
    const ctx = document.createElement('canvas').getContext('2d');
    if (!table || !ctx) return;
    const { fontFamily, fontSize } = getComputedStyle(table.querySelector('tr[data-row] td:nth-child(2)') ?? table);
    ctx.font = `${fontSize} ${fontFamily}`;
    let widest = ctx.measureText(describeColumn(id).name.toUpperCase()).width + 20;
    for (const f of visible) widest = Math.max(widest, ctx.measureText(columnText(f, id).replaceAll('\n', ' / ')).width);
    setWidth(id, Math.min(Math.ceil(widest) + 20, MAX_FIT));
  };

  const totalWidth = CHECKBOX_WIDTH + shown.reduce((sum, id) => sum + columnWidth(widths, id), 0);

  return (
    <>
      <FileFilter shown={visible.length} />
      <div ref={scrollRef} className="overflow-auto flex-1">
        <table ref={tableRef} className="w-full table-fixed text-left border-collapse" style={{ minWidth: totalWidth }}>
          <colgroup>
            <col style={{ width: CHECKBOX_WIDTH }} />
            {shown.map((id) => <col key={id} style={{ width: columnWidth(widths, id) }} />)}
            <col />
          </colgroup>
          <thead className="bg-gray-800 sticky top-0 z-10">
            <tr>
              <th className="px-2 py-1.5">
                <input
                  type="checkbox"
                  aria-label="Select all shown files"
                  checked={allSelected}
                  onChange={() => guard(allSelected ? clearSelection : selectAll)}
                  className="block h-3.5 w-3.5 accent-blue-500"
                />
              </th>
              {shown.map((id) => (
                <ColumnHeader
                  key={id}
                  id={id}
                  width={columnWidth(widths, id)}
                  sorted={id === sortField ? sortDir : null}
                  onSort={toggleSort}
                  onResize={setWidth}
                  onFit={fit}
                />
              ))}
              <th />
            </tr>
          </thead>
          <Rows
            files={visible}
            {...rowWindow}
            columns={shown}
            selectedIds={selectedIds}
            pending={pending}
            playingId={playingId}
            onRowClick={handleRowClick}
            onCheckbox={handleCheckbox}
            onPlay={togglePlay}
          />
        </table>
        {visible.length === 0 && <p className="text-center text-gray-500 py-16">No files match the filter.</p>}
      </div>
    </>
  );
}
