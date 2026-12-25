import { useState, useEffect } from 'react';

interface Outcome<I, R> {
  input: I;
  preview: R | null;
  error: string | null;
}

/**
 * Loads a preview shortly after the input stops changing.
 * `input` must be memoized and `load` stable: a new reference triggers a new preview.
 */
export function useDebouncedPreview<I, R>(input: I | null, load: (input: I) => Promise<R>, debounceMs = 400) {
  const [outcome, setOutcome] = useState<Outcome<I, R> | null>(null);

  useEffect(() => {
    if (input === null) return;
    let cancelled = false;
    const timer = setTimeout(async () => {
      let preview: R | null = null;
      let error: string | null = null;
      try {
        preview = await load(input);
      } catch (e) {
        error = e instanceof Error ? e.message : 'Preview failed';
      }
      if (!cancelled) setOutcome({ input, preview, error });
    }, debounceMs);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [input, load, debounceMs]);

  // Never show a preview that belongs to an earlier input
  const current = input !== null && outcome?.input === input ? outcome : null;
  return { preview: current?.preview ?? null, loading: input !== null && !current, error: current?.error ?? null };
}
