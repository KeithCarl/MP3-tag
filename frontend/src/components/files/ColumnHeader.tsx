import { useRef } from 'react';
import type { PointerEvent } from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react';
import { describeColumn } from '../../store/columnStore';
import type { ColumnId } from '../../store/columnStore';

interface ColumnHeaderProps {
  id: ColumnId;
  width: number;
  sorted: 'asc' | 'desc' | null;
  onSort: (id: ColumnId) => void;
  onResize: (id: ColumnId, width: number) => void;
  onFit: (id: ColumnId) => void;
}

/** Column heading: click to sort, drag its right edge to resize, double-click the edge to fit. */
export function ColumnHeader({ id, width, sorted, onSort, onResize, onFit }: ColumnHeaderProps) {
  const drag = useRef<{ x: number; width: number } | null>(null);
  const { name, code } = describeColumn(id);
  const SortIcon = sorted === 'asc' ? ArrowUp : sorted === 'desc' ? ArrowDown : ArrowUpDown;

  const handleDown = (e: PointerEvent<HTMLSpanElement>) => {
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = { x: e.clientX, width };
  };
  const handleMove = (e: PointerEvent) => {
    if (drag.current) onResize(id, drag.current.width + e.clientX - drag.current.x);
  };
  const handleEnd = () => {
    drag.current = null;
  };

  return (
    <th
      className="relative px-2 py-1.5 text-left text-xs text-gray-400 uppercase cursor-pointer hover:text-gray-200"
      title={code ? `${name} (${id === code ? code : `${code}, ${id}`})` : name}
      onClick={() => onSort(id)}
    >
      <span className="flex items-center gap-1">
        <span className="truncate">{name}</span>
        <SortIcon className={`h-3 w-3 flex-shrink-0 ${sorted ? 'text-blue-400' : ''}`} />
      </span>
      <span
        role="separator"
        aria-orientation="vertical"
        aria-label={`Resize ${name}`}
        title="Drag to resize, double-click to fit"
        onClick={(e) => e.stopPropagation()}
        onDoubleClick={(e) => { e.stopPropagation(); onFit(id); }}
        onPointerDown={handleDown}
        onPointerMove={handleMove}
        onPointerUp={handleEnd}
        onPointerCancel={handleEnd}
        className="absolute right-0 top-0 h-full w-2 cursor-col-resize touch-none border-r border-gray-600 hover:border-r-2 hover:border-blue-400"
      />
    </th>
  );
}
