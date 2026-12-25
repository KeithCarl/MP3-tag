import { filesApi } from '../api/filesApi';
import type { MP3FileInfo } from '../types/mp3File';
import { useFileStore } from './fileStore';

/** Re-reads files from disk and updates the list, keeping the selection. */
export async function refreshFiles(fileIds: string[]): Promise<void> {
  const updated = new Map<string, MP3FileInfo>();
  for (let i = 0; i < fileIds.length; i += 20) {
    await Promise.all(
      fileIds.slice(i, i + 20).map(async (id) => {
        updated.set(id, await filesApi.getInfo(id));
      }),
    );
  }
  useFileStore.getState().replaceFiles(updated);
}
