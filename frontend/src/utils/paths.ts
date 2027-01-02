/** Whether a folder is somewhere inside another one. */
export const isInside = (path: string, parent: string) =>
  path !== parent && path.startsWith(parent.replace(/\/?$/, '/'));
