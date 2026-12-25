export interface MBRecording {
  id: string;
  title: string;
  artist: string | null;
  album: string | null;
  year: string | null;
  track_number: string | null;
  score: number | null;
}

export interface TagDiffField {
  field: string;
  old_value: string | null;
  new_value: string | null;
}

export interface TagDiffResult {
  file_id: string;
  filename: string;
  diff: TagDiffField[];
  error?: string | null;
}
