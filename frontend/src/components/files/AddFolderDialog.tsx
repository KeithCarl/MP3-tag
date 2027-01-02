import { useEffect, useRef, useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { ChevronRight, CornerLeftUp, Folder, HardDrive } from 'lucide-react';
import { foldersApi } from '../../api/foldersApi';
import { LoadingSpinner } from '../common/LoadingSpinner';
import type { MusicFolder, ServerFolder } from '../../types/mp3File';

interface AddFolderDialogProps {
  onAdded: (folder: MusicFolder) => void;
  onClose: () => void;
}

/** Looks through the drives of the server for a folder with music. */
export function AddFolderDialog({ onAdded, onClose }: AddFolderDialogProps) {
  const [folder, setFolder] = useState<ServerFolder | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(true);
  // A slow drive can answer after another folder was opened
  const latest = useRef(0);

  const open = (path: string) => {
    const request = ++latest.current;
    return foldersApi.look(path).then(
      (found) => {
        if (request !== latest.current) return;
        setFolder(found);
        setError('');
        setBusy(false);
      },
      (e: Error) => {
        if (request !== latest.current) return;
        setError(e.message);
        setBusy(false);
      },
    );
  };

  useEffect(() => { void open(''); }, []);

  const handleOpen = (path: string) => {
    setBusy(true);
    void open(path);
  };

  const handleAdd = async () => {
    setBusy(true);
    try {
      onAdded(await foldersApi.add(folder!.path));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not add this folder');
      setBusy(false);
    }
  };

  const atStart = !folder?.path;
  const Icon = atStart ? HardDrive : Folder;
  const row = 'w-full flex items-center gap-2 px-3 py-1.5 text-left text-sm text-gray-200 hover:bg-gray-700 disabled:opacity-50';
  return (
    <Dialog.Root open onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/60" />
        <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-full max-w-lg bg-gray-800 rounded-lg p-5 shadow-xl">
          <Dialog.Title className="text-lg font-semibold text-gray-100 mb-1">Add folder or drive</Dialog.Title>
          <Dialog.Description className="text-sm text-gray-400 mb-3">
            These are the drives and folders of the server, not of the computer you use now. Open the folder with your music, then click Add this folder.
          </Dialog.Description>

          <div className="flex items-center gap-2 mb-2 text-sm text-gray-100">
            <span className="flex-1 min-w-0 break-all">{atStart ? 'Drives of the server' : folder.path}</span>
            {busy && <LoadingSpinner />}
          </div>
          <div className="h-72 overflow-y-auto rounded border border-gray-700 bg-gray-900 py-1">
            {!atStart && (
              <button disabled={busy} onClick={() => handleOpen(folder.parent)} className={row}>
                <CornerLeftUp className="h-4 w-4 text-gray-400 flex-shrink-0" /> Back
              </button>
            )}
            {folder?.folders.map((f) => (
              <button key={f.path} disabled={busy} onClick={() => handleOpen(f.path)} className={row}>
                <Icon className="h-4 w-4 text-blue-400 flex-shrink-0" />
                <span className="truncate">{f.name}</span>
                {atStart && <span className="text-xs text-gray-400 truncate">{f.path}</span>}
                <ChevronRight className="h-4 w-4 text-gray-500 ml-auto flex-shrink-0" />
              </button>
            ))}
            {!atStart && folder.folders.length === 0 && (
              <p className="px-3 py-1.5 text-sm text-gray-400">No folders inside this one.</p>
            )}
          </div>
          <p role="alert" className="mt-2 min-h-5 text-sm text-red-400">{error}</p>

          <div className="flex items-center justify-end gap-3 mt-2">
            {!atStart && folder.mp3_count > 0 && (
              <span className="mr-auto text-sm text-gray-400">{folder.mp3_count} mp3s directly in this folder</span>
            )}
            <button onClick={onClose} className="px-4 py-2 rounded bg-gray-700 text-sm text-gray-200 hover:bg-gray-600">Cancel</button>
            <button
              disabled={atStart || busy}
              onClick={() => void handleAdd()}
              className="px-4 py-2 rounded bg-blue-600 hover:bg-blue-700 text-sm text-white font-medium disabled:opacity-50"
            >
              Add this folder
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
