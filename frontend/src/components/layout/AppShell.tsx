import { useState, useRef } from 'react';
import { FolderPlus } from 'lucide-react';
import { filesApi, scanStream } from '../../api/filesApi';
import { foldersApi } from '../../api/foldersApi';
import { useFileStore } from '../../store/fileStore';
import { useUIStore } from '../../store/uiStore';
import { useEditStore } from '../../store/editStore';
import { useSelectionPending } from '../../store/jobStore';
import { FolderPathInput } from '../files/FolderPathInput';
import { AddFolderDialog } from '../files/AddFolderDialog';
import { FolderTree } from '../files/FolderTree';
import { FileTable } from '../files/FileTable';
import { SelectionToolbar } from '../files/SelectionToolbar';
import { ScanProgressBar } from '../files/ScanProgressBar';
import { PlayerBar } from '../player/PlayerBar';
import { SaveQueue } from '../queue/SaveQueue';
import { ActionsPanel } from '../transform/ActionsPanel';
import { FilenameTagsPanel } from '../transform/FilenameTagsPanel';
import { TagPanel } from '../tags/TagPanel';
import { RenamePanel } from '../rename/RenamePanel';
import { LookupPanel } from '../lookup/LookupPanel';
import { MBSearchPanel } from '../musicbrainz/MBSearchPanel';
import type { FolderNode, MP3FileInfo, MusicFolder } from '../../types/mp3File';
import { isInside } from '../../utils/paths';
import { ConfirmModal } from '../common/ConfirmModal';
import { LoadingSpinner } from '../common/LoadingSpinner';

