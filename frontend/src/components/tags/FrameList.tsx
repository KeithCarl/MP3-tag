import { useEffect, useMemo, useState } from 'react';
import { Eraser, Undo2 } from 'lucide-react';
import { filesApi } from '../../api/filesApi';
import { describeFrame, frameKeys } from '../../types/frames';
import type { Edits } from '../../types/frames';
import type { FrameInfo, MP3FileInfo } from '../../types/mp3File';
import { TagField } from './TagField';

interface FrameListProps {
  files: MP3FileInfo[];
  /** Changes that are being saved, by file_id. */
  pending: Map<string, Edits | undefined>;
  edits: Edits;
  onEdit: (key: string, value: string | undefined) => void;
}

/** The native frames of the selected files that have no field of their own. */
export function FrameList({ files, pending, edits, onEdit }: FrameListProps) {
  const [full, setFull] = useState<{ of: MP3FileInfo; frames: Record<string, FrameInfo> } | null>(null);

  // The list holds only the start of long texts
  const single = files.length === 1 ? files[0] : null;
  const needsFull = single && Object.values(single.frames).some((f) => f.cut) ? single : null;
  useEffect(() => {
    if (!needsFull) return;
    let cancelled = false;
    filesApi.getInfo(needsFull.file_id, true).then(
      (info) => { if (!cancelled) setFull({ of: needsFull, frames: info.frames }); },
      () => {}, // the text then stays cut, and can't be edited
    );
    return () => { cancelled = true; };
  }, [needsFull]);

  const rows = useMemo(() => {
    const framesOf = (f: MP3FileInfo) => (full?.of === f ? full.frames : f.frames);
    return frameKeys(files).map((key) => {
      const infos = files.map((f) => framesOf(f)[key]);
      const texts = files.map((f, i) => pending.get(f.file_id)?.[key] ?? infos[i]?.text ?? '');
      const cut = infos.some((f) => f?.cut);
      return {
        key,
        text: texts.every((t) => t === texts[0]) && !(cut && files.length > 1) ? texts[0] : null,
        editable: !cut && infos.every((f) => !f || f.kind === 'text'),
        removable: !infos.some((f) => f?.kind === 'picture'),
      };
    });
  }, [files, full, pending]);

  if (rows.length === 0) return null;
  return (
    <details open className="border-t border-gray-700 pt-2">
      <summary className="text-xs font-semibold text-gray-300 cursor-pointer">More tags ({rows.length})</summary>
      <div className="flex flex-col gap-1.5 mt-2">
        {rows.map(({ key, text, editable, removable }) => {
          const { name, code } = describeFrame(key);
          const label = name === code ? code : `${name} (${code})`;
          const edit = edits[key];
          if (editable) {
            return (
              <TagField
                key={key}
                label={label}
                original={text}
                edit={edit}
                onEdit={(v) => onEdit(key, v)}
                multiline={!!text && (text.includes('\n') || text.length > 50)}
              />
            );
          }
          return (
            <div key={key}>
              <div className="flex items-center gap-2 h-4">
                <span className={`text-xs flex-1 truncate ${edit === '' ? 'text-amber-400' : 'text-gray-400'}`} title={key}>{label}</span>
                {removable && edit !== '' && text !== '' && (
                  <button type="button" title="Remove this tag" aria-label={`Remove ${label}`} onClick={() => onEdit(key, '')} className="text-gray-400 hover:text-gray-100">
                    <Eraser className="h-3.5 w-3.5" />
                  </button>
                )}
                {edit === '' && (
                  <button type="button" title="Undo this change" aria-label={`Undo ${label}`} onClick={() => onEdit(key, undefined)} className="text-gray-400 hover:text-gray-100">
                    <Undo2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
              <p className="text-xs text-gray-500 line-clamp-3 break-words">
                {edit === '' ? '<remove>' : (text ?? 'The files differ')}
              </p>
            </div>
          );
        })}
      </div>
    </details>
  );
}
