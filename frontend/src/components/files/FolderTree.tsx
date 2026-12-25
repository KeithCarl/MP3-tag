import { useState, useCallback } from 'react';
import { ChevronRight, ChevronDown, Folder, FolderOpen } from 'lucide-react';
import { filesApi } from '../../api/filesApi';
import type { FolderNode } from '../../types/mp3File';

interface NodeState {
  expanded: boolean;
  children: FolderNode[] | null;
  loadingChildren: boolean;
}

interface FolderTreeProps {
  /** The browsed folder. It is listed too, as it can hold songs itself. */
  root: FolderNode;
  folders: FolderNode[];
  /** Shows the songs of these folders instead of the current ones. */
  onScan: (paths: string[]) => void;
  /** Folders whose songs are in the list now, which are the ticked ones. */
  loadedPaths: string[];
}

const newState = (): NodeState => ({ expanded: false, children: null, loadingChildren: false });

/** Whether a folder is somewhere inside another one. */
const isInside = (path: string, parent: string) =>
  path !== parent && path.startsWith(parent.replace(/\/?$/, '/'));

export function FolderTree({ root, folders, onScan, loadedPaths }: FolderTreeProps) {
  const rootNodes = [root];
  const [nodeStates, setNodeStates] = useState<Record<string, NodeState>>(() => ({
    ...Object.fromEntries(folders.map((n) => [n.path, newState()])),
    [root.path]: { ...newState(), expanded: true, children: folders },
  }));

  const toggleExpand = useCallback(async (node: FolderNode) => {
    const state = nodeStates[node.path];
    if (!state) return;
    if (!state.expanded && !state.children && node.has_subdirs) {
      setNodeStates((prev) => ({ ...prev, [node.path]: { ...prev[node.path], loadingChildren: true } }));
      try {
        const { nodes: children } = await filesApi.tree(node.path);
        const childStates: Record<string, NodeState> = {};
        for (const c of children) {
          childStates[c.path] = newState();
        }
        setNodeStates((prev) => ({
          ...prev,
          ...childStates,
          [node.path]: { ...prev[node.path], expanded: true, children, loadingChildren: false },
        }));
      } catch {
        setNodeStates((prev) => ({ ...prev, [node.path]: { ...prev[node.path], loadingChildren: false } }));
      }
    } else {
      setNodeStates((prev) => ({ ...prev, [node.path]: { ...prev[node.path], expanded: !state.expanded } }));
    }
  }, [nodeStates]);

  const openFolder = (node: FolderNode) => {
    onScan([node.path]);
    if (node.has_subdirs && !nodeStates[node.path]?.expanded) void toggleExpand(node);
  };

  // Folders loaded before browsing somewhere else can't be unticked here, so leave them out
  const ticked = loadedPaths.filter((p) => p === root.path || isInside(p, root.path));

  const toggleCheck = (path: string) => {
    if (ticked.includes(path)) onScan(ticked.filter((p) => p !== path));
    // Subfolders are included, so they must not be loaded a second time
    else onScan([...ticked.filter((p) => !isInside(p, path)), path]);
  };

  const renderNode = (node: FolderNode, depth = 0) => {
    const state = nodeStates[node.path];
    if (!state) return null;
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
            disabled={included}
            onChange={() => toggleCheck(node.path)}
            aria-label={`Load ${node.name}`}
            title={included ? 'Already included in the folder above' : 'Tick several folders to show their songs together'}
            className="h-3.5 w-3.5 rounded border-gray-500 accent-blue-500"
          />
          <button
            onClick={() => openFolder(node)}
            title={`Show the songs in ${node.name}, including its subfolders`}
            className="flex-1 min-w-0 flex items-center gap-1 py-0.5 text-left"
          >
            {state.expanded ? <FolderOpen className="h-4 w-4 text-blue-400 flex-shrink-0" /> : <Folder className="h-4 w-4 text-blue-400 flex-shrink-0" />}
            <span className="text-sm text-gray-200 ml-1 truncate">{node.name}</span>
            {node.mp3_count > 0 && (
              <span className="text-xs text-gray-400 ml-auto whitespace-nowrap">({node.mp3_count} mp3s)</span>
            )}
          </button>
        </div>
        {state.expanded && state.children && state.children.map((c) => renderNode(c, depth + 1))}
      </div>
    );
  };

  return (
    <div className="flex flex-col h-full">
      <div className="flex-1 overflow-y-auto">
        {rootNodes.map((n) => renderNode(n))}
      </div>
    </div>
  );
}
