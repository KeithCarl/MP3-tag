import { useState, useCallback } from 'react';
import { ChevronRight, ChevronDown, Folder, FolderOpen, X } from 'lucide-react';
import { filesApi } from '../../api/filesApi';
import { isInside } from '../../utils/paths';
import type { FolderNode, MusicFolder } from '../../types/mp3File';

interface NodeState {
  expanded: boolean;
  children: FolderNode[] | null;
  loadingChildren: boolean;
}

interface FolderTreeProps {
  /** The music folders, or the browsed one. They are listed too, as they can hold songs themselves. */
  roots: (FolderNode | MusicFolder)[];
  /** What is in the first one, if it starts open. */
  folders?: FolderNode[];
  /** Takes an added folder off the list. */
  onRemove: (path: string) => void;
  /** Shows the songs of these folders instead of the current ones. */
  onScan: (paths: string[]) => void;
  /** Folders whose songs are in the list now, which are the ticked ones. */
  loadedPaths: string[];
}

const newState = (): NodeState => ({ expanded: false, children: null, loadingChildren: false });

/** Folders that were never opened. */
const closed = newState();

export function FolderTree({ roots, folders, onScan, onRemove, loadedPaths }: FolderTreeProps) {
  const [nodeStates, setNodeStates] = useState<Record<string, NodeState>>(() => (
    folders ? { [roots[0].path]: { ...newState(), expanded: true, children: folders } } : {}
  ));
  const stateOf = (path: string) => nodeStates[path] ?? closed;

  const toggleExpand = useCallback(async (node: FolderNode) => {
    const state = nodeStates[node.path] ?? closed;
    if (!state.expanded && !state.children && node.has_subdirs) {
      setNodeStates((prev) => ({ ...prev, [node.path]: { ...closed, ...prev[node.path], loadingChildren: true } }));
      try {
        const { nodes: children } = await filesApi.tree(node.path);
        setNodeStates((prev) => ({
          ...prev,
          [node.path]: { ...prev[node.path], expanded: true, children, loadingChildren: false },
        }));
      } catch {
        setNodeStates((prev) => ({ ...prev, [node.path]: { ...prev[node.path], loadingChildren: false } }));
      }
    } else {
      setNodeStates((prev) => ({ ...prev, [node.path]: { ...closed, ...prev[node.path], expanded: !state.expanded } }));
    }
  }, [nodeStates]);

  const openFolder = (node: FolderNode) => {
    onScan([node.path]);
    if (node.has_subdirs && !stateOf(node.path).expanded) void toggleExpand(node);
  };

  // Folders loaded before browsing somewhere else can't be unticked here, so leave them out
  const ticked = loadedPaths.filter((p) => roots.some((root) => p === root.path || isInside(p, root.path)));

  const toggleCheck = (path: string) => {
    if (ticked.includes(path)) onScan(ticked.filter((p) => p !== path));
    // Subfolders are included, so they must not be loaded a second time
    else onScan([...ticked.filter((p) => !isInside(p, path)), path]);
  };

  const renderNode = (node: FolderNode, depth = 0) => {
    const state = stateOf(node.path);
    const folder = depth === 0 && 'available' in node ? (node as MusicFolder) : null;
    const missing = folder?.available === false;
    const included = ticked.some((p) => isInside(node.path, p));
    const checked = included || ticked.includes(node.path);
    return (
      <div key={node.path}>
        <div
          className={`flex items-center gap-1 px-2 rounded ${checked ? 'bg-blue-900/50' : 'hover:bg-gray-700'}`}
          style={{ paddingLeft: `${depth * 16 + 8}px` }}
        >
          <button
            onClick={() => toggleExpand(node)}
            className="p-0.5 text-gray-400 hover:text-gray-200"
            disabled={!node.has_subdirs}
          >
            {node.has_subdirs ? (
              state.expanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />
            ) : (
              <span className="w-4 h-4 inline-block" />
            )}
          </button>
          <input
            type="checkbox"
            checked={checked}
            disabled={included || missing}
            onChange={() => toggleCheck(node.path)}
            aria-label={`Load ${node.name}`}
            title={included ? 'Already included in the folder above' : 'Tick several folders to show their songs together'}
            className="h-3.5 w-3.5 rounded border-gray-500 accent-blue-500"
          />
          <button
            onClick={() => openFolder(node)}
            disabled={missing}
            title={missing ? `${node.path} is not connected to the server now` : `Show the songs in ${node.name}, including its subfolders${folder ? `\n${node.path}` : ''}`}
            className="flex-1 min-w-0 flex items-center gap-1 py-0.5 text-left"
          >
            {state.expanded ? <FolderOpen className="h-4 w-4 text-blue-400 flex-shrink-0" /> : <Folder className="h-4 w-4 text-blue-400 flex-shrink-0" />}
            <span className="text-sm text-gray-200 ml-1 truncate">{node.name}</span>
            {node.mp3_count > 0 && (
              <span className="text-xs text-gray-400 ml-auto whitespace-nowrap">({node.mp3_count} mp3s)</span>
            )}
            {missing && <span className="text-xs text-amber-400 ml-auto whitespace-nowrap">not connected</span>}
            {folder?.available && !folder.writable && (
              <span className="text-xs text-amber-400 ml-auto whitespace-nowrap" title="The app is not allowed to save changes in this folder">read only</span>
            )}
          </button>
          {folder?.removable && (
            <button
              onClick={() => onRemove(node.path)}
              aria-label={`Remove ${node.name} from the list`}
              title="Remove from this list. The folder and its songs are not deleted."
              className="p-0.5 text-gray-500 hover:text-gray-200"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
        {state.expanded && state.children && state.children.map((c) => renderNode(c, depth + 1))}
      </div>
    );
  };

  return (
    <div className="flex flex-col h-full">
      <div className="flex-1 overflow-y-auto">
        {roots.map((n) => renderNode(n))}
      </div>
    </div>
  );
}
