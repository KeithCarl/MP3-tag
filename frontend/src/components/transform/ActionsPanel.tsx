import { useMemo, useState } from 'react';
import * as Tabs from '@radix-ui/react-tabs';
import type { CaseMode, TextField, TransformAction } from '../../types/transform';
import { TransformPanel } from './TransformPanel';

const TABS = [
  { type: 'case', label: 'Capital letters' },
  { type: 'replace', label: 'Find and replace' },
  { type: 'trim', label: 'Remove extra spaces' },
  { type: 'number', label: 'Number tracks' },
] as const;

const FIELDS: { field: TextField; label: string }[] = [
  { field: 'title', label: 'Title' },
  { field: 'artist', label: 'Artist' },
  { field: 'album_artist', label: 'Album artist' },
  { field: 'album', label: 'Album' },
  { field: 'genre', label: 'Genre' },
  { field: 'composer', label: 'Composer' },
  { field: 'comment', label: 'Comment' },
];

const MODES: { mode: CaseMode; label: string }[] = [
  { mode: 'title', label: 'Every Word' },
  { mode: 'sentence', label: 'First word only' },
  { mode: 'upper', label: 'ALL CAPITALS' },
  { mode: 'lower', label: 'all small' },
];

const inputClass = 'bg-gray-700 text-gray-100 rounded px-3 py-2 text-sm border border-gray-600 focus:outline-none focus:border-blue-500';
const optionClass = 'flex items-center gap-2 text-sm text-gray-300 cursor-pointer';

export function ActionsPanel() {
  const [type, setType] = useState<(typeof TABS)[number]['type']>('case');
  const [fields, setFields] = useState<TextField[]>(['title', 'artist', 'album', 'album_artist']);
  const [mode, setMode] = useState<CaseMode>('title');
  const [find, setFind] = useState('');
  const [replace, setReplace] = useState('');
  const [matchCase, setMatchCase] = useState(false);
  const [start, setStart] = useState('1');
  const [pad, setPad] = useState(true);
  const [total, setTotal] = useState(false);

  const action = useMemo<TransformAction | null>(() => {
    if (type === 'number') return start === '' ? null : { type, start: Number(start), pad, total };
    if (fields.length === 0) return null;
    if (type === 'case') return { type, fields, mode };
    if (type === 'replace') return find ? { type, fields, find, replace, match_case: matchCase } : null;
    return { type, fields };
  }, [type, fields, mode, find, replace, matchCase, start, pad, total]);

  const toggleField = (field: TextField) =>
    setFields((f) => (f.includes(field) ? f.filter((x) => x !== field) : [...f, field]));

  return (
    <TransformPanel title="Quick actions" action={action}>
      <Tabs.Root value={type} onValueChange={(v) => setType(v as typeof type)} className="flex flex-col gap-3">
        <Tabs.List className="flex flex-wrap border-b border-gray-700">
          {TABS.map((t) => (
            <Tabs.Trigger key={t.type} value={t.type} className="px-4 py-2 text-sm text-gray-400 border-b-2 border-transparent data-[state=active]:border-blue-500 data-[state=active]:text-blue-400">
              {t.label}
            </Tabs.Trigger>
          ))}
        </Tabs.List>

        <Tabs.Content value="case" className="flex flex-wrap gap-4">
          {MODES.map((m) => (
            <label key={m.mode} className={optionClass}>
              <input type="radio" checked={mode === m.mode} onChange={() => setMode(m.mode)} className="accent-blue-500" />
              {m.label}
            </label>
          ))}
        </Tabs.Content>

        <Tabs.Content value="replace" className="flex flex-wrap items-center gap-3">
          <input value={find} onChange={(e) => setFind(e.target.value)} placeholder="Find" aria-label="Find" className={inputClass} />
          <input value={replace} onChange={(e) => setReplace(e.target.value)} placeholder="Replace with (empty = delete)" aria-label="Replace with" className={`${inputClass} w-64`} />
          <label className={optionClass}>
            <input type="checkbox" checked={matchCase} onChange={(e) => setMatchCase(e.target.checked)} className="accent-blue-500" />
            Match capital letters
          </label>
        </Tabs.Content>

        <Tabs.Content value="trim" className="text-xs text-gray-400">
          Removes spaces at the start and end, and double spaces in between.
        </Tabs.Content>

        <Tabs.Content value="number" className="flex flex-col gap-3">
          <p className="text-xs text-gray-400">
            Numbers the selected files from top to bottom, as shown in the list. Close this to sort the list differently first.
          </p>
          <div className="flex flex-wrap items-center gap-4">
            <label className={optionClass}>
              Start at
              <input
                value={start}
                inputMode="numeric"
                onChange={(e) => setStart(e.target.value.replace(/\D/g, '').slice(0, 3))}
                className={`${inputClass} w-20`}
              />
            </label>
            <label className={optionClass}>
              <input type="checkbox" checked={pad} onChange={(e) => setPad(e.target.checked)} className="accent-blue-500" />
              Two digits (01)
            </label>
            <label className={optionClass}>
              <input type="checkbox" checked={total} onChange={(e) => setTotal(e.target.checked)} className="accent-blue-500" />
              Add the total (1/12)
            </label>
          </div>
        </Tabs.Content>
      </Tabs.Root>

      {type !== 'number' && (
        <fieldset className="flex flex-wrap gap-x-4 gap-y-2">
          <legend className="text-xs text-gray-400 mb-1">Change these fields:</legend>
          {FIELDS.map(({ field, label }) => (
            <label key={field} className={optionClass}>
              <input type="checkbox" checked={fields.includes(field)} onChange={() => toggleField(field)} className="accent-blue-500" />
              {label}
            </label>
          ))}
        </fieldset>
      )}
    </TransformPanel>
  );
}
