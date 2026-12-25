export type RenameMode = 'template' | 'regex';

export interface RenameRule {
  mode: RenameMode;
  pattern: string;
  replacement?: string;
}

export interface RenamePreviewItem {
  file_id: string;
  old_name: string;
  new_name: string;
  conflict: boolean;
  error: string | null;
}

export interface RenameApplyResult {
  file_id: string;
  old_name: string;
  new_name: string;
  new_file_id: string | null;
  success: boolean;
  error: string | null;
}
