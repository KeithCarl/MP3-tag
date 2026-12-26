import { memo } from 'react';
import type { MouseEvent } from 'react';
import { Pause, Play } from 'lucide-react';
import { formatDuration } from '../../types/duration';
import type { MP3FileInfo } from '../../types/mp3File';

function ID3Badge({ version }: { version: string }) {
  const colors: Record<string, string> = {
    'id3v2.4': 'bg-green-700 text-green-100',
    'id3v2.3': 'bg-blue-700 text-blue-100',
    'id3v1.1': 'bg-amber-700 text-amber-100',
    none: 'bg-gray-600 text-gray-300',
  };
  return (
    <span className={`block w-fit px-1 rounded text-xs font-mono ${colors[version] ?? colors.none}`}>
      {version}
    </span>
  );
}

interface FileRowProps {
  file: MP3FileInfo;
  selected: boolean;
  /** Waiting for a change to be saved. */
  saving: boolean;
  playing: boolean;
  onRowClick: (id: string, e: MouseEvent) => void;
  onCheckbox: (id: string, e: MouseEvent) => void;
  onPlay: (file: MP3FileInfo) => void;
}

export const FileRow = memo(function FileRow({ file, selected, saving, playing, onRowClick, onCheckbox, onPlay }: FileRowProps) {
  return (
    <tr
      className={`border-b border-gray-700 cursor-pointer select-none ${selected ? 'bg-blue-900/40' : 'hover:bg-gray-800'} ${saving ? 'opacity-50' : ''}`}
      title={saving ? 'Being saved' : undefined}
      onClick={(e) => onRowClick(file.file_id, e)}
    >
      <td className="px-2 py-1" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2">
          <input
            type="checkbox"
            aria-label={`Select ${file.filename}`}
            checked={selected}
            onClick={(e) => onCheckbox(file.file_id, e)}
            readOnly
            className="block h-3.5 w-3.5 accent-blue-500"
          />
          <button
            onClick={() => onPlay(file)}
            aria-label={`${playing ? 'Pause' : 'Play'} ${file.filename}`}
            className={playing ? 'text-blue-400' : 'text-gray-400 hover:text-gray-100'}
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
          </button>
        </div>
      </td>
      <td className="px-2 py-1 text-sm text-gray-200 max-w-64 truncate" title={file.filename}>{file.filename}</td>
      <td className="px-2 py-1 text-sm text-gray-300 max-w-48 truncate" title={file.tags.track_number ?? ''}>{file.tags.track_number ?? ''}</td>
      <td className="px-2 py-1 text-sm text-gray-300 max-w-48 truncate" title={file.tags.title ?? ''}>{file.tags.title ?? ''}</td>
      <td className="px-2 py-1 text-sm text-gray-300 max-w-48 truncate" title={file.tags.artist ?? ''}>{file.tags.artist ?? ''}</td>
      <td className="px-2 py-1 text-sm text-gray-300 max-w-48 truncate" title={file.tags.album ?? ''}>{file.tags.album ?? ''}</td>
      <td className="px-2 py-1 text-sm text-gray-300 max-w-48 truncate" title={file.tags.album_artist ?? ''}>{file.tags.album_artist ?? ''}</td>
      <td className="px-2 py-1 text-sm text-gray-300 max-w-48 truncate" title={file.tags.year ?? ''}>{file.tags.year ?? ''}</td>
      <td className="px-2 py-1 text-sm text-gray-300 max-w-48 truncate" title={file.tags.genre ?? ''}>{file.tags.genre ?? ''}</td>
      <td className="px-2 py-1 whitespace-nowrap"><ID3Badge version={file.id3_version} /></td>
      <td className="px-2 py-1 text-sm text-gray-400">{formatDuration(file.duration_seconds)}</td>
      <td className="px-2 py-1 text-sm text-gray-400 max-w-48 truncate" title={file.path}>{file.path}</td>
    </tr>
  );
});
