import { X } from 'lucide-react';
import { useJobStore } from '../../store/jobStore';
import type { Job } from '../../store/jobStore';

const count = (n: number) => `${n} file${n !== 1 ? 's' : ''}`;

function JobRow({ job }: { job: Job }) {
  const { remove, retry } = useJobStore();
  const locked = useJobStore((s) => job.ids.some((id) => s.pending.has(id)));
  const total = job.ids.length;

  return (
    <li className="flex flex-col gap-1 text-xs">
      <div className="flex items-center gap-2">
        <span className="flex-1 min-w-0 truncate text-gray-200" title={`${job.label} ${job.folder}`}>
          {job.label}{job.folder && <span className="text-gray-400"> · {job.folder}</span>}
        </span>
        <span className={`whitespace-nowrap tabular-nums ${job.status === 'failed' ? 'text-red-400' : 'text-gray-400'}`}>
          {job.status === 'running' && `${job.done} of ${total}`}
          {job.status === 'waiting' && `${count(total)} waiting`}
          {job.status === 'failed' && `${count(total)} failed`}
        </span>
        {job.status !== 'running' && (
          <button
            onClick={() => remove(job.key)}
            aria-label={job.status === 'waiting' ? `Cancel ${job.label}` : `Dismiss ${job.label}`}
            title={job.status === 'waiting' ? 'Cancel' : 'Dismiss'}
          >
            <X className="h-3.5 w-3.5 text-gray-400 hover:text-gray-200" />
          </button>
        )}
      </div>
      {job.status === 'running' && (
        <div
          role="progressbar"
          aria-label={job.label}
          aria-valuenow={job.done}
          aria-valuemin={0}
          aria-valuemax={total}
          className="h-1.5 bg-gray-700 rounded-full overflow-hidden"
        >
          <div className="h-full bg-blue-500 transition-[width]" style={{ width: `${(job.done / total) * 100}%` }} />
        </div>
      )}
      {job.status === 'failed' && (
        <div className="flex items-start gap-2">
          <p className="flex-1 min-w-0 break-words text-red-400">{job.error}</p>
          <button
            onClick={() => retry(job.key)}
            disabled={locked}
            className="whitespace-nowrap text-gray-300 underline hover:text-white disabled:opacity-50"
          >
            Try again
          </button>
        </div>
      )}
    </li>
  );
}

/** Changes that are being saved, are waiting, or have failed. */
export function SaveQueue() {
  const jobs = useJobStore((s) => s.jobs);
  if (jobs.length === 0) return null;
  const saving = jobs.some((j) => j.status !== 'failed');

  return (
    <section aria-label="Save queue" className="mt-auto pt-3 border-t border-gray-700 flex flex-col gap-2 min-h-0 flex-shrink-0 max-h-60">
      <h2 className="text-xs font-semibold text-gray-300">{saving ? 'Saving' : 'Not saved'}</h2>
      <ul className="flex flex-col gap-2.5 overflow-y-auto">
        {jobs.map((job) => <JobRow key={job.key} job={job} />)}
      </ul>
      {saving && <p className="text-xs text-gray-500">You can go on with other songs. Keep this page open.</p>}
    </section>
  );
}
