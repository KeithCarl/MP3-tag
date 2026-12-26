import { create } from 'zustand';
import { filesApi } from '../api/filesApi';
import type { MP3FileInfo } from '../types/mp3File';
import { useFileStore } from './fileStore';

const AT_ONCE = 4;
const SHOW_EVERY_MS = 300;

/** Progress of the running job; null when there is none. */
export const useJobStore = create<{ job: { done: number; total: number } | null }>(() => ({ job: null }));

/**
 * Changes files one by one and shows each result in the list soon after it is done.
 * `work` throws if a file fails; the others go on. Returns the error messages.
 * Meanwhile the selection can't change, see guard() in editStore.
 */
export async function runJob(
  ids: string[],
  work: (id: string) => Promise<void>,
  atOnce = AT_ONCE,
): Promise<string[]> {
  if (useJobStore.getState().job) throw new Error('Wait until saving is done');
  useJobStore.setState({ job: { done: 0, total: ids.length } });

  const { replaceFiles, dropHiddenSelection } = useFileStore.getState();
  const errors: string[] = [];
  let updated = new Map<string, MP3FileInfo>();
  // Redrawing a long list for every single file would be slow
  const show = () => {
    if (updated.size === 0) return;
    replaceFiles(updated, true);
    updated = new Map();
  };
  const timer = setInterval(show, SHOW_EVERY_MS);

  const handle = async (id: string) => {
    let failed = false;
    try {
      await work(id);
    } catch (e) {
      failed = true;
      errors.push(e instanceof Error ? e.message : 'Unknown error');
    }
    try {
      updated.set(id, await filesApi.getInfo(id));
    } catch (e) {
      if (!failed) errors.push(`Saved, but could not reload: ${e instanceof Error ? e.message : 'unknown error'}`);
    }
    useJobStore.setState(({ job }) => ({ job: job && { ...job, done: job.done + 1 } }));
  };

  const queue = ids.values();
  const worker = async () => {
    for (const id of queue) await handle(id);
  };
  try {
    await Promise.all(Array.from({ length: atOnce }, worker));
  } finally {
    clearInterval(timer);
    show();
    dropHiddenSelection();
    useJobStore.setState({ job: null });
  }
  return errors;
}
