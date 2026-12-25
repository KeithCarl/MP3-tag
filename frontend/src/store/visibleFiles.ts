import type { MP3FileInfo } from '../types/mp3File';

const TAG_COLUMNS = ['track_number', 'title', 'artist', 'album_artist', 'album', 'year', 'genre'] as const;

export type SortField = (typeof TAG_COLUMNS)[number] | 'filename' | 'id3_version' | 'duration_seconds' | 'path';
export type SortDir = 'asc' | 'desc';

export interface ViewOptions {
  filter: string;
  sortField: SortField;
  sortDir: SortDir;
}

// `numeric` puts track 2 before track 10
const collator = new Intl.Collator(undefined, { numeric: true });

function columnText(file: MP3FileInfo, field: SortField): string {
  if (field === 'filename' || field === 'path' || field === 'id3_version') return file[field] ?? '';
  if (field === 'duration_seconds') return String(file.duration_seconds);
  return file.tags[field] ?? '';
}

/** The files as shown on screen: filtered, then sorted. */
export function getVisibleFiles(files: MP3FileInfo[], { filter, sortField, sortDir }: ViewOptions): MP3FileInfo[] {
  const words = filter.toLowerCase().split(/\s+/).filter(Boolean);
  const matches = (f: MP3FileInfo) => {
    const text = [f.filename, f.path, ...TAG_COLUMNS.map((c) => f.tags[c])].join('\n').toLowerCase();
    return words.every((w) => text.includes(w));
  };
  const sign = sortDir === 'asc' ? 1 : -1;
  return (words.length > 0 ? files.filter(matches) : [...files]).sort((a, b) =>
    sign * (sortField === 'duration_seconds'
      ? a.duration_seconds - b.duration_seconds
      : collator.compare(columnText(a, sortField), columnText(b, sortField))),
  );
}
