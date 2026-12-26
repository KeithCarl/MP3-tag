import { create } from 'zustand';
import type { ID3VersionOption } from '../api/tagsApi';
import type { TagData } from '../types/mp3File';
import { useJobStore } from './jobStore';
import { useUIStore } from './uiStore';

interface EditStore {
  /** Unsaved changes for the selected files. A missing field is kept, '' removes the tag. */
  edits: TagData;
  version: ID3VersionOption;
  backup: boolean;
  /** Action waiting for the user to confirm that unsaved changes may be discarded. */
  pendingAction: (() => void) | null;
  setEdit: (field: keyof TagData, value: string | undefined) => void;
  clearEdits: () => void;
  setVersion: (v: ID3VersionOption) => void;
  setBackup: (v: boolean) => void;
  /**
   * Runs the action now, or after confirmation if it would lose unsaved changes.
   * Refuses while files are being saved, as the selection must not change then.
   */
  guard: (action: () => void) => void;
  answerGuard: (discard: boolean) => void;
}

export const useEditStore = create<EditStore>((set, get) => ({
  edits: {},
  version: 'id3v2.4',
  backup: true,
  pendingAction: null,
  setEdit: (field, value) =>
    set((s) => {
      const edits = { ...s.edits };
      if (value === undefined) delete edits[field];
      else edits[field] = value;
      return { edits };
    }),
  clearEdits: () => set({ edits: {} }),
  setVersion: (version) => set({ version }),
  setBackup: (backup) => set({ backup }),
  guard: (action) => {
    if (useJobStore.getState().job) useUIStore.getState().addToast('Wait until saving is done');
    else if (Object.keys(get().edits).length === 0) action();
    else set({ pendingAction: action });
  },
  answerGuard: (discard) => {
    const action = get().pendingAction;
    set(discard ? { pendingAction: null, edits: {} } : { pendingAction: null });
    if (discard) action?.();
  },
}));
