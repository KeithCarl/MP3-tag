import { useMemo, useState } from 'react';
import * as Tabs from '@radix-ui/react-tabs';
import { useFileStore } from '../../store/fileStore';
import { useSelectionPending } from '../../store/jobStore';
import { useUIStore } from '../../store/uiStore';
import { useRenamePreview } from '../../hooks/useRenamePreview';
import { renameApi } from '../../api/renameApi';
import { filesApi } from '../../api/filesApi';
import { NAME_TOKENS } from '../../types/nameTokens';
import { TemplateInput } from '../common/TemplateInput';
import { RegexRename } from './RegexRename';
import { RenamePreviewTable } from './RenamePreviewTable';
import type { RenameRule } from '../../types/rename';
import { LoadingSpinner } from '../common/LoadingSpinner';
import { X } from 'lucide-react';

export function RenamePanel() {
  const { selectedIds, replaceFiles } = useFileStore();
  const { setPanel, addToast } = useUIStore();
  const fileIds = useMemo(() => [...selectedIds], [selectedIds]);

  const [mode, setMode] = useState<'template' | 'regex'>('template');
  const [templatePattern, setTemplatePattern] = useState('{artist} - {track}. {title}');
  const [regexPattern, setRegexPattern] = useState('');
  const [regexReplacement, setRegexReplacement] = useState('');
  const [applying, setApplying] = useState(false);

  const rule = useMemo<RenameRule>(() => (
    mode === 'template'
      ? { mode, pattern: templatePattern }
      : { mode, pattern: regexPattern, replacement: regexReplacement }
  ), [mode, templatePattern, regexPattern, regexReplacement]);

  // Names are made from the tags, and a file can't be renamed while it waits to be saved
  const busy = useSelectionPending();
  const { preview, loading, error } = useRenamePreview(fileIds, rule, busy);

  const hasProblems = !!preview?.some((p) => p.error);

  const handleApply = async () => {
    if (!preview || hasProblems) return;
    setApplying(true);
    try {
      const results = await renameApi.apply(fileIds, rule);
      const renamed = results.filter((r) => r.success && r.new_file_id);
      const failed = results.filter((r) => !r.success);
      const updated = await Promise.all(
        renamed.map(async (r) => [r.file_id, await filesApi.getInfo(r.new_file_id!)] as const),
      );
      replaceFiles(new Map(updated));
      const summary = `Renamed ${renamed.length} file${renamed.length !== 1 ? 's' : ''}`;
      if (failed.length > 0) {
        addToast(`${summary}, ${failed.length} failed. ${failed[0].old_name}: ${failed[0].error}`, 'error');
      } else {
        addToast(`${summary}!`, 'success');
        setPanel(null);
      }
    } catch (e) {
      addToast(e instanceof Error ? e.message : 'Rename failed', 'error');
    } finally { setApplying(false); }
  };

  return (
    <div className="flex flex-col gap-4 p-4 bg-gray-800 rounded-lg">
      <div className="flex justify-between items-center">
        <h2 className="font-semibold text-gray-100">Rename Files — {fileIds.length} selected</h2>
        <button onClick={() => setPanel(null)}><X className="h-5 w-5 text-gray-400 hover:text-gray-200" /></button>
      </div>
      <Tabs.Root value={mode} onValueChange={(v) => setMode(v as 'template' | 'regex')}>
        <Tabs.List className="flex border-b border-gray-700 mb-3">
          {(['template', 'regex'] as const).map((t) => (
            <Tabs.Trigger key={t} value={t} className="px-4 py-2 text-sm text-gray-400 border-b-2 border-transparent data-[state=active]:border-blue-500 data-[state=active]:text-blue-400 capitalize">
              {t}
            </Tabs.Trigger>
          ))}
        </Tabs.List>
        <Tabs.Content value="template"><TemplateInput tokens={NAME_TOKENS} pattern={templatePattern} onChange={setTemplatePattern} /></Tabs.Content>
        <Tabs.Content value="regex"><RegexRename pattern={regexPattern} replacement={regexReplacement} onPatternChange={setRegexPattern} onReplacementChange={setRegexReplacement} /></Tabs.Content>
      </Tabs.Root>
      {busy && <p className="text-xs text-gray-400">These songs are being saved. The preview is shown when that is done.</p>}
      {loading && <div className="flex justify-center"><LoadingSpinner size="sm" /></div>}
      {preview && <RenamePreviewTable previews={preview} />}
      {error && <p className="text-red-400 text-xs">{error}</p>}
      {hasProblems && <p className="text-red-400 text-xs">⚠ Some files can't be renamed. Change the pattern or your selection first.</p>}
      <div className="flex items-center justify-between">
        <p className="text-xs text-gray-400">Renaming never overwrites another file.</p>
        <button
          disabled={!preview || hasProblems || applying}
          onClick={handleApply}
          className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded text-sm font-medium disabled:opacity-50"
        >
          {applying ? 'Applying...' : 'Apply Rename'}
        </button>
      </div>
    </div>
  );
}
