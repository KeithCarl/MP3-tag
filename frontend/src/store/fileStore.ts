import { useMemo } from 'react';
import { create } from 'zustand';
import type { MP3FileInfo } from '../types/mp3File';
import { usePlayerStore } from './playerStore';
import { getVisibleFiles } from './visibleFiles';
import { useColumnStore } from './columnStore';
import type { ColumnId } from './columnStore';
import type { ViewOptions } from './visibleFiles';

interface FileStore extends ViewOptions {
  files: MP3FileInfo[];
  /** Only ever holds visible files, so files hidden by the filter are never edited. */
  selectedIds: Set<string>;
  /** Where a shift-click range starts. */
  anchorId: string | null;
  /** Files changed since the list was last set, by old file_id. The scan may have read them before that. */
  changed: Map<string, MP3FileInfo>;
  setFiles: (files: MP3FileInfo[]) => void;
  /** Adds newly loaded files. Never touches the others, which may have been edited meanwhile. */
  addFiles: (files: MP3FileInfo[]) => void;
  /** Swaps files for new versions, keyed by old file_id. The id may change. */
  replaceFiles: (updated: Map<string, MP3FileInfo>) => void;
  setFilter: (filter: string) => void;
  toggleSort: (field: ColumnId) => void;
  selectOnly: (id: string) => void;
  toggleSelect: (id: string) => void;
  selectRangeTo: (id: string) => void;
  selectAll: () => void;
  clearSelection: () => void;
}

const visibleIds = (s: FileStore) => getVisibleFiles(s.files, s).map((f) => f.file_id);

function keepVisible(s: FileStore, selectedIds: Set<string>): Set<string> {
  if (selectedIds.size === 0) return selectedIds;
  const visible = new Set(visibleIds(s));
  return new Set([...selectedIds].filter((id) => visible.has(id)));
}

export const useFileStore = create<FileStore>((set) => ({
  files: [],
  changed: new Map(),
  selectedIds: new Set(),
  anchorId: null,
  filter: '',
  sortField: 'filename',
  sortDir: 'asc',

  setFiles: (files) => set((s) => ({ files, changed: new Map(), selectedIds: keepVisible({ ...s, files }, s.selectedIds) })),

  addFiles: (added) => set((s) => ({ files: [...s.files, ...added.map((f) => s.changed.get(f.file_id) ?? f)] })),

  replaceFiles: (updated) => {
    set((s) => {
      const files = s.files.map((f) => updated.get(f.file_id) ?? f);
      const selected = new Set([...s.selectedIds].map((id) => updated.get(id)?.file_id ?? id));
      return { files, changed: new Map([...s.changed, ...updated]), selectedIds: keepVisible({ ...s, files }, selected) };
    });
    usePlayerStore.getState().filesReplaced(updated);
  },

  setFilter: (filter) => set((s) => ({ filter, selectedIds: keepVisible({ ...s, filter }, s.selectedIds) })),

  toggleSort: (field) =>
    set((s) => ({
      sortField: field,
      sortDir: field === s.sortField && s.sortDir === 'asc' ? 'desc' : 'asc',
    })),

  selectOnly: (id) => set({ selectedIds: new Set([id]), anchorId: id }),

  toggleSelect: (id) =>
    set((s) => {
      const next = new Set(s.selectedIds);
      if (!next.delete(id)) next.add(id);
      return { selectedIds: next, anchorId: id };
    }),

  selectRangeTo: (id) =>
    set((s) => {
      const ids = visibleIds(s);
      const end = ids.indexOf(id);
      const anchor = s.anchorId ? ids.indexOf(s.anchorId) : -1;
      const start = anchor === -1 ? end : anchor;
      return {
        selectedIds: new Set(ids.slice(Math.min(start, end), Math.max(start, end) + 1)),
        anchorId: ids[start],
      };
    }),

  selectAll: () => set((s) => ({ selectedIds: new Set(visibleIds(s)) })),

  clearSelection: () => set({ selectedIds: new Set() }),
}));

export function useVisibleFiles(): MP3FileInfo[] {
  const { files, filter, sortField, sortDir } = useFileStore();
  const shown = useColumnStore((s) => s.shown);
  return useMemo(
    () => getVisibleFiles(files, { filter, sortField, sortDir }, shown),
    [files, filter, sortField, sortDir, shown],
  );
}
