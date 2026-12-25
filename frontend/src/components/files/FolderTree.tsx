import { useState, useCallback } from 'react';
import { ChevronRight, ChevronDown, Folder, FolderOpen, AlertTriangle } from 'lucide-react';
import { filesApi } from '../../api/filesApi';
import type { FolderNode } from '../../types/mp3File';

interface NodeState {
  checked: boolean;
  expanded: boolean;
  children: FolderNode[] | null;
  loadingChildren: boolean;
}

interface FolderTreeProps {
  /** The browsed folder. It is listed too, as it can hold songs itself. */
  root: FolderNode;
  folders: FolderNode[];
  onScan: (paths: string[]) => void;
  isScanning?: boolean;
  /** Folders whose songs are in the list now. */
  loadedPaths: string[];
}

const newState = (): NodeState => ({ checked: false, expanded: false, children: null, loadingChildren: false });

export function FolderTree({ root, folders, onScan, isScanning, loadedPaths }: FolderTreeProps) {
  const rootNodes = [root];
  const [nodeStates, setNodeStates] = useState<Record<string, NodeState>>(() => ({
    ...Object.fromEntries(folders.map((n) => [n.path, newState()])),
    [root.path]: { ...newState(), expanded: true, children: folders },
  }));

  const totalSelected = Object.entries(nodeStates)
    .filter(([, s]) => s.checked)
    .reduce((sum, [path]) => {
      const node = findNode(rootNodes, nodeStates, path);
      return sum + (node?.mp3_count ?? 0);
    }, 0);

  function findNode(nodes: FolderNode[], states: Record<string, NodeState>, path: string): FolderNode | null {
    for (const n of nodes) {
      if (n.path === path) return n;
      const children = states[n.path]?.children;
      if (children) {
        const found = findNode(children, states, path);
        if (found) return found;
      }
    }
    return null;
  }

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

  const toggleCheck = useCallback((path: string) => {
    setNodeStates((prev) => ({ ...prev, [path]: { ...prev[path], checked: !prev[path]?.checked } }));
  }, []);

  const checkedPaths = Object.keys(nodeStates).filter((p) => nodeStates[p].checked);
  // Scanning includes subfolders, so skip folders inside another checked folder
  const selectedPaths = checkedPaths.filter(
    (p) => !checkedPaths.some((parent) => parent !== p && p.startsWith(parent.replace(/\/?$/, '/'))),
  );

  const renderNode = (node: FolderNode, depth = 0) => {
    const state = nodeStates[node.path];
    if (!state) return null;
    return (
      <div key={node.path}>
        <div
          className={`flex items-center gap-1 px-2 rounded ${loadedPaths.includes(node.path) ? 'bg-blue-900/50' : 'hover:bg-gray-700'}`}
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
            checked={state.checked}
            onChange={() => toggleCheck(node.path)}
            aria-label={`Scan ${node.name}`}
            title="Tick several folders to load them together"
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
      <div className="border-t border-gray-700 pt-3 mt-2">
        {totalSelected > 5000 && (
          <div className="flex items-center gap-2 text-amber-400 text-xs mb-2">
            <AlertTriangle className="h-4 w-4" />
            <span>~{totalSelected.toLocaleString()} files selected — scan may be slow</span>
          </div>
        )}
        <button
          disabled={selectedPaths.length === 0 || isScanning}
          onClick={() => onScan(selectedPaths)}
          className="w-full py-1.5 bg-blue-600 text-white rounded text-sm font-medium hover:bg-blue-700 disabled:opacity-50"
        >
          {isScanning ? 'Scanning...' : `Scan Selected (${selectedPaths.length} folder${selectedPaths.length !== 1 ? 's' : ''})`}
        </button>
      </div>
    </div>
  );
}
