import { Search, X } from 'lucide-react';
import { useFileStore } from '../../store/fileStore';
import { useEditStore } from '../../store/editStore';
import { ColumnMenu } from './ColumnMenu';
import { getVisibleFiles } from '../../store/visibleFiles';

export function FileFilter({ shown }: { shown: number }) {
  const { files, filter, setFilter } = useFileStore();
  const guard = useEditStore((s) => s.guard);

  const handleChange = (value: string) => {
    const s = useFileStore.getState();
    const visible = new Set(getVisibleFiles(s.files, { ...s, filter: value }).map((f) => f.file_id));
    const hidesSelected = [...s.selectedIds].some((id) => !visible.has(id));
    // Hidden files are deselected, which would drop unsaved changes
    if (hidesSelected) guard(() => setFilter(value));
    else setFilter(value);
  };

  return (
    <div className="flex items-center gap-2 px-3 py-1.5 border-b border-gray-700">
      <Search className="h-4 w-4 text-gray-400 flex-shrink-0" />
      <input
        type="text"
        value={filter}
        onChange={(e) => handleChange(e.target.value)}
        aria-label="Filter files"
        placeholder="Filter by filename, folder, title, artist, album..."
        className="flex-1 min-w-0 bg-transparent text-sm text-gray-100 placeholder-gray-500 focus:outline-none"
      />
      {filter && (
        <button onClick={() => setFilter('')} aria-label="Clear filter" className="text-gray-400 hover:text-gray-200">
          <X className="h-4 w-4" />
        </button>
      )}
      <span className="text-xs text-gray-400 whitespace-nowrap">{filter ? `${shown} of ${files.length}` : files.length} files</span>
      <ColumnMenu />
    </div>
  );
}
