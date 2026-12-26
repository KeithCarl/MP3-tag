import { useEffect, useRef, useState } from 'react';

const DEFAULT_ROW_HEIGHT = 26;
/** Rows drawn above and below the screen, so scrolling shows no gaps. */
const EXTRA = 20;
/** The window moves in steps, so not every scroll event redraws the rows. */
const STEP = 10;

/**
 * Works out which rows of a long table are on screen, as drawing thousands of rows is slow.
 * All rows must have the same height. Put `scrollRef` on the element that scrolls.
 */
export function useRowWindow(count: number) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ first: 0, visible: 60, rowHeight: DEFAULT_ROW_HEIGHT });
  const empty = count === 0;

  useEffect(() => {
    const element = scrollRef.current;
    if (!element) return;
    const update = () => {
      const row = element.querySelector('tr[data-row]');
      const rowHeight = row?.getBoundingClientRect().height || DEFAULT_ROW_HEIGHT;
      const first = Math.floor(element.scrollTop / rowHeight / STEP) * STEP;
      const visible = Math.ceil(element.clientHeight / rowHeight) + STEP;
      setView((v) => (v.first === first && v.visible === visible && v.rowHeight === rowHeight ? v : { first, visible, rowHeight }));
    };
    update();
    element.addEventListener('scroll', update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => {
      element.removeEventListener('scroll', update);
      observer.disconnect();
    };
  }, [empty]);

  // The list may have become shorter since the last scroll
  const first = Math.min(view.first, Math.max(0, count - view.visible));
  const start = Math.max(0, first - EXTRA);
  const end = Math.min(count, first + view.visible + EXTRA);
  return { scrollRef, start, end, before: start * view.rowHeight, after: (count - end) * view.rowHeight };
}