export function AppShell() {
  const { setFiles, addFiles, selectedIds } = useFileStore();
  const { guard, pendingAction, answerGuard } = useEditStore();
  const { activePanel, addToast } = useUIStore();
  const saving = useSelectionPending();
  const [tree, setTree] = useState<{ roots: (FolderNode | MusicFolder)[]; nodes?: FolderNode[] } | null>(null);
  const [adding, setAdding] = useState(false);
  const [treeLoading, setTreeLoading] = useState(false);
  const [scanLoading, setScanLoading] = useState(false);
  const [loadedPaths, setLoadedPaths] = useState<string[]>([]);
  const [scanCount, setScanCount] = useState(0);
  const abortRef = useRef<AbortController | null>(null);

  const handleBrowse = async (path: string) => {
    setTreeLoading(true);
    setTree(null);
    try {
      const roots = path ? [] : await foldersApi.list();
      // A single folder opens right away
      if (roots.length > 1 || roots[0]?.available === false) setTree({ roots });
      else {
        const { root, nodes } = await filesApi.tree(path);
        setTree({ roots: roots.length ? roots : [root], nodes });
      }
    } catch (e) {
      addToast(e instanceof Error ? e.message : 'Failed to browse folder', 'error');
    } finally {
      setTreeLoading(false);
    }
  };

  const handleAdded = async (folder: MusicFolder) => {
    setAdding(false);
    addToast(`Added ${folder.name}`, 'success');
    if (!folder.writable) addToast(`The app can show ${folder.name}, but is not allowed to save changes in it`, 'error');
    try {
      const roots = await foldersApi.list();
      // The folders that are open stay open
      setTree((old) => ({ ...old, roots }));
    } catch (e) {
      addToast(e instanceof Error ? e.message : 'Failed to show your folders', 'error');
    }
  };

  const handleRemove = async (path: string) => {
    try {
      await foldersApi.remove(path);
    } catch (e) {
      addToast(e instanceof Error ? e.message : 'Failed to remove the folder', 'error');
      return;
    }
    setTree((old) => old && { ...old, roots: old.roots.filter((r) => r.path !== path) });
    addToast('Removed from the list. No files were deleted.', 'success');
    const left = loadedPaths.filter((p) => p !== path && !isInside(p, path));
    if (left.length < loadedPaths.length) void handleScan(left);
  };

  const handleScan = async (paths: string[]) => {
    // Stops loading the folders that were chosen before
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setScanLoading(true);
    setScanCount(0);
    setLoadedPaths(paths);
    setFiles([]);
    if (paths.length === 0) {
      setScanLoading(false);
      return;
    }

    // Songs that are read but not shown yet. Only these are added to the list, as
    // the songs already in it may have been edited or renamed meanwhile.
    let waiting: MP3FileInfo[] = [];
    let showNextAt = 0;
    const showWaiting = () => {
      const start = Date.now();
      showNextAt = Infinity;
      addFiles(waiting);
      waiting = [];
      // Sorting and drawing a long list takes time; leave most of it to the user
      setTimeout(() => {
        showNextAt = Date.now() + Math.max(300, 5 * (Date.now() - start));
      });
    };

    try {
      await scanStream(
        paths,
        (event) => {
          if (controller.signal.aborted) return;
          if (event.type === 'file') {
            waiting.push(event.file);
            setScanCount(event.scanned);
            // Show songs as they come in, but not so often that big scans get slow
            if (Date.now() > showNextAt) showWaiting();
          } else if (event.type === 'done') {
            if (event.skipped > 0) {
              addToast(`${event.skipped} file${event.skipped !== 1 ? 's' : ''} could not be read`, 'error');
            }
          }
        },
        controller.signal,
      );
    } catch (e) {
      if ((e as Error).name !== 'AbortError') {
        addToast(e instanceof Error ? e.message : 'Scan failed', 'error');
      }
    } finally {
      // A newer scan may have replaced this one
      if (abortRef.current === controller) {
        showWaiting();
        setScanLoading(false);
      }
    }
  };

  let emptyMessage = 'Click a folder on the left to load its songs.';
  if (tree === null) emptyMessage = 'Click Browse to see your music folders.';
  else if (scanLoading) emptyMessage = 'Loading songs...';
  else if (loadedPaths.length > 0) emptyMessage = 'No MP3 files in this folder. Other formats, such as FLAC and M4A, are not supported.';

  return (
    <div className="flex flex-col h-screen bg-gray-900 text-gray-100">
      <div className="flex flex-1 min-h-0">
        {/* Sidebar */}
        <aside className="w-72 bg-gray-800 border-r border-gray-700 flex flex-col p-3 gap-3 flex-shrink-0">
          <div>
            <h1 className="text-lg font-bold text-blue-400 mb-3">MP3 Tag Editor</h1>
            <FolderPathInput onSubmit={handleBrowse} isLoading={treeLoading} />
            <button
              onClick={() => setAdding(true)}
              className="mt-2 flex items-center gap-1.5 text-sm text-blue-400 hover:text-blue-300"
            >
              <FolderPlus className="h-4 w-4" /> Add folder or drive
            </button>
          </div>
          {treeLoading && (
            <div className="flex justify-center py-4">
              <LoadingSpinner />
            </div>
          )}
          {tree !== null && (
            <div className="flex-1 overflow-hidden flex flex-col min-h-0">
              <p className="text-xs text-gray-400 mb-2">Click a folder to show its songs, or tick several.</p>
              <div className="flex-1 overflow-y-auto">
                <FolderTree
                  roots={tree.roots}
                  folders={tree.nodes}
                  onScan={(paths) => guard(() => void handleScan(paths))}
                  onRemove={(path) => guard(() => void handleRemove(path))}
                  loadedPaths={loadedPaths}
                />
              </div>
              {scanLoading && (
                <div className="mt-3 pt-3 border-t border-gray-700">
                  <ScanProgressBar scanned={scanCount} />
                </div>
              )}
            </div>
          )}
          <SaveQueue />
        </aside>

        {/* Main content */}
        <main className="flex-1 min-w-0 flex flex-col overflow-hidden">
          {activePanel && selectedIds.size > 0 && (
            <div className="p-3 border-b border-gray-700 overflow-y-auto max-h-[60vh]">
              {activePanel === 'rename' && <RenamePanel />}
              {activePanel === 'filename-tags' && <FilenameTagsPanel />}
              {activePanel === 'actions' && <ActionsPanel />}
              {activePanel === 'lookup' && <LookupPanel key={[...selectedIds].join()} />}
              {/* The key resets the search, so a match is never applied to a newly selected file */}
              {activePanel === 'musicbrainz' && (
                <fieldset disabled={saving}><MBSearchPanel key={[...selectedIds].join()} /></fieldset>
              )}
            </div>
          )}
          <div className="flex-1 overflow-hidden flex flex-col">
            <FileTable emptyMessage={emptyMessage} />
          </div>
          <SelectionToolbar />
        </main>
        <TagPanel />
      </div>
      <PlayerBar />
      {adding && <AddFolderDialog onAdded={(folder) => void handleAdded(folder)} onClose={() => setAdding(false)} />}
      <ConfirmModal
        open={pendingAction !== null}
        title="Discard unsaved changes?"
        description="You have tag changes or found tags that are not saved yet."
        confirmLabel="Discard"
        danger
        onConfirm={() => answerGuard(true)}
        onCancel={() => answerGuard(false)}
      />
    </div>
  );
}
