import { create } from 'zustand';
import type { MP3FileInfo } from '../types/mp3File';

interface FileStore {
  files: MP3FileInfo[];
  selectedIds: Set<string>;
  scannedPaths: string[];
  capped: boolean;
  setFiles: (files: MP3FileInfo[], paths: string[], capped: boolean) => void;
  updateFile: (updated: MP3FileInfo) => void;
  toggleSelect: (id: string) => void;
  selectAll: () => void;
  clearSelection: () => void;
  /** Selects everything between two files, in the order shown on screen. */
  rangeSelect: (visibleIds: string[], fromId: string, toId: string) => void;
  /** Swaps files for new versions, keyed by old file_id. The id may change. */
  replaceFiles: (updated: Map<string, MP3FileInfo>) => void;
}

export const useFileStore = create<FileStore>((set) => ({
  files: [],
  selectedIds: new Set(),
  scannedPaths: [],
  capped: false,

  setFiles: (files, paths, capped) =>
    set({ files, scannedPaths: paths, capped, selectedIds: new Set() }),

  updateFile: (updated) =>
    set((s) => ({ files: s.files.map((f) => (f.file_id === updated.file_id ? updated : f)) })),

  toggleSelect: (id) =>
    set((s) => {
      const next = new Set(s.selectedIds);
      if (!next.delete(id)) next.add(id);
      return { selectedIds: next };
    }),

  selectAll: () =>
    set((s) => ({ selectedIds: new Set(s.files.map((f) => f.file_id)) })),

  clearSelection: () => set({ selectedIds: new Set() }),

  rangeSelect: (visibleIds, fromId, toId) =>
    set((s) => {
      const b = visibleIds.indexOf(toId);
      const from = visibleIds.indexOf(fromId);
      const a = from === -1 ? b : from;
      const [lo, hi] = a < b ? [a, b] : [b, a];
      const next = new Set(s.selectedIds);
      for (let i = lo; i <= hi; i++) next.add(visibleIds[i]);
      return { selectedIds: next };
    }),

  replaceFiles: (updated) =>
    set((s) => ({
      files: s.files.map((f) => updated.get(f.file_id) ?? f),
      selectedIds: new Set([...s.selectedIds].map((id) => updated.get(id)?.file_id ?? id)),
    })),
}));
