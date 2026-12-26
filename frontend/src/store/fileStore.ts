import { useMemo } from 'react';
import { create } from 'zustand';
import type { MP3FileInfo } from '../types/mp3File';
import { usePlayerStore } from './playerStore';
import { getVisibleFiles } from './visibleFiles';
import type { SortField, ViewOptions } from './visibleFiles';

interface FileStore extends ViewOptions {
  files: MP3FileInfo[];
  /** Only ever holds visible files, so files hidden by the filter are never edited. */
  selectedIds: Set<string>;
  /** Where a shift-click range starts. */
  anchorId: string | null;
  setFiles: (files: MP3FileInfo[]) => void;
  /** Adds newly loaded files. Never touches the others, which may have been edited meanwhile. */
  addFiles: (files: MP3FileInfo[]) => void;
  /**
   * Swaps files for new versions, keyed by old file_id. The id may change.
   * With `keepHidden`, files that no longer match the filter stay selected until dropHiddenSelection.
   */
  replaceFiles: (updated: Map<string, MP3FileInfo>, keepHidden?: boolean) => void;
  dropHiddenSelection: () => void;
  setFilter: (filter: string) => void;
  toggleSort: (field: SortField) => void;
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
  selectedIds: new Set(),
  anchorId: null,
  filter: '',
  sortField: 'filename',
  sortDir: 'asc',

  setFiles: (files) => set((s) => ({ files, selectedIds: keepVisible({ ...s, files }, s.selectedIds) })),

  addFiles: (added) => set((s) => ({ files: [...s.files, ...added] })),

  replaceFiles: (updated, keepHidden = false) => {
    set((s) => {
      const files = s.files.map((f) => updated.get(f.file_id) ?? f);
      const selected = new Set([...s.selectedIds].map((id) => updated.get(id)?.file_id ?? id));
      return { files, selectedIds: keepHidden ? selected : keepVisible({ ...s, files }, selected) };
    });
    usePlayerStore.getState().filesReplaced(updated);
  },

  dropHiddenSelection: () => set((s) => ({ selectedIds: keepVisible(s, s.selectedIds) })),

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
  return useMemo(() => getVisibleFiles(files, { filter, sortField, sortDir }), [files, filter, sortField, sortDir]);
}
