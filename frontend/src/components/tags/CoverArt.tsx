import { useState } from 'react';
import type { DragEvent, ReactNode } from 'react';
import { Download, ImageOff, Images, Search, Trash2, Upload } from 'lucide-react';
import { coversApi } from '../../api/coversApi';
import type { MP3FileInfo } from '../../types/mp3File';
import { ConfirmModal } from '../common/ConfirmModal';
import { CoverSearch } from './CoverSearch';

const MAX_BYTES = 10 * 1024 * 1024;

interface CoverArtProps {
  files: MP3FileInfo[];
  busy: boolean;
  /** Prefilled in the online search. */
  artist: string;
  album: string;
  /** Changes the cover of every selected file. */
  onApply: (change: (fileId: string) => Promise<void>) => void;
  onError: (message: string) => void;
  backup: boolean;
}

export function CoverArt({ files, busy, artist, album, onApply, onError, backup }: CoverArtProps) {
  const [dragging, setDragging] = useState(false);
  const [searching, setSearching] = useState(false);
  const [confirm, setConfirm] = useState<{ text: string; run: () => void } | null>(null);
  const [brokenId, setBrokenId] = useState<string | null>(null);

  const coverId = files[0].cover_id;
  const mixed = files.some((f) => f.cover_id !== coverId);
  const anyCover = files.some((f) => f.cover_id);
  const showPicture = !mixed && coverId && coverId !== brokenId;

  /** Saves at once, so changes to several files are confirmed first. */
  const applyAfterConfirm = (text: string, always: boolean, change: (id: string) => Promise<void>) => {
    if (always || files.length > 1) setConfirm({ text, run: () => onApply(change) });
    else onApply(change);
  };

  const handlePicture = (picture: File | undefined) => {
    if (!picture) return;
    if (!['image/jpeg', 'image/png'].includes(picture.type)) onError('Choose a JPEG or PNG picture.');
    else if (picture.size > MAX_BYTES) onError('The picture is larger than 10 MB.');
    else {
      applyAfterConfirm(`Use "${picture.name}" as the cover of ${files.length} files?`, false, (id) =>
        coversApi.upload(id, picture, backup));
    }
  };

  const handleDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    if (!busy) handlePicture(e.dataTransfer.files[0]);
  };

  const action = (label: string, icon: ReactNode, onClick: () => void) => (
    <button type="button" onClick={onClick} className="flex items-center gap-2 text-xs text-gray-300 hover:text-white disabled:opacity-50">
      {icon} {label}
    </button>
  );

  return (
    <div className="flex gap-3">
      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`w-32 h-32 flex-shrink-0 rounded border flex items-center justify-center overflow-hidden bg-gray-900 ${dragging ? 'border-blue-400 border-2' : 'border-gray-600'}`}
      >
        {showPicture ? (
          <img
            src={coversApi.url(files[0])}
            alt="Cover"
            draggable={false}
            onError={() => setBrokenId(coverId)}
            className="w-full h-full object-contain"
          />
        ) : (
          <div className="text-center text-xs text-gray-500 px-2 flex flex-col items-center gap-1">
            {mixed ? <Images className="h-6 w-6" /> : <ImageOff className="h-6 w-6" />}
            {mixed ? 'Covers differ' : coverId ? "Can't show this cover" : 'No cover. Drop a picture here.'}
          </div>
        )}
      </div>

      <div className="flex flex-col gap-2 justify-center">
        <label className="flex items-center gap-2 text-xs text-gray-300 hover:text-white cursor-pointer focus-within:text-white focus-within:underline">
          <Upload className="h-3.5 w-3.5" /> Choose picture
          <input
            type="file"
            accept="image/jpeg,image/png"
            className="sr-only"
            onChange={(e) => {
              handlePicture(e.target.files?.[0]);
              e.target.value = ''; // so the same file can be chosen again
            }}
          />
        </label>
        {action('Find cover online', <Search className="h-3.5 w-3.5" />, () => setSearching(true))}
        {showPicture && (
          <a href={coversApi.url(files[0], true)} className="flex items-center gap-2 text-xs text-gray-300 hover:text-white">
            <Download className="h-3.5 w-3.5" /> Download
          </a>
        )}
        {anyCover && action('Remove cover', <Trash2 className="h-3.5 w-3.5" />, () =>
          applyAfterConfirm(
            files.length > 1 ? `Remove the cover from ${files.length} files?` : 'Remove the cover from this file?',
            true,
            (id) => coversApi.remove(id, backup),
          ))}
      </div>

      {searching && (
        <CoverSearch
          artist={artist}
          album={album}
          fileCount={files.length}
          onClose={() => setSearching(false)}
          onPick={(releaseId) => {
            setSearching(false);
            onApply((id) => coversApi.saveFromRelease(id, releaseId, backup));
          }}
        />
      )}
      <ConfirmModal
        open={confirm !== null}
        title="Change cover?"
        description={`${confirm?.text ?? ''} ${backup ? 'A backup of each original is kept.' : 'No backup is made.'}`}
        onConfirm={() => { confirm?.run(); setConfirm(null); }}
        onCancel={() => setConfirm(null)}
      />
    </div>
  );
}
