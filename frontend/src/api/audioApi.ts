import { BASE_URL } from './client';

export const audioApi = {
  /** The time in the address stops the browser from mixing in parts from before an edit. */
  url: (fileId: string): string => `${BASE_URL}/api/v1/audio/${fileId}?t=${Date.now()}`,
};
