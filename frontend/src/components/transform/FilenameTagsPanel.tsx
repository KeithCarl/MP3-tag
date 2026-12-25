import { useMemo, useState } from 'react';
import type { TransformAction } from '../../types/transform';
import { NAME_TOKENS } from '../../types/nameTokens';
import { TemplateInput } from '../common/TemplateInput';
import { TransformPanel } from './TransformPanel';

const TOKENS = [...NAME_TOKENS, 'skip'];

export function FilenameTagsPanel() {
  const [pattern, setPattern] = useState('{artist} - {title}');
  const action = useMemo<TransformAction | null>(
    () => (pattern.trim() ? { type: 'filename', pattern } : null),
    [pattern],
  );

  return (
    <TransformPanel title="Tags from filename" action={action}>
      <p className="text-xs text-gray-400">
        Describe how your files are named. For &quot;01 - Abba - Waterloo.mp3&quot;, use {'{track} - {artist} - {title}'}.
        Use {'{skip}'} for a part you don&apos;t need.
      </p>
      <TemplateInput tokens={TOKENS} pattern={pattern} onChange={setPattern} />
    </TransformPanel>
  );
}
