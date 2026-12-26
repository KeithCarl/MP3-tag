import { memo } from 'react';
import type { MouseEvent } from 'react';
import { Pause, Play } from 'lucide-react';
import type { ColumnId } from '../../store/columnStore';
import { columnText } from '../../store/visibleFiles';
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
  columns: ColumnId[];
  selected: boolean;
  /** Waiting for a change to be saved. */
  saving: boolean;
  playing: boolean;
  onRowClick: (id: string, e: MouseEvent) => void;
  onCheckbox: (id: string, e: MouseEvent) => void;
  onPlay: (file: MP3FileInfo) => void;
}

export const FileRow = memo(function FileRow({ file, columns, selected, saving, playing, onRowClick, onCheckbox, onPlay }: FileRowProps) {
  return (
    <tr
      data-row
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
      {columns.map((id) => {
        if (id === 'id3_version') return <td key={id} className="px-2 py-1 overflow-hidden"><ID3Badge version={file.id3_version} /></td>;
        const text = columnText(file, id);
        return (
          <td key={id} className={`px-2 py-1 text-sm truncate ${id === 'filename' ? 'text-gray-200' : 'text-gray-300'}`} title={text}>
            {text.replaceAll('\n', ' / ')}
          </td>
        );
      })}
      {/* Takes the space that is left */}
      <td />
    </tr>
  );
});
