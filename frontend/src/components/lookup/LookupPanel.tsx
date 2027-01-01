import { useEffect, useMemo, useRef, useState } from 'react';
import { X } from 'lucide-react';
import { coversApi } from '../../api/coversApi';
import { lookupApi } from '../../api/lookupApi';
import type { LookupKind, LookupResult } from '../../api/lookupApi';
import { tagsApi } from '../../api/tagsApi';
import { useEditStore } from '../../store/editStore';
import { useFileStore, useVisibleFiles } from '../../store/fileStore';
import { useJobStore, useSelectionPending } from '../../store/jobStore';
import { useUIStore } from '../../store/uiStore';
import type { Edits } from '../../types/frames';
import type { MP3FileInfo } from '../../types/mp3File';

/** `tag` is where the value is saved; the cover is not a text and is saved on its own. */
const KINDS: { kind: LookupKind; label: string; tag?: string; source: string }[] = [
  { kind: 'bpm', label: 'BPM', tag: 'TBPM', source: 'your server listens to the song' },
  { kind: 'genre', label: 'Genre', tag: 'genre', source: 'from MusicBrainz, Deezer or Apple' },
  { kind: 'year', label: 'Year', tag: 'year', source: 'when the song first came out, from MusicBrainz or Apple' },
  { kind: 'album', label: 'Album', tag: 'album', source: 'the original one, from MusicBrainz or Deezer, else the folder name' },
  { kind: 'album_artist', label: 'Album artist', tag: 'album_artist', source: 'from MusicBrainz or Deezer, else the artist' },
  { kind: 'lyrics', label: 'Lyrics', tag: 'lyrics', source: 'from LRCLIB' },
  { kind: 'cover', label: 'Cover', source: 'of the album, from Cover Art Archive, Deezer or Apple' },
];

/** After this many failures in a row, the website or the library is not working. */
const GIVE_UP_AFTER = 3;

interface Found extends LookupResult {
  use: boolean;
}

function currentValue(file: MP3FileInfo, kind: LookupKind): string {
  if (kind === 'cover') return file.cover_id ?? '';
  const value = (kind === 'bpm' ? file.frames.TBPM?.text : file.tags[kind]) ?? '';
  // Some programs write 0 for "unknown"
  return Number(value) === 0 ? '' : value;
}

/** A full date, such as 1974-03-04, already says the year. */
const isSame = (kind: LookupKind, current: string, value: string) =>
  current === value || (kind === 'year' && current.startsWith(`${value}-`));

const rowKey = (fileId: string, kind: LookupKind) => `${fileId}:${kind}`;

