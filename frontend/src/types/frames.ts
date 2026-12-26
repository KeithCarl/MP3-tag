import type { MP3FileInfo, TagData } from './mp3File';

/** Names of common ID3 frames. */
const FRAME_NAMES: Record<string, string> = {
  APIC: 'Picture', ASPI: 'Seek point index', CHAP: 'Chapter', COMM: 'Comment', CTOC: 'Table of contents',
  ETCO: 'Event timing', GEOB: 'Attached file', GRP1: 'Grouping', MCDI: 'CD identifier',
  MLLT: 'Location lookup table',
  MVIN: 'Movement number', MVNM: 'Movement name', OWNE: 'Ownership', PCNT: 'Play count', PCST: 'Podcast',
  POPM: 'Rating', POSS: 'Position synchronisation', PRIV: 'Private data', RBUF: 'Recommended buffer size',
  RVA2: 'Volume adjustment', RVRB: 'Reverb', SEEK: 'Seek', SIGN: 'Signature', SYLT: 'Synced lyrics',
  SYTC: 'Synced tempo', TBPM: 'BPM', TCAT: 'Podcast category', TCMP: 'Compilation', TCOP: 'Copyright',
  TDEN: 'Encoding date', TDES: 'Podcast description', TDLY: 'Playlist delay', TDOR: 'Original release date', TDRL: 'Release date',
  TDTG: 'Tagging date', TENC: 'Encoded by', TEXT: 'Lyricist', TFLT: 'File type', TGID: 'Podcast identifier', TIPL: 'Involved people',
  TIT1: 'Grouping', TIT3: 'Subtitle', TKEY: 'Musical key', TKWD: 'Podcast keywords', TLAN: 'Language', TLEN: 'Length (ms)',
  TMCL: 'Musicians', TMED: 'Media type', TMOO: 'Mood', TOAL: 'Original album', TOFN: 'Original file name',
  TOLY: 'Original lyricist', TOPE: 'Original artist', TOWN: 'File owner', TPE3: 'Conductor', TPE4: 'Remixer',
  TPRO: 'Produced notice', TPUB: 'Publisher', TRSN: 'Radio station', TRSO: 'Radio station owner',
  TSO2: 'Album artist sort order', TSOA: 'Album sort order', TSOC: 'Composer sort order',
  TSOP: 'Artist sort order', TSOT: 'Title sort order', TSRC: 'ISRC', TSSE: 'Encoder settings',
  TSST: 'Disc subtitle', TXXX: 'Custom', UFID: 'File identifier', USER: 'Terms of use', USLT: 'Lyrics', WCOM: 'Buy link',
  WCOP: 'Copyright link', WFED: 'Podcast feed', WOAF: 'File link', WOAR: 'Artist link', WOAS: 'Source link',
  WORS: 'Radio station link', WPAY: 'Payment link', WPUB: 'Publisher link', WXXX: 'Link',
};

/** Tags with a field of their own, and the frame they are stored in. */
export const TAG_FIELDS: Record<keyof TagData, { label: string; frame: string }> = {
  title: { label: 'Title', frame: 'TIT2' },
  artist: { label: 'Artist', frame: 'TPE1' },
  album: { label: 'Album', frame: 'TALB' },
  album_artist: { label: 'Album artist', frame: 'TPE2' },
  track_number: { label: 'Track', frame: 'TRCK' },
  disc_number: { label: 'Disc', frame: 'TPOS' },
  year: { label: 'Year', frame: 'TDRC' },
  genre: { label: 'Genre', frame: 'TCON' },
  composer: { label: 'Composer', frame: 'TCOM' },
  comment: { label: 'Comment', frame: 'COMM' },
  lyrics: { label: 'Lyrics', frame: 'USLT' },
};

// A song can have several of these, each with its own description, so the code
// alone is not a tag. They are listed when a song has them, such as "TXXX:MOOD".
const DESCRIBED_FRAMES = ['GEOB', 'POPM', 'PRIV', 'RVA2', 'SYLT', 'TXXX', 'UFID', 'WXXX'];

/** Changes by tag field ("title") or frame key ("TBPM"). '' removes the tag. */
export type Edits = Record<string, string>;

export const isTagField = (key: string): key is keyof TagData => key in TAG_FIELDS;

/** Splits "TXXX:MOOD" into a readable name and the frame code. */
export function describeFrame(key: string): { name: string; code: string } {
  const [code, ...rest] = key.split(':');
  // Comments and lyrics end with a language
  const detail = (code === 'COMM' || code === 'USLT' ? rest.slice(0, -1) : rest).join(':');
  const name = FRAME_NAMES[code] ?? code;
  if (!detail) return { name: code === 'USLT' ? `${name} (${rest.at(-1)})` : name, code };
  return { name: code === 'TXXX' ? detail : `${name}: ${detail}`, code };
}

/** Name of a changed field, for the preview. */
export const changeLabel = (field: string) =>
  isTagField(field) ? TAG_FIELDS[field].label : describeFrame(field).name;

const byName = (a: string, b: string) =>
  describeFrame(a).name.localeCompare(describeFrame(b).name) || a.localeCompare(b);

/** Every standard frame without a field of its own, sorted by name. */
export const STANDARD_FRAMES = Object.keys(FRAME_NAMES)
  .filter((code) => !DESCRIBED_FRAMES.includes(code) && !Object.values(TAG_FIELDS).some((f) => f.frame === code))
  .sort(byName);

/** Keys of all native frames in these files, sorted by name. */
export function frameKeys(files: MP3FileInfo[]): string[] {
  const keys = new Set<string>();
  for (const f of files) for (const key of Object.keys(f.frames)) keys.add(key);
  return [...keys].sort(byName);
}
