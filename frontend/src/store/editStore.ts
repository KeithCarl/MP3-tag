import { create } from 'zustand';
import type { Edits } from '../types/frames';

interface EditStore {
  /** Unsaved changes for the selected files. A missing field is kept, '' removes the tag. */
  edits: Edits;
  backup: boolean;
  /** Whether tags are being searched, or were found but not saved yet. */
  hasFoundTags: boolean;
  /** Action waiting for the user to confirm that unsaved changes may be discarded. */
  pendingAction: (() => void) | null;
  setEdit: (field: string, value: string | undefined) => void;
  clearEdits: () => void;
  setBackup: (v: boolean) => void;
  setHasFoundTags: (v: boolean) => void;
  /** Runs the action now, or after confirmation if it would lose unsaved changes. */
  guard: (action: () => void) => void;
  answerGuard: (discard: boolean) => void;
}

export const useEditStore = create<EditStore>((set, get) => ({
  edits: {},
  backup: true,
  hasFoundTags: false,
  pendingAction: null,
  setEdit: (field, value) =>
    set((s) => {
      const edits = { ...s.edits };
      if (value === undefined) delete edits[field];
      else edits[field] = value;
      return { edits };
    }),
  clearEdits: () => set({ edits: {} }),
  setBackup: (backup) => set({ backup }),
  setHasFoundTags: (hasFoundTags) => set({ hasFoundTags }),
  guard: (action) => {
    if (Object.keys(get().edits).length === 0 && !get().hasFoundTags) action();
    else set({ pendingAction: action });
  },
  answerGuard: (discard) => {
    const action = get().pendingAction;
    set(discard ? { pendingAction: null, edits: {}, hasFoundTags: false } : { pendingAction: null });
    if (discard) action?.();
  },
}));
