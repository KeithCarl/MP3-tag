import { useFileStore } from '../../store/fileStore';
import { useUIStore } from '../../store/uiStore';
import { useEditStore } from '../../store/editStore';
import { FileEdit, FileInput, Music, Sparkles, Wand2 } from 'lucide-react';

export function SelectionToolbar() {
  const { selectedIds, clearSelection } = useFileStore();
  const { setPanel } = useUIStore();
  const guard = useEditStore((s) => s.guard);
  const count = selectedIds.size;
  if (count === 0) return null;

  return (
    <div className="bg-gray-800 border-t border-gray-700 px-3 py-1.5 flex flex-wrap items-center gap-2">
      <span className="text-sm text-gray-400 mr-2 whitespace-nowrap">{count} selected:</span>
      <button onClick={() => setPanel('rename')} className="flex items-center gap-1 px-3 py-1.5 bg-gray-700 hover:bg-gray-600 rounded text-sm text-gray-200 whitespace-nowrap">
        <FileEdit className="h-4 w-4" /> Rename
      </button>
      <button onClick={() => setPanel('filename-tags')} className="flex items-center gap-1 px-3 py-1.5 bg-gray-700 hover:bg-gray-600 rounded text-sm text-gray-200 whitespace-nowrap">
        <FileInput className="h-4 w-4" /> Tags from filename
      </button>
      <button onClick={() => setPanel('actions')} className="flex items-center gap-1 px-3 py-1.5 bg-gray-700 hover:bg-gray-600 rounded text-sm text-gray-200 whitespace-nowrap">
        <Wand2 className="h-4 w-4" /> Quick actions
      </button>
      <button onClick={() => setPanel('musicbrainz')} className="flex items-center gap-1 px-3 py-1.5 bg-gray-700 hover:bg-gray-600 rounded text-sm text-gray-200 whitespace-nowrap">
        <Music className="h-4 w-4" /> MusicBrainz
      </button>
      <button onClick={() => setPanel('lookup')} className="flex items-center gap-1 px-3 py-1.5 bg-gray-700 hover:bg-gray-600 rounded text-sm text-gray-200 whitespace-nowrap">
        <Sparkles className="h-4 w-4" /> Find tags
      </button>
      <button onClick={() => guard(clearSelection)} className="ml-auto text-xs text-gray-400 underline hover:text-gray-200 whitespace-nowrap">
        Clear selection
      </button>
    </div>
  );
}
