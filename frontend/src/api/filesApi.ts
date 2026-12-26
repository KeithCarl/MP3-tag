import { apiClient } from './client';
import type { FolderNode, MP3FileInfo, ScanResponse, TagData } from '../types/mp3File';

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000';

export type ScanEvent =
  | { type: 'file'; scanned: number; file: MP3FileInfo }
  | { type: 'done'; total: number; capped: boolean; skipped: number };

export async function scanStream(
  paths: string[],
  onEvent: (e: ScanEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  let resp: Response;
  try {
    resp = await fetch(`${BASE_URL}/api/v1/files/scan-stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ paths }),
      signal,
    });
  } catch (e) {
    if (e instanceof TypeError && (e.message.includes('fetch') || e.message.includes('network'))) {
      throw new Error(`Cannot connect to backend at ${BASE_URL}. Is the server running?`);
    }
    throw e;
  }
  if (!resp.ok) {
    const detail = await resp.json().then((r) => r.detail, () => null);
    throw new Error(typeof detail === 'string' ? detail : `Could not load songs (error ${resp.status})`);
  }
  const reader = resp.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split('\n\n');
    buffer = parts.pop()!;
    for (const part of parts) {
      const line = part.trim();
      if (line.startsWith('data: ')) {
        try { onEvent(JSON.parse(line.slice(6))); } catch { /* skip malformed */ }
      }
    }
  }
}

export const filesApi = {
  /** Without a path, this opens the music folder set on the server. */
  tree: (path = ''): Promise<{ root: FolderNode; nodes: FolderNode[] }> =>
    apiClient.get('/files/tree', { params: { path } }).then((r) => r.data),

  scan: (paths: string[], limit?: number): Promise<ScanResponse> =>
    apiClient.post('/files/scan', { paths, limit }).then((r) => r.data),

  getTags: (fileId: string): Promise<TagData> =>
    apiClient.get(`/files/${fileId}/tags`).then((r) => r.data),

  /** With `full`, long texts in frames are not cut. */
  getInfo: (fileId: string, full = false): Promise<MP3FileInfo> =>
    apiClient.get(`/files/${fileId}/tags`, { params: full ? { full } : undefined }).then((r) => r.data),
};
