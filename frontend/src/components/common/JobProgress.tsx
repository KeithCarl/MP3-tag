import { useJobStore } from '../../store/jobStore';

export function JobProgress() {
  const job = useJobStore((s) => s.job);
  if (!job) return null;
  return (
    <div className="flex-1 min-w-0 flex items-center gap-2">
      <div
        role="progressbar"
        aria-label="Saving"
        aria-valuenow={job.done}
        aria-valuemin={0}
        aria-valuemax={job.total}
        className="flex-1 h-1.5 bg-gray-700 rounded-full overflow-hidden"
      >
        <div className="h-full bg-blue-500 transition-[width]" style={{ width: `${(job.done / job.total) * 100}%` }} />
      </div>
      <span className="text-xs text-gray-400 whitespace-nowrap tabular-nums">{job.done} of {job.total}</span>
    </div>
  );
}
