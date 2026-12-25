import { useMemo, useState } from 'react';
import { useFileStore } from '../../store/fileStore';
import { useEditStore } from '../../store/editStore';
import { useUIStore } from '../../store/uiStore';
import { refreshFiles } from '../../store/refreshFiles';
import { tagsApi } from '../../api/tagsApi';
import { backupApi } from '../../api/backupApi';
import type { MP3FileInfo, TagData } from '../../types/mp3File';
import type { TagDiffResult } from '../../types/musicbrainz';
import { ConfirmModal } from '../common/ConfirmModal';
import { LoadingSpinner } from '../common/LoadingSpinner';
import { CoverArt } from './CoverArt';
import { DryRunDiff } from './DryRunDiff';
import { ID3VersionSelector } from './ID3VersionSelector';
import { TagField } from './TagField';

const CHUNK_SIZE = 20;

const FIELDS: { field: keyof TagData; label: string; half?: boolean; multiline?: boolean }[] = [
  { field: 'title', label: 'Title' },
  { field: 'artist', label: 'Artist' },
  { field: 'album', label: 'Album' },
  { field: 'album_artist', label: 'Album artist' },
  { field: 'track_number', label: 'Track', half: true },
  { field: 'disc_number', label: 'Disc', half: true },
  { field: 'year', label: 'Year', half: true },
  { field: 'genre', label: 'Genre', half: true },
  { field: 'composer', label: 'Composer' },
  { field: 'comment', label: 'Comment' },
  { field: 'lyrics', label: 'Lyrics', multiline: true },
];

/** The value all files share, or null if they differ. */
function commonValue(files: MP3FileInfo[], field: keyof TagData): string | null {
  const first = files[0].tags[field] ?? '';
  return files.every((f) => (f.tags[field] ?? '') === first) ? first : null;
}

const count = (n: number) => `${n} file${n !== 1 ? 's' : ''}`;

export function TagPanel() {
  const { files, selectedIds } = useFileStore();
  const selected = useMemo(() => files.filter((f) => selectedIds.has(f.file_id)), [files, selectedIds]);

  return (
    <aside aria-label="Tags" className="w-80 bg-gray-800 border-l border-gray-700 flex flex-col flex-shrink-0">
      {selected.length === 0
        ? <p className="p-4 text-sm text-gray-500">Select one or more files to edit their tags.</p>
        // The key drops previews that belong to an earlier selection
        : <PanelContent key={[...selectedIds].join()} files={selected} />}
    </aside>
  );
}

