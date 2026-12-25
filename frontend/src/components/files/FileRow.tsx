import { memo } from 'react';
import type { MouseEvent } from 'react';
import type { MP3FileInfo } from '../../types/mp3File';

function formatDuration(secs: number): string {
  const m = Math.floor(secs / 60);
  const s = Math.floor(secs % 60);
  return `${m}:${s.toString().padStart(2, '0')}`;
}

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
  onRowClick: (id: string, e: MouseEvent) => void;
  onCheckbox: (id: string, e: MouseEvent) => void;
}

export const FileRow = memo(function FileRow({ file, selected, onRowClick, onCheckbox }: FileRowProps) {
  return (
    <tr
      className={`border-b border-gray-700 cursor-pointer select-none ${selected ? 'bg-blue-900/40' : 'hover:bg-gray-800'}`}
      onClick={(e) => onRowClick(file.file_id, e)}
    >
      <td className="px-2 py-1" onClick={(e) => e.stopPropagation()}>
        <input
          type="checkbox"
          aria-label={`Select ${file.filename}`}
          checked={selected}
          onClick={(e) => onCheckbox(file.file_id, e)}
          readOnly
          className="block h-3.5 w-3.5 accent-blue-500"
        />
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
