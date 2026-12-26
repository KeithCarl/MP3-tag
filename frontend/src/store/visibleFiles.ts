import { isTagField } from '../types/frames';
import { formatDuration } from '../types/duration';
import type { MP3FileInfo } from '../types/mp3File';
import { useColumnStore } from './columnStore';
import type { ColumnId } from './columnStore';

/** Searched by the filter even if their column is hidden. */
const ALWAYS_SEARCHED: ColumnId[] = ['filename', 'path', 'track_number', 'title', 'artist', 'album_artist', 'album', 'year', 'genre'];

export type SortDir = 'asc' | 'desc';

export interface ViewOptions {
  filter: string;
  sortField: ColumnId;
  sortDir: SortDir;
}

// `numeric` puts track 2 before track 10
const collator = new Intl.Collator(undefined, { numeric: true });

/** The text of a file in a column. Several values are on separate lines. */
export function columnText(file: MP3FileInfo, id: ColumnId): string {
  if (isTagField(id)) return file.tags[id] ?? '';
  if (id === 'filename' || id === 'path' || id === 'id3_version') return file[id] ?? '';
  if (id === 'duration_seconds') return formatDuration(file.duration_seconds);
  return file.frames[id]?.text ?? '';
}

/** The files as shown on screen: filtered, then sorted. The filter also searches the shown columns. */
export function getVisibleFiles(
  files: MP3FileInfo[],
  { filter, sortField, sortDir }: ViewOptions,
  shown: ColumnId[] = useColumnStore.getState().shown,
): MP3FileInfo[] {
  const words = filter.toLowerCase().split(/\s+/).filter(Boolean);
  const searched = [...new Set([...ALWAYS_SEARCHED, ...shown.filter((id) => id !== 'duration_seconds' && id !== 'id3_version')])];
  const matches = (f: MP3FileInfo) => {
    const text = searched.map((id) => columnText(f, id)).join('\n').toLowerCase();
    return words.every((w) => text.includes(w));
  };
  const sign = sortDir === 'asc' ? 1 : -1;
  return (words.length > 0 ? files.filter(matches) : [...files]).sort((a, b) =>
    sign * (sortField === 'duration_seconds'
      ? a.duration_seconds - b.duration_seconds
      : collator.compare(columnText(a, sortField), columnText(b, sortField))),
  );
}
