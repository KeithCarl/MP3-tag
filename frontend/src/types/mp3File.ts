export type ID3Version = 'id3v1.1' | 'id3v2.3' | 'id3v2.4' | 'none';

export interface TagData {
  title?: string | null;
  artist?: string | null;
  album_artist?: string | null;
  album?: string | null;
  year?: string | null;
  genre?: string | null;
  track_number?: string | null;
  disc_number?: string | null;
  composer?: string | null;
  comment?: string | null;
  lyrics?: string | null;
}

export interface FrameInfo {
  /** One value per line. */
  text: string;
  /** Only text can be edited. Data can be removed; pictures are changed with the cover tools. */
  kind: 'text' | 'data' | 'picture';
  /** Only the start of a long text is given. */
  cut: boolean;
}

export interface MP3FileInfo {
  file_id: string;
  filename: string;
  path: string;
  size_bytes: number;
  duration_seconds: number;
  bitrate_kbps: number;
  id3_version: ID3Version;
  tags: TagData;
  /** Every ID3 frame without a field in TagData, by key such as TBPM or TXXX:MOOD. */
  frames: Record<string, FrameInfo>;
  has_backup: boolean;
  /** Fingerprint of the cover picture; equal covers have equal ids. */
  cover_id: string | null;
}

export interface FolderNode {
  name: string;
  path: string;
  mp3_count: number;
  has_subdirs: boolean;
  children?: FolderNode[];
}

/** A folder with music: the main one, or one added in the app. */
export interface MusicFolder extends FolderNode {
  removable: boolean;
  /** False for a drive that is not connected. */
  available: boolean;
  writable: boolean;
}

/** Any folder on the server, to choose one to add. An empty path is the list of drives. */
export interface ServerFolder {
  path: string;
  parent: string;
  folders: { name: string; path: string }[];
  mp3_count: number;
}

export interface ScanResponse {
  files: MP3FileInfo[];
  total: number;
  capped: boolean;
  scanned_paths: string[];
}
