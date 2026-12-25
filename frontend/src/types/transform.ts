export type TextField = 'title' | 'artist' | 'album_artist' | 'album' | 'genre' | 'composer' | 'comment';
export type CaseMode = 'title' | 'sentence' | 'upper' | 'lower';

export type TransformAction =
  | { type: 'filename'; pattern: string }
  | { type: 'case'; fields: TextField[]; mode: CaseMode }
  | { type: 'replace'; fields: TextField[]; find: string; replace: string; match_case: boolean }
  | { type: 'trim'; fields: TextField[] }
  | { type: 'number'; start: number; pad: boolean; total: boolean };
