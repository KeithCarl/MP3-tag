import { Pause, Play, Volume2, VolumeX, X } from 'lucide-react';
import { usePlayerStore } from '../../store/playerStore';
import { formatDuration } from '../../types/duration';

export function PlayerBar() {
  const { file, playing, time, duration, volume, toggle, seek, setVolume, close } = usePlayerStore();
  if (!file) return null;

  const title = file.tags.title || file.filename;
  return (
    <section aria-label="Player" className="flex items-center gap-3 px-3 py-1.5 bg-gray-800 border-t border-gray-700 text-gray-100">
      <button
        onClick={() => toggle(file)}
        aria-label={playing ? 'Pause' : 'Play'}
        className="p-1.5 rounded-full bg-blue-600 hover:bg-blue-700 text-white"
      >
        {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
      </button>
      <div className="w-56 min-w-0" title={file.filename}>
        <p className="text-sm truncate">{title}</p>
        <p className="text-xs text-gray-400 truncate">{file.tags.artist || 'Unknown artist'}</p>
      </div>
      <span className="text-xs text-gray-400 tabular-nums">{formatDuration(time)}</span>
      <input
        type="range"
        aria-label="Position"
        aria-valuetext={`${formatDuration(time)} of ${formatDuration(duration)}`}
        min={0}
        max={duration}
        step="any"
        value={Math.min(time, duration)}
        onChange={(e) => seek(Number(e.target.value))}
        className="flex-1 min-w-0 accent-blue-500"
      />
      <span className="text-xs text-gray-400 tabular-nums">{formatDuration(duration)}</span>
      {volume === 0 ? <VolumeX className="h-4 w-4 text-gray-400" /> : <Volume2 className="h-4 w-4 text-gray-400" />}
      <input
        type="range"
        aria-label="Volume"
        min={0}
        max={1}
        step={0.05}
        value={volume}
        onChange={(e) => setVolume(Number(e.target.value))}
        className="w-24 accent-blue-500"
      />
      <button onClick={close} aria-label="Close player" className="text-gray-400 hover:text-gray-200">
        <X className="h-4 w-4" />
      </button>
    </section>
  );
}