/** Finds BPM, genre, year, album, album artist, lyrics and cover for the selected songs. The user checks them before they are saved. */
export function LookupPanel() {
  const selectedIds = useFileStore((s) => s.selectedIds);
  const visible = useVisibleFiles();
  const { backup, setBackup, setHasFoundTags } = useEditStore();
  const setPanel = useUIStore((s) => s.setPanel);
  const addJob = useJobStore((s) => s.add);
  const saving = useSelectionPending();

  const [kinds, setKinds] = useState<LookupKind[]>(KINDS.map((k) => k.kind));
  const [replace, setReplace] = useState(false);
  const [found, setFound] = useState<Map<string, Found>>(new Map());
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [message, setMessage] = useState('');
  const abortRef = useRef<AbortController | null>(null);
  const searching = progress !== null;

  // Closing the panel or selecting other songs stops the search
  useEffect(() => () => abortRef.current?.abort(), []);

  const files = useMemo(() => visible.filter((f) => selectedIds.has(f.file_id)), [visible, selectedIds]);
  const wanted = (kind: LookupKind) => files.filter((f) => replace || !currentValue(f, kind));

  const handleFind = () => {
    const plan = KINDS.filter((k) => kinds.includes(k.kind)).map((k) => ({ ...k, files: wanted(k.kind) }));
    const nothing = plan.every((p) => p.files.length === 0);
    setFound(new Map());
    setProblems([]);
    setMessage(nothing ? 'These songs already have all of these tags.' : '');
    if (!nothing) void runSearch(plan);
  };

  /** Searches only what failed; the other results stay. */
  const handleRetry = () => {
    setProblems([]);
    void runSearch(KINDS.map((k) => ({
      ...k,
      files: files.filter((f) => found.get(rowKey(f.file_id, k.kind))?.retry),
    })));
  };

  const runSearch = async (plan: (typeof KINDS[number] & { files: MP3FileInfo[] })[]) => {
    const total = plan.reduce((sum, p) => sum + p.files.length, 0);

    const controller = new AbortController();
    abortRef.current = controller;
    const { signal } = controller;
    setProgress({ done: 0, total });

    // The searches don't wait for each other, but each gets one song at a time
    const search = async ({ kind, label, files: songs }: (typeof plan)[number]) => {
      let failures = 0;
      for (const [i, file] of songs.entries()) {
        let result: Found;
        try {
          const answer = await lookupApi.find(kind, file.file_id, i === 0, signal);
          failures = 0;
          result = { ...answer, use: answer.value !== null && !isSame(kind, currentValue(file, kind), answer.value) };
        } catch (e) {
          result = { value: null, note: e instanceof Error ? e.message : 'Failed', retry: true, use: false };
          failures += 1;
        }
        if (signal.aborted) return;
        const left = songs.length - i - 1;
        const giveUp = failures === GIVE_UP_AFTER && left > 0;
        const skipped = giveUp ? songs.slice(i + 1) : [];
        setFound((old) => {
          const next = new Map(old).set(rowKey(file.file_id, kind), result);
          for (const f of skipped) next.set(rowKey(f.file_id, kind), { value: null, note: 'Not searched', retry: true, use: false });
          return next;
        });
        if (giveUp) setProblems((old) => [...old, `${label}: stopped after ${GIVE_UP_AFTER} errors in a row, ${left} not searched. ${result.note}`]);
        setProgress((p) => p && { ...p, done: p.done + 1 + (giveUp ? left : 0) });
        if (giveUp) return;
      }
    };
    await Promise.all(plan.map(search));
    if (!signal.aborted) setProgress(null);
  };

  const handleStop = () => {
    abortRef.current?.abort();
    setProgress(null);
  };

  const rows = files.flatMap((file) =>
    KINDS.flatMap((k) => {
      const result = found.get(rowKey(file.file_id, k.kind));
      return result ? [{ ...k, file, result, key: rowKey(file.file_id, k.kind) }] : [];
    }),
  );
  const chosen = rows.filter((r) => r.result.use);
  const failed = rows.filter((r) => r.result.retry);
  const usable = rows.filter((r) => r.result.value !== null);

  // Selecting other songs asks first, as a long search would be lost
  const unsaved = searching || chosen.length > 0;
  useEffect(() => {
    setHasFoundTags(unsaved);
    return () => setHasFoundTags(false);
  }, [unsaved, setHasFoundTags]);

  const setUse = (keys: string[], use: boolean) =>
    setFound((old) => {
      const next = new Map(old);
      for (const key of keys) next.set(key, { ...next.get(key)!, use });
      return next;
    });

  const handleSave = () => {
    const changes = new Map<string, { tags: Edits; cover?: string }>();
    for (const { file, tag, result } of chosen) {
      const change = changes.get(file.file_id) ?? { tags: {} };
      if (tag) change.tags[tag] = result.value!;
      else change.cover = result.value!;
      changes.set(file.file_id, change);
    }
    addJob({
      label: 'Save found tags',
      files: files.filter((f) => changes.has(f.file_id)),
      summary: (n) => `Saved found tags in ${n} file${n !== 1 ? 's' : ''}`,
      work: async (id) => {
        const { tags, cover } = changes.get(id)!;
        if (Object.keys(tags).length > 0) {
          const [result] = await tagsApi.batchWrite({ file_ids: [id], tags, backup });
          if (!result.success) throw new Error(`${result.filename}: ${result.error}`);
        }
        if (cover) await coversApi.saveFromAddress(id, cover, backup);
      },
    });
    setPanel(null);
  };

  const blue = 'px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded text-sm font-medium disabled:opacity-50';
  return (
    <section aria-label="Find tags" className="flex flex-col gap-3 p-4 bg-gray-800 rounded-lg">
      <div className="flex justify-between items-center">
        <h2 className="font-semibold text-gray-100">Find tags — {files.length} selected</h2>
        <button onClick={() => setPanel(null)} aria-label="Close"><X className="h-5 w-5 text-gray-400 hover:text-gray-200" /></button>
      </div>

      <fieldset disabled={searching || saving} className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-gray-300">
        {KINDS.map(({ kind, label, source }) => (
          <label key={kind} className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={kinds.includes(kind)}
              onChange={(e) => setKinds(e.target.checked ? [...kinds, kind] : kinds.filter((k) => k !== kind))}
              className="accent-blue-500"
            />
            <span>{label} <span className="text-xs text-gray-400">({source})</span></span>
          </label>
        ))}
        <label className="flex items-center gap-2 cursor-pointer">
          <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} className="accent-blue-500" />
          Replace existing
        </label>
        <button type="button" onClick={handleFind} disabled={kinds.length === 0} className={blue}>Find</button>
      </fieldset>

      {saving && <p className="text-xs text-gray-400">These songs are being saved. You can search when that is done.</p>}
      {progress && (
        <div className="flex items-center gap-3">
          <progress value={progress.done} max={progress.total} aria-label="Searching" className="flex-1 h-2 accent-blue-500" />
          <span className="text-xs text-gray-400">{progress.done} of {progress.total}</span>
          <button onClick={handleStop} className="px-3 py-1 bg-gray-600 hover:bg-gray-500 text-gray-100 rounded text-sm">Stop</button>
        </div>
      )}
      {message && <p className="text-sm text-gray-300">{message}</p>}
      {problems.map((p) => <p key={p} role="alert" className="text-sm text-amber-400">{p}</p>)}

      {rows.length > 0 && (
        <>
          <div className="overflow-auto max-h-[36vh] border border-gray-700 rounded">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-gray-700 text-gray-300 text-left">
                <tr>
                  <th className="px-2 py-1.5 w-8">
                    <input
                      type="checkbox"
                      aria-label="Use all"
                      disabled={usable.length === 0}
                      checked={usable.length > 0 && usable.every((r) => r.result.use)}
                      onChange={(e) => setUse(usable.map((r) => r.key), e.target.checked)}
                      className="accent-blue-500"
                    />
                  </th>
                  <th className="px-2 py-1.5">Song</th>
                  <th className="px-2 py-1.5">Tag</th>
                  <th className="px-2 py-1.5">Now</th>
                  <th className="px-2 py-1.5">Found</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ key, kind, label, file, result }) => (
                  <tr key={key} className="border-t border-gray-700 align-top text-gray-200">
                    <td className="px-2 py-1">
                      <input
                        type="checkbox"
                        aria-label={`Use ${label} for ${file.filename}`}
                        disabled={result.value === null}
                        checked={result.use}
                        onChange={(e) => setUse([key], e.target.checked)}
                        className="accent-blue-500"
                      />
                    </td>
                    <td className="px-2 py-1 max-w-56 truncate" title={file.filename}>{file.filename}</td>
                    <td className="px-2 py-1">{label}</td>
                    <td className="px-2 py-1 max-w-40 truncate text-gray-400">
                      {kind === 'cover' && file.cover_id ? <Picture src={coversApi.url(file)} alt="Cover now" /> : currentValue(file, kind) || '—'}
                    </td>
                    <td className="px-2 py-1">
                      {result.value !== null && kind === 'lyrics' && <Lyrics text={result.value} />}
                      {result.value !== null && kind === 'cover' && (
                        <a href={result.value} target="_blank" rel="noreferrer" title="Open the large picture">
                          <Picture src={result.thumbnail_url ?? result.value} alt="Found cover" />
                        </a>
                      )}
                      {kind !== 'lyrics' && kind !== 'cover' && result.value}
                      {result.note && (
                        <span className={result.retry ? 'text-amber-400' : 'text-gray-400'}>
                          {result.value !== null ? ` (${result.note})` : result.note}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.some((r) => r.kind === 'bpm' && r.result.value) && (
            <p className="text-xs text-gray-400">BPM is a good guess. It can be half or double the real speed.</p>
          )}
          <div className="flex items-center justify-between gap-4">
            <label className="flex items-center gap-2 text-sm text-gray-300 cursor-pointer">
              <input type="checkbox" checked={backup} onChange={(e) => setBackup(e.target.checked)} className="accent-blue-500" />
              Keep a backup of the original
            </label>
            {failed.length > 0 && (
              <button
                disabled={searching || saving}
                onClick={handleRetry}
                className="ml-auto px-4 py-2 bg-gray-600 hover:bg-gray-500 text-gray-100 rounded text-sm disabled:opacity-50"
              >
                {`Try ${failed.length} again`}
              </button>
            )}
            <button disabled={searching || saving || chosen.length === 0} onClick={handleSave} className={blue}>
              {`Save ${chosen.length} tag${chosen.length !== 1 ? 's' : ''}`}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

function Picture({ src, alt }: { src: string; alt: string }) {
  return <img src={src} alt={alt} loading="lazy" className="inline-block h-16 w-16 object-contain bg-gray-900 rounded" />;
}

/** First line; a click shows all of it. */
function Lyrics({ text }: { text: string }) {
  return (
    <details className="inline-block align-top">
      <summary className="cursor-pointer">{text.split('\n', 1)[0]} … ({text.split('\n').length} lines)</summary>
      <pre className="whitespace-pre-wrap font-sans mt-1 text-gray-300">{text}</pre>
    </details>
  );
}
