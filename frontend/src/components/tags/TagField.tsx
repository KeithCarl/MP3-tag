import { Eraser, Undo2 } from 'lucide-react';

interface TagFieldProps {
  label: string;
  /** Current value; null when the selected files have different values. */
  original: string | null;
  /** Unsaved value; undefined when unchanged, '' to remove the tag. */
  edit: string | undefined;
  onEdit: (v: string | undefined) => void;
  multiline?: boolean;
}

export function TagField({ label, original, edit, onEdit, multiline }: TagFieldProps) {
  const changed = edit !== undefined;
  const mixed = original === null;

  const handleChange = (v: string) => {
    // Emptying a <keep> field goes back to <keep>. Removing a tag from files with
    // different values must be a deliberate choice, made with the eraser button.
    if (v === (original ?? '')) onEdit(undefined);
    else onEdit(v);
  };

  const input = {
    'aria-label': label,
    value: edit ?? original ?? '',
    placeholder: edit === '' ? '<remove>' : mixed ? '<keep>' : '',
    className: `w-full bg-gray-700 text-gray-100 rounded px-2 py-1.5 text-sm border focus:outline-none focus:border-blue-500 ${changed ? 'border-amber-500' : 'border-gray-600'}`,
  };
  const button = 'text-gray-400 hover:text-gray-100';

  return (
    <div>
      <div className="flex items-center gap-2 mb-0.5 h-4">
        <span className={`text-xs flex-1 ${changed ? 'text-amber-400' : 'text-gray-400'}`}>{label}</span>
        {changed && (
          <button type="button" className={button} title="Undo this change" aria-label={`Undo ${label}`} onClick={() => onEdit(undefined)}>
            <Undo2 className="h-3.5 w-3.5" />
          </button>
        )}
        {edit !== '' && (mixed || original !== '') && (
          <button type="button" className={button} title="Remove this tag" aria-label={`Remove ${label}`} onClick={() => onEdit('')}>
            <Eraser className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
      {multiline
        ? <textarea rows={4} {...input} onChange={(e) => handleChange(e.target.value)} />
        : <input type="text" {...input} onChange={(e) => handleChange(e.target.value)} />}
    </div>
  );
}