function PanelContent({ files }: { files: MP3FileInfo[] }) {
  const { edits, setEdit, clearEdits, version, setVersion, backup, setBackup } = useEditStore();
  const { addToast } = useUIStore();
  const [versionPicked, setVersionPicked] = useState(false);
  const [preview, setPreview] = useState<{ edits: TagData; diffs: TagDiffResult[] } | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [confirmRestore, setConfirmRestore] = useState(false);

  const fileIds = files.map((f) => f.file_id);
  const originals = useMemo(
    () => Object.fromEntries(FIELDS.map(({ field }) => [field, commonValue(files, field)])),
    [files],
  );
  const dirty = Object.keys(edits).length > 0;
  const busy = progress !== null;
  const withBackup = files.filter((f) => f.has_backup);

  const handlePreview = async () => {
    try {
      setPreview({ edits, diffs: await tagsApi.preview({ file_ids: fileIds, tags: edits, version }) });
    } catch (e) {
      addToast(e instanceof Error ? e.message : 'Preview failed', 'error');
    }
  };

  /** Runs a job in small groups, so there is progress to show, then reloads those files. */
  const runInChunks = async (ids: string[], job: (chunk: string[]) => Promise<string[]>, chunkSize = CHUNK_SIZE) => {
    const errors: string[] = [];
    setProgress(0);
    try {
      for (let i = 0; i < ids.length; i += chunkSize) {
        const chunk = ids.slice(i, i + chunkSize);
        try {
          errors.push(...(await job(chunk)));
        } catch (e) {
          const message = e instanceof Error ? e.message : 'Unknown error';
          errors.push(...chunk.map(() => message));
        }
        setProgress(Math.min(i + chunkSize, ids.length) / ids.length);
      }
      await refreshFiles(ids);
    } catch (e) {
      addToast(`Could not reload the files: ${e instanceof Error ? e.message : 'unknown error'}`, 'error');
    } finally {
      setProgress(null);
    }
    return errors;
  };

  const handleSave = async () => {
    const saved = edits;
    const errors = await runInChunks(fileIds, async (chunk) => {
      const results = await tagsApi.batchWrite({ file_ids: chunk, tags: saved, version, backup });
      return results.filter((r) => !r.success).map((r) => `${r.filename}: ${r.error}`);
    });
    if (errors.length > 0) {
      // Keep the edits, so saving can be tried again
      addToast(`Saved ${fileIds.length - errors.length} of ${count(fileIds.length)}. ${errors[0]}`, 'error');
      return;
    }
    if (useEditStore.getState().edits === saved) clearEdits();
    setVersionPicked(false);
    addToast(`Saved ${count(fileIds.length)}!`, 'success');
  };

  const handleCover = async (change: (fileId: string) => Promise<void>) => {
    const errors = await runInChunks(fileIds, async ([id]) => {
      await change(id);
      return [];
    }, 1);
    const ok = `Cover changed in ${count(fileIds.length - errors.length)}`;
    if (errors.length > 0) addToast(`${ok}, ${errors.length} failed. ${errors[0]}`, 'error');
    else addToast(`${ok}!`, 'success');
  };

  const handleRestore = async () => {
    setConfirmRestore(false);
    const errors = await runInChunks(withBackup.map((f) => f.file_id), async (chunk) => {
      const results = await Promise.allSettled(chunk.map((id) => backupApi.restore(id)));
      return results.flatMap((r) => (r.status === 'rejected' ? [String(r.reason?.message ?? r.reason)] : []));
    });
    const ok = `Restored ${count(withBackup.length - errors.length)}`;
    if (errors.length > 0) addToast(`${ok}, ${errors.length} failed. ${errors[0]}`, 'error');
    else addToast(`${ok}!`, 'success');
  };

  return (
    <>
      <div className="px-3 py-2 border-b border-gray-700">
        <h2 className="font-semibold text-sm text-gray-100 truncate" title={files[0].filename}>
          {files.length === 1 ? files[0].filename : `${files.length} files selected`}
        </h2>
        {files.length > 1 && <p className="text-xs text-gray-400">&lt;keep&gt; means the files differ and stay as they are.</p>}
      </div>

      <fieldset disabled={busy} className="flex-1 min-h-0 overflow-y-auto p-3 flex flex-col gap-2.5">
        <CoverArt
          files={files}
          busy={busy}
          backup={backup}
          artist={originals.album_artist || originals.artist || ''}
          album={originals.album ?? ''}
          onApply={handleCover}
          onError={(message) => addToast(message, 'error')}
        />
        <div className="grid grid-cols-2 gap-x-2 gap-y-1.5">
          {FIELDS.map(({ field, label, half, multiline }) => (
            <div key={field} className={half ? '' : 'col-span-2'}>
              <TagField
                label={label}
                multiline={multiline}
                original={originals[field]}
                edit={edits[field] ?? undefined}
                onEdit={(v) => setEdit(field, v)}
              />
            </div>
          ))}
        </div>
        <ID3VersionSelector value={version} onChange={(v) => { setVersion(v); setVersionPicked(true); }} />
        <label className="flex items-center gap-2 text-sm text-gray-300 cursor-pointer">
          <input type="checkbox" checked={backup} onChange={(e) => setBackup(e.target.checked)} className="accent-blue-500" />
          Keep a backup of the original
        </label>
        {withBackup.length > 0 && (
          <button onClick={() => setConfirmRestore(true)} className="self-start text-xs text-gray-400 underline hover:text-gray-200">
            Restore original{withBackup.length > 1 ? `s (${withBackup.length})` : ''}
          </button>
        )}
        {preview?.edits === edits && (
          <div className="shrink-0" ref={(el) => el?.scrollIntoView({ block: 'nearest' })}>
            <DryRunDiff diffs={preview.diffs} />
          </div>
        )}
      </fieldset>

      <div className="px-3 py-2 border-t border-gray-700 flex items-center justify-end gap-2">
        {busy && <><LoadingSpinner size="sm" /><span className="text-xs text-gray-400 mr-auto">{Math.round(progress * 100)}%</span></>}
        {dirty && !busy && <button onClick={clearEdits} className="mr-auto text-xs text-gray-400 underline hover:text-gray-200">Undo all</button>}
        <button onClick={handlePreview} disabled={!dirty || busy} className="px-3 py-1.5 bg-gray-600 hover:bg-gray-500 text-gray-200 rounded text-sm disabled:opacity-50">
          Preview
        </button>
        <button onClick={handleSave} disabled={(!dirty && !versionPicked) || busy} className="px-4 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded text-sm font-medium disabled:opacity-50">
          Save
        </button>
      </div>

      <ConfirmModal
        open={confirmRestore}
        title="Restore original?"
        description={`This puts back ${count(withBackup.length)} as they were before the first edit. All tag and cover changes made since then are lost.`}
        confirmLabel="Restore"
        danger
        onConfirm={handleRestore}
        onCancel={() => setConfirmRestore(false)}
      />
    </>
  );
}
