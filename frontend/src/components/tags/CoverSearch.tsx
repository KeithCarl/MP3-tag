import { useState } from 'react';
import type { FormEvent } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { X } from 'lucide-react';
import { coversApi } from '../../api/coversApi';
import type { CoverCandidate } from '../../api/coversApi';
import { LoadingSpinner } from '../common/LoadingSpinner';

interface CoverSearchProps {
  artist: string;
  album: string;
  fileCount: number;
  onPick: (releaseId: string) => void;
  onClose: () => void;
}

const inputClass = 'flex-1 min-w-0 bg-gray-700 text-gray-100 rounded px-3 py-2 text-sm border border-gray-600 focus:outline-none focus:border-blue-500';

export function CoverSearch({ artist: initialArtist, album: initialAlbum, fileCount, onPick, onClose }: CoverSearchProps) {
  const [artist, setArtist] = useState(initialArtist);
  const [album, setAlbum] = useState(initialAlbum);
  const [results, setResults] = useState<CoverCandidate[] | null>(null);
  const [missing, setMissing] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSearch = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setResults(null);
    setMissing(new Set());
    try {
      setResults(await coversApi.search(album.trim(), artist.trim()));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Search failed');
    } finally {
      setLoading(false);
    }
  };

  // Many albums have no picture in the archive; those fail to load and are left out
  const withCover = results?.filter((r) => !missing.has(r.release_id));

  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/60" />
        <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-full max-w-2xl max-h-[85vh] flex flex-col gap-4 bg-gray-800 rounded-lg p-6 shadow-xl">
          <div className="flex justify-between items-center">
            <Dialog.Title className="text-lg font-semibold text-gray-100">Find cover online</Dialog.Title>
            <Dialog.Close aria-label="Close" className="text-gray-400 hover:text-gray-200"><X className="h-5 w-5" /></Dialog.Close>
          </div>
          <Dialog.Description className="text-sm text-gray-400">
            Click a cover to save it to {fileCount === 1 ? 'the selected file' : `all ${fileCount} selected files`}.
          </Dialog.Description>
          <form onSubmit={handleSearch} className="flex gap-2">
            <input value={artist} onChange={(e) => setArtist(e.target.value)} placeholder="Artist" aria-label="Search artist" className={inputClass} />
            <input value={album} onChange={(e) => setAlbum(e.target.value)} placeholder="Album" aria-label="Search album" className={inputClass} />
            <button disabled={loading || !album.trim()} className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded text-sm font-medium disabled:opacity-50">
              Search
            </button>
          </form>
          {loading && <div className="flex justify-center"><LoadingSpinner /></div>}
          {error && <p className="text-red-400 text-sm">{error}</p>}
          {withCover?.length === 0 && (
            <p className="text-gray-400 text-sm text-center">No covers found. Try a shorter album name, or leave the artist empty.</p>
          )}
          {withCover && withCover.length > 0 && (
            <div className="grid grid-cols-4 gap-3 overflow-y-auto">
              {withCover.map((r) => (
                <button key={r.release_id} onClick={() => onPick(r.release_id)} title={`${r.title} — ${r.artist}`} className="text-left rounded p-2 bg-gray-700 hover:bg-gray-600">
                  <img
                    src={r.thumbnail_url}
                    alt={`Cover of ${r.title}`}
                    onError={() => setMissing((m) => new Set(m).add(r.release_id))}
                    className="w-full aspect-square object-contain bg-gray-900 rounded mb-1"
                  />
                  <p className="text-xs text-gray-100 truncate">{r.title}</p>
                  <p className="text-xs text-gray-400 truncate">{r.artist}</p>
                  <p className="text-xs text-gray-500">{[r.year, r.country].filter(Boolean).join(' · ')}</p>
                </button>
              ))}
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
