import { usePlayerStore } from '../../store/playerStore';
import { useUIStore } from '../../store/uiStore';

export function ToastProvider() {
  const { toasts, removeToast } = useUIStore();
  const playerOpen = usePlayerStore((s) => s.file !== null);
  return (
    <div className={`fixed ${playerOpen ? 'bottom-28' : 'bottom-16'} right-84 flex flex-col gap-2 z-50`}>
      {toasts.map((t) => (
        <div
          key={t.id}
          onClick={() => removeToast(t.id)}
          className={`px-4 py-3 rounded shadow-lg text-white cursor-pointer text-sm max-w-sm
            ${t.type === 'success' ? 'bg-green-600' : t.type === 'error' ? 'bg-red-600' : 'bg-gray-700'}`}
        >
          {t.message}
        </div>
      ))}
    </div>
  );
}
