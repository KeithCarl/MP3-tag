import { create } from 'zustand';
import { audioApi } from '../api/audioApi';
import { filesApi } from '../api/filesApi';
import type { MP3FileInfo } from '../types/mp3File';
import { useUIStore } from './uiStore';

interface PlayerStore {
  /** The song in the player; null when the player is closed. */
  file: MP3FileInfo | null;
  playing: boolean;
  time: number;
  duration: number;
  volume: number;
  /** Plays a song, or pauses and resumes it if it is already in the player. */
  toggle: (file: MP3FileInfo) => void;
  seek: (time: number) => void;
  setVolume: (volume: number) => void;
  close: () => void;
  /** Keeps playing after files were edited. Takes the same map as replaceFiles. */
  filesReplaced: (updated: Map<string, MP3FileInfo>) => void;
}

const VOLUME_KEY = 'player-volume';

function savedVolume(): number {
  const volume = Number(localStorage.getItem(VOLUME_KEY) ?? 1);
  return volume >= 0 && volume <= 1 ? volume : 1;
}

// Lives outside React, so the music goes on whatever is shown on screen
const audio = new Audio();
audio.volume = savedVolume();

// Problems are reported by the "error" event below
const start = () => void audio.play().catch(() => {});

export const usePlayerStore = create<PlayerStore>((set, get) => ({
  file: null,
  playing: false,
  time: 0,
  duration: 0,
  volume: audio.volume,

  toggle: (file) => {
    if (get().file?.file_id !== file.file_id || audio.error) {
      set({ file, time: 0, duration: file.duration_seconds });
      audio.src = audioApi.url(file.file_id);
      start();
    } else if (audio.paused) start();
    else audio.pause();
  },

  seek: (time) => {
    audio.currentTime = time;
    set({ time });
  },

  setVolume: (volume) => {
    audio.volume = volume;
    localStorage.setItem(VOLUME_KEY, String(volume));
    set({ volume });
  },

  close: () => {
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    set({ file: null, playing: false });
  },

  filesReplaced: (updated) => {
    const current = get().file;
    const file = current && updated.get(current.file_id);
    if (!file) return;
    // Editing tags moves the sound inside the file, and renaming changes its address
    const { currentTime, paused } = audio;
    set({ file });
    audio.src = audioApi.url(file.file_id);
    audio.currentTime = currentTime;
    if (!paused) start();
  },
}));

audio.addEventListener('play', () => usePlayerStore.setState({ playing: true }));
audio.addEventListener('pause', () => usePlayerStore.setState({ playing: false }));
audio.addEventListener('timeupdate', () => usePlayerStore.setState({ time: audio.currentTime }));
audio.addEventListener('durationchange', () => {
  if (Number.isFinite(audio.duration)) usePlayerStore.setState({ duration: audio.duration });
});
audio.addEventListener('error', async () => {
  const { file } = usePlayerStore.getState();
  if (!file) return;
  usePlayerStore.setState({ playing: false });
  let reason = 'The file may be damaged.';
  try {
    await filesApi.getInfo(file.file_id);
  } catch (e) {
    const message = e instanceof Error ? e.message : '';
    // After a restart, the server has to scan the folder again to know its files
    reason = message.startsWith('Cannot connect') ? message : 'Click its folder to load it again.';
  }
  useUIStore.getState().addToast(`Could not play ${file.filename}. ${reason}`, 'error');
});
