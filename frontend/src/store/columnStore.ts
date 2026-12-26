import { create } from 'zustand';
import { TAG_FIELDS, describeFrame, isTagField } from '../types/frames';

/** A column is a file property, a tag field, or the key of a native frame. */
export type ColumnId = string;

const FILE_COLUMNS: Record<string, string> = {
  filename: 'Filename',
  id3_version: 'ID3',
  duration_seconds: 'Duration',
  path: 'Path',
};

/** Columns that can always be chosen, in the order they are shown. Frames come after them. */
export const FIXED_COLUMNS: ColumnId[] = [
  'filename', 'track_number', 'title', 'artist', 'album', 'album_artist', 'year', 'genre',
  'disc_number', 'composer', 'comment', 'lyrics', 'id3_version', 'duration_seconds', 'path',
];

const DEFAULT_SHOWN: ColumnId[] = [
  'filename', 'track_number', 'title', 'artist', 'album', 'album_artist', 'year', 'genre',
  'id3_version', 'duration_seconds', 'path',
];

const DEFAULT_WIDTHS: Record<ColumnId, number> = {
  filename: 210, track_number: 68, title: 160, artist: 130, album: 130, album_artist: 118, year: 64,
  genre: 90, disc_number: 64, id3_version: 72, duration_seconds: 88, path: 110,
};

export const MIN_WIDTH = 40;
export const columnWidth = (widths: Record<ColumnId, number>, id: ColumnId) => widths[id] ?? DEFAULT_WIDTHS[id] ?? 130;

export function describeColumn(id: ColumnId): { name: string; code: string } {
  if (isTagField(id)) return { name: TAG_FIELDS[id].label, code: TAG_FIELDS[id].frame };
  return FILE_COLUMNS[id] ? { name: FILE_COLUMNS[id], code: '' } : describeFrame(id);
}

function inOrder(ids: Iterable<ColumnId>): ColumnId[] {
  const all = new Set(ids).add('filename');
  const frames = [...all].filter((id) => !FIXED_COLUMNS.includes(id));
  frames.sort((a, b) => describeFrame(a).name.localeCompare(describeFrame(b).name) || a.localeCompare(b));
  return [...FIXED_COLUMNS.filter((id) => all.has(id)), ...frames];
}

interface ColumnStore {
  /** Always includes the file name. */
  shown: ColumnId[];
  /** Only the columns that were resized. */
  widths: Record<ColumnId, number>;
  show: (ids: Iterable<ColumnId>) => void;
  setWidth: (id: ColumnId, width: number) => void;
  reset: () => void;
}

const STORAGE_KEY = 'columns';

function saved(): Pick<ColumnStore, 'shown' | 'widths'> {
  try {
    const { shown, widths } = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '');
    if (Array.isArray(shown) && widths && typeof widths === 'object') return { shown: inOrder(shown), widths };
  } catch {
    // Nothing saved yet, or not readable
  }
  return { shown: DEFAULT_SHOWN, widths: {} };
}

/** Columns of the song list, remembered in this browser. */
export const useColumnStore = create<ColumnStore>((set) => ({
  ...saved(),
  show: (ids) => set({ shown: inOrder(ids) }),
  setWidth: (id, width) => set((s) => ({ widths: { ...s.widths, [id]: Math.max(MIN_WIDTH, Math.round(width)) } })),
  reset: () => set({ shown: DEFAULT_SHOWN, widths: {} }),
}));

useColumnStore.subscribe(({ shown, widths }) => localStorage.setItem(STORAGE_KEY, JSON.stringify({ shown, widths })));
