import { useMemo, useState } from 'react';
import { Columns3 } from 'lucide-react';
import { FIXED_COLUMNS, describeColumn, useColumnStore } from '../../store/columnStore';
import type { ColumnId } from '../../store/columnStore';
import { useEditStore } from '../../store/editStore';
import { useFileStore } from '../../store/fileStore';
import { frameKeys } from '../../types/frames';

/** Chooses which tags are columns in the song list. Never changes the songs. */
export function ColumnMenu() {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative" onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}>
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="flex items-center gap-1 px-2 py-0.5 rounded text-xs text-gray-200 bg-gray-700 hover:bg-gray-600"
      >
        <Columns3 className="h-3.5 w-3.5" /> Columns
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-20" onClick={() => setOpen(false)} />
          <Menu />
        </>
      )}
    </div>
  );
}

function Menu() {
  const { shown, show, reset } = useColumnStore();
  const { files, filter } = useFileStore();
  const guard = useEditStore((s) => s.guard);
  const available = useMemo(() => {
    const frames = frameKeys(files);
    // Chosen before, but not in the songs that are loaded now
    const missing = shown.filter((id) => !FIXED_COLUMNS.includes(id) && !frames.includes(id));
    return [...FIXED_COLUMNS.filter((id) => id !== 'filename'), ...frames, ...missing];
  }, [files, shown]);

  const change = (action: () => void) => {
    const run = () => {
      action();
      const s = useFileStore.getState();
      // The filter searches the shown columns, so other files may match now
      s.setFilter(s.filter);
      if (!useColumnStore.getState().shown.includes(s.sortField)) s.toggleSort('filename');
    };
    if (filter) guard(run);
    else run();
  };

  const toggle = (id: ColumnId) =>
    change(() => show(shown.includes(id) ? shown.filter((x) => x !== id) : [...shown, id]));

  const button = 'text-xs text-gray-300 underline hover:text-white';
  return (
    <div role="group" aria-label="Choose columns" className="absolute right-0 top-full mt-1 z-30 w-80 bg-gray-800 border border-gray-600 rounded shadow-xl">
      <div className="flex gap-3 px-3 py-2 border-b border-gray-700">
        <button className={button} onClick={() => change(() => show([...shown, ...available]))}>Select all</button>
        <button className={button} onClick={() => change(() => show([]))}>Deselect all</button>
        <button className={`${button} ml-auto`} onClick={() => change(reset)}>Reset</button>
      </div>
      <ul className="max-h-[60vh] overflow-y-auto py-1">
        {available.map((id) => {
          const { name, code } = describeColumn(id);
          return (
            <li key={id}>
              <label className="flex items-center gap-2 px-3 py-0.5 text-sm text-gray-200 hover:bg-gray-700 cursor-pointer" title={id}>
                <input type="checkbox" checked={shown.includes(id)} onChange={() => toggle(id)} className="accent-blue-500" />
                <span className="truncate">{name}</span>
                {code && <span className="ml-auto text-xs font-mono text-gray-400">{code}</span>}
              </label>
            </li>
          );
        })}
      </ul>
      <p className="px-3 py-2 border-t border-gray-700 text-xs text-gray-400">
        Tags found in the loaded songs. This only changes the list, not the songs.
      </p>
    </div>
  );
}
