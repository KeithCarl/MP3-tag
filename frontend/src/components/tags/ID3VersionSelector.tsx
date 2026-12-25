import { AlertTriangle } from 'lucide-react';
import type { ID3VersionOption } from '../../api/tagsApi';

interface ID3VersionSelectorProps {
  value: ID3VersionOption;
  onChange: (v: ID3VersionOption) => void;
}

export function ID3VersionSelector({ value, onChange }: ID3VersionSelectorProps) {
  const options: { label: string; value: ID3VersionOption }[] = [
    { label: 'ID3v2.4', value: 'id3v2.4' },
    { label: 'ID3v2.3', value: 'id3v2.3' },
    { label: 'ID3v1.1 + v2.3', value: 'id3v1.1' },
  ];
  return (
    <div>
      <label className="text-xs text-gray-400 mb-1 block">Save as ID3 version:</label>
      <div className="flex flex-wrap gap-x-3 gap-y-1">
        {options.map((o) => (
          <label key={o.value} className="flex items-center gap-1.5 cursor-pointer text-sm text-gray-200">
            <input type="radio" value={o.value} checked={value === o.value} onChange={() => onChange(o.value)} className="accent-blue-500" />
            {o.label}
          </label>
        ))}
      </div>
      {value === 'id3v1.1' && (
        <div className="mt-2 flex items-center gap-2 text-amber-400 text-xs bg-amber-900/20 rounded px-3 py-2">
          <AlertTriangle className="h-4 w-4 flex-shrink-0" />
          Adds an ID3v1.1 tag for very old players, next to a full ID3v2.3 tag. The v1.1 copy is cut to 30 characters.
        </div>
      )}
    </div>
  );
}
