import { create } from 'zustand';
import { filesApi } from '../api/filesApi';
import type { Edits } from '../types/frames';
import type { MP3FileInfo } from '../types/mp3File';
import { useFileStore } from './fileStore';
import { useUIStore } from './uiStore';

const AT_ONCE = 4;
const SHOW_EVERY_MS = 300;

interface NewJob {
  /** What is done, such as "Save tags". */
  label: string;
  files: MP3FileInfo[];
  /** Changes one file. Throws if that fails; the other files go on. */
  work: (id: string) => Promise<void>;
  /** Message when finished, such as "Saved 3 files". */
  summary: (count: number) => string;
  /** The new tags, if they are the same for all files. Shown in the tag panel until they are saved. */
  tags?: Edits;
  atOnce?: number;
}

export interface Job extends Omit<NewJob, 'files'> {
  key: number;
  /** Where the files are, to recognise the job by. */
  folder: string;
  status: 'waiting' | 'running' | 'failed';
  /** After a failure, only the files that failed. */
  ids: string[];
  done: number;
  error?: string;
}

interface JobStore {
  /** Finished jobs are removed; failed ones stay until they are retried or dismissed. */
  jobs: Job[];
  /** Files that are not saved yet, with their new tags if known. They can't be changed meanwhile. */
  pending: Map<string, Edits | undefined>;
  add: (job: NewJob) => void;
  /** Takes a waiting or failed job out of the queue. */
  remove: (key: number) => void;
  retry: (key: number) => void;
}

const message = (e: unknown) => (e instanceof Error ? e.message : 'Unknown error');

function folderOf(files: MP3FileInfo[]): string {
  const paths = [...new Set(files.map((f) => f.path))];
  const name = paths[0] === '.' ? '' : (paths[0]?.split('/').pop() ?? '');
  return paths.length > 1 ? `${name || 'main folder'} + ${paths.length - 1} more` : name;
}

let nextKey = 1;
let running = false;

/** Queue of changes to files. Jobs run one after the other, whatever is shown on screen. */
export const useJobStore = create<JobStore>((set, get) => {
  const update = (key: number, change: Partial<Job>) =>
    set((s) => ({ jobs: s.jobs.map((j) => (j.key === key ? { ...j, ...change } : j)) }));

  const release = (ids: Iterable<string>) =>
    set((s) => {
      const pending = new Map(s.pending);
      for (const id of ids) pending.delete(id);
      return { pending };
    });

  /** Changes the files a few at a time and shows each result in the list soon after it is done. */
  const run = async (job: Job) => {
    update(job.key, { status: 'running', done: 0, error: undefined });
    const failed: string[] = [];
    let error: string | undefined;
    let reloadError: string | undefined;
    let done = 0;

    let updated = new Map<string, MP3FileInfo>();
    let finished: string[] = [];
    // Redrawing a long list for every single file would be slow
    const show = () => {
      if (finished.length === 0) return;
      useFileStore.getState().replaceFiles(updated);
      release(finished);
      updated = new Map();
      finished = [];
    };
    const timer = setInterval(show, SHOW_EVERY_MS);

    const handle = async (id: string) => {
      let ok = true;
      try {
        await job.work(id);
      } catch (e) {
        ok = false;
        failed.push(id);
        error ??= message(e);
      }
      try {
        updated.set(id, await filesApi.getInfo(id));
      } catch (e) {
        if (ok) reloadError ??= message(e);
      }
      finished.push(id);
      done += 1;
      update(job.key, { done });
    };

    const queue = job.ids.values();
    const worker = async () => {
      for (const id of queue) await handle(id);
    };
    await Promise.all(Array.from({ length: job.atOnce ?? AT_ONCE }, worker));
    clearInterval(timer);
    show();

    const { addToast } = useUIStore.getState();
    const summary = job.summary(job.ids.length - failed.length);
    if (failed.length > 0) {
      update(job.key, { status: 'failed', ids: failed, error });
      addToast(`${summary}, ${failed.length} failed. ${error}`, 'error');
    } else {
      set((s) => ({ jobs: s.jobs.filter((j) => j.key !== job.key) }));
      if (reloadError) addToast(`${summary}, but could not reload them: ${reloadError}`, 'error');
      else addToast(`${summary}!`, 'success');
    }
  };

  const runAll = async () => {
    if (running) return;
    running = true;
    try {
      let next: Job | undefined;
      while ((next = get().jobs.find((j) => j.status === 'waiting'))) await run(next);
    } finally {
      running = false;
    }
  };

  const enqueue = (job: Job) => {
    set((s) => {
      const pending = new Map(s.pending);
      for (const id of job.ids) pending.set(id, job.tags);
      return { jobs: [...s.jobs.filter((j) => j.key !== job.key), job], pending };
    });
    void runAll();
  };

  return {
    jobs: [],
    pending: new Map(),
    add: ({ files, ...job }) =>
      enqueue({ ...job, key: nextKey++, folder: folderOf(files), status: 'waiting', ids: files.map((f) => f.file_id), done: 0 }),
    remove: (key) => {
      const job = get().jobs.find((j) => j.key === key);
      if (!job || job.status === 'running') return;
      set((s) => ({ jobs: s.jobs.filter((j) => j.key !== key) }));
      if (job.status === 'waiting') release(job.ids);
    },
    retry: (key) => {
      const job = get().jobs.find((j) => j.key === key);
      if (job?.status === 'failed') enqueue({ ...job, status: 'waiting', done: 0, error: undefined });
    },
  };
});

/** Whether any of the selected files is still being saved. */
export function useSelectionPending(): boolean {
  const selectedIds = useFileStore((s) => s.selectedIds);
  return useJobStore((s) => s.pending.size > 0 && [...selectedIds].some((id) => s.pending.has(id)));
}

// The queue lives in this browser tab, so closing it would lose the changes that are left
window.addEventListener('beforeunload', (e) => {
  if (useJobStore.getState().pending.size > 0) e.preventDefault();
});
