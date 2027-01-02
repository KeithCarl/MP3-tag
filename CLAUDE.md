# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Workflow Rules

- **Always ask clarifying questions** before starting work if requirements are unclear or ambiguous.
- **Always push changes to GitHub** after completing any task (`git push`).

## Project Overview

MP3 Tag Editor — a self-hosted web app for bulk-editing ID3 tags on a music library. FastAPI backend + React/Vite frontend, run in production as two systemd services (see [Deployment](#deployment-systemd)). Docker Compose is an alternative; there the music directory is mounted read-write into the container at `/music`.

## Deployment (systemd)

The live server runs the app directly from a git checkout (`~/mp3-tag-editor`), **not** in Docker. The unit files are installed in `/etc/systemd/system/`; copies are kept in `systemd/`. After changing one, copy it to the server and run `sudo systemctl daemon-reload`.

| Service | Port | Runs | Settings file |
|---|---|---|---|
| `mp3tag-backend` | 8000 | `backend/.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000` | `backend/.env` |
| `mp3tag-frontend` | 5173 | `npm run dev -- --host 0.0.0.0` | `frontend/.env` |

- Both `.env` files are gitignored, so change them on the server. The services do not read `docker-compose.yml`.
- For access from other devices, `VITE_API_BASE_URL` in `frontend/.env` must use the server's LAN address (not `localhost`), and `CORS_ORIGINS` in `backend/.env` must include the frontend's LAN URL.
- Do not run `docker compose up` on the server while the services are running: both use ports 8000 and 5173, so it fails with `address already in use`.
- The backend runs without `--reload`, so it must be restarted to pick up code changes. Restart a service after editing its `.env`.

Update to the latest `main` and restart (on the server, from the checkout):

```bash
./deploy.sh
```

It stops if tracked files were changed on the server, installs packages only if `requirements.txt` or `package-lock.json` changed since the last successful deploy (recorded in `.git/last-deployed`), restarts both services and checks that they answer. Only merged pull requests are deployed.

Status and logs:

```bash
systemctl status mp3tag-backend mp3tag-frontend
journalctl -u mp3tag-backend -n 50 --no-pager
journalctl -u mp3tag-frontend -n 50 --no-pager
```

## Development Commands

### Docker

```bash
MUSIC_DIR=/path/to/music docker compose up
```

Frontend: http://localhost:5173 · Backend: http://localhost:8000 · API docs: http://localhost:8000/docs

### Backend (local)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
ALLOWED_ROOT=/path/to/music uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Run tests:
```bash
cd backend
pytest                        # all tests
pytest tests/test_tag_writer.py  # single file
pytest -k "test_write_tags"      # single test
```

Lint:
```bash
ruff check .
ruff format .
```

### Frontend (local)

```bash
cd frontend
npm install
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

## Architecture

### Backend (`backend/`)

- **`main.py`** — FastAPI app, CORS middleware, mounts `/api/v1` router
- **`app/config.py`** — Pydantic settings from env vars (see `.env.example`)
- **`app/dependencies.py`** — In-memory file registry: scan populates `{file_id → abs_path}`, all write ops look up paths here. `file_id` = first 16 hex chars of SHA-256 of the path.
- **`app/utils/path_guard.py`** — Every path is resolved and checked to be in one of the music folders before any filesystem operation. Never bypass this.
- **`app/api/`** — One module per feature: `files`, `folders`, `tags`, `covers`, `audio`, `transform`, `rename`, `musicbrainz`, `backup`, `lookup`
- **`app/services/`** — Business logic: `tag_reader`, `tag_writer` (mutagen), `rename_service`, `musicbrainz_service`, `backup_service`, `cover_service` (embedded pictures), `cover_art_service` (online covers), `filename_parser` (tags from file names), `actions_service` (case, replace, trim, number)
- **`app/models/`** — Pydantic models shared across layers: `file_info.py` (core domain), `requests.py`, `responses.py`

Key design: **null-means-skip** — `TagData` fields are all `Optional`; a `None` value means "leave existing tag unchanged". Only non-`None` fields that differ are written. An empty string removes the tag.

Tag fields: `app/services/tag_frames.py` maps every `TagData` field to its ID3 frame and drives reading, writing and diffing. To add a field, change it, `TagData`, `types/mp3File.ts` and `FIELDS` in `TagPanel.tsx`.

Native frames: every other ID3 frame is listed in `MP3FileInfo.frames` by `services/frame_service.py`, by key such as `TBPM`, `TXXX:MOOD` or `PRIV:owner`. Text frames can be edited (one value per line), technical data only removed, and pictures belong to the cover tools. Writes take `frames: {key: text}`; a missing key is kept, an empty text removes the frame. Texts over 300 characters are cut in the list; `GET /files/{id}/tags?full=true` gives all of it.

**Never lose a file:** a `.bak` is created once and never overwritten, so it always holds the original. Renaming refuses to overwrite any file, and moves the `.bak` along. A rename changes the `file_id`; the API returns `new_file_id`.

Transforms: `/transform/preview` and `/transform/apply` work out different tags per file. To add a quick action, add a model in `models/transform.py`, handle it in `actions_service.build_transform`, and add a tab in `ActionsPanel.tsx`. Unchanged files are not written. The frontend applies one file per request, with `offset` and `total_files` for numbering.

Browsing: `GET /files/tree` without a path opens `ALLOWED_ROOT`.

Music folders: `ALLOWED_ROOT`, which can't be removed in the app, and those added with **Add folder or drive** (`services/music_folders.py`, `/folders`), kept in `backend/music_folders.json` (gitignored). `GET /folders/look` lists the names of all folders on the server, to choose one; the app has no password, which the owner accepted. A drive that is not connected stays in the list. `path` in the file info starts with the name of the added folder.

Covers: `cover_id` in the file info is a fingerprint of the picture, `null` if there is none. Uploads are the raw JPEG/PNG body, max 10 MB, checked by content. Online covers are found through MusicBrainz and downloaded by release ID from coverartarchive.org, so the server needs internet access to both, and to archive.org. Deezer's covers come from `cdn-images.dzcdn.net`, Apple's from `is1-ssl.mzstatic.com` and the like.

Finding tags: `GET /lookup/{bpm|genre|year|album|album_artist|lyrics|cover}/{file_id}` only finds, never writes; the user checks the result and the frontend saves it. `bpm_service` listens to two minutes of the song with Essentia, in a separate process (`bpm_worker.py`) because the analysis blocks everything in its own, and skips files longer than 15 minutes (the owner's choice); Essentia only exists for Linux x86_64, without it the answer is 501. `genre_service` takes the most voted MusicBrainz genres of the song, else of the album, else Deezer's (broad ones, of the album), else Apple's genre (`apple_service`, iTunes search, one request per 3 seconds), else those of the artist. MusicBrainz often refuses requests (503) when it is overloaded, so `_mb_get` keeps trying for 15 seconds, or 30 for everything but BPM and lyrics; if that fails, a search asks only the backups (Deezer, Apple) for the next 2 minutes (`first=true` starts a new search). This order, and the answers genre, year and album artist share, are in `song_search.py`. `year_service` gives the year the song first came out, not that of the album (the owner's choice): the earliest among all its recordings. `album_service` gives the first album of the artist with the song (the owner's choice), a collection only if there is none, and nothing for live versions. If it finds nothing, it takes the album from a folder named `Artist - Album` (the owner's choice). `album_artist_service` finds the album with this song on it, at MusicBrainz or else Deezer, and keeps the user's spelling if it is the artist of the song. If it finds nothing, or there is no album, it gives the artist of the song without guests (the owner's choice). `cover_art_service.find_cover` gives the address of the album's cover, from Cover Art Archive, else Deezer (`deezer_service`, no key needed, also finds a collection through one of its songs), else Apple; `POST /covers/{id}/from-address` saves it and only accepts addresses of those three sites, so the server can't be used to open others. `retry: true` in the answer means it may work later, which gives a "Try again" button. `lyrics_service` uses LRCLIB (needs internet access to lrclib.net), one request at a time and honouring `Retry-After`. `song_match.py` decides whether a result is the same song.

Playing: `GET /audio/{file_id}` sends the file, or the byte range the browser asks for.

**ID3 version:** songs are always saved as v2.4, never as v2.3 (the owner's explicit choice; v2.3 also drops some frames). There is no version setting. The `ID3Version` enum only tells which version a file has now.

Streaming scan: `POST /api/v1/files/scan-stream` returns SSE events (`{type: "file", ...}` and `{type: "done", ...}`). Files are read 8 at a time in threads, as music may be on a slow network drive; the frontend shows them as they arrive. It only ever appends them (`addFiles`), as songs already in the list can be edited while the rest is loading. Songs changed since loading began (`changed`) are never shown in the older version the scan may have read. Max depth 5 (configurable). There is no limit on the number of files; the list is made for 50,000 and more, so keep work per file small and don't sort or copy the list more often than needed (`getVisibleFiles` remembers its last result, and loading shows songs less often as the list grows).

### Frontend (`frontend/src/`)

- **`store/fileStore.ts`** — Zustand store for the scanned files, filter, sorting and multi-selection. Only visible files can be selected, so files hidden by the filter are never edited. Filter and sort logic is in `store/visibleFiles.ts`
- **`store/columnStore.ts`** — Shown columns and their widths, kept in `localStorage`. A column is a file property, a `TagData` field or a frame key; `columnText` in `visibleFiles.ts` gives its text. The filter also searches the shown columns
- **`store/uiStore.ts`** — Zustand store for active panel (`rename | filename-tags | actions | musicbrainz | lookup | null`) and toasts
- **`store/editStore.ts`** — Unsaved tag edits for the selection, by `TagData` field or frame key (`types/frames.ts`). Wrap anything that changes the selection in `guard()`, which asks before discarding edits or found tags (`hasFoundTags`)
- **`store/playerStore.ts`** — Music player around one `<audio>` element that lives outside React. `replaceFiles` tells it when files were edited or renamed, so the playing song is reloaded at the same position
- **`store/jobStore.ts`** — Queue of changes to files, so the user can go on in another folder. Jobs run one after the other, each 4 files at once, and update the list as files are done. Use `add` for anything that writes many files. Files in `pending` can't be changed (`useSelectionPending`), so two jobs never hold the same file. A failed job stays with a "Try again" button. The queue lives in the browser tab
- **`store/refreshFiles.ts`** — Re-reads changed files after a write that is not a job; keeps the selection. Use it instead of a rescan
- **`api/`** — One module per backend route group. `filesApi.ts` contains both the axios-based methods and the `scanStream` SSE reader (uses raw `fetch` for streaming)
- **`components/layout/AppShell.tsx`** — Top-level layout: sidebar (folder browse + tree + scan progress), main area (rename/MusicBrainz panel via `activePanel` + filter + file table + selection toolbar), tag panel on the right
- **`components/tags/`** — `TagPanel` (always visible; edits one or many files, `<keep>` where they differ), `TagField`, `CoverArt`, `CoverSearch`, `DryRunDiff`, `FrameList` (native frames)
- **`components/files/`** — `FolderTree` (ticked folders are the loaded ones; ticking adds a folder, clicking its name shows only that one), `AddFolderDialog` (looks for a folder on the server), `FileFilter`, `FileTable` (draws only the rows on screen, see `useRowWindow`; all rows must have the same height), `ColumnHeader` (sort, resize), `ColumnMenu`, `FileRow`, `SelectionToolbar`, `ScanProgressBar`
- **`components/transform/`** — `FilenameTagsPanel` and `ActionsPanel`, both built on `TransformPanel` (live preview + apply)
- **`components/lookup/`** — `LookupPanel` ("Find tags"): searches BPM, genre, year, album, album artist, lyrics and cover side by side, one song at a time each
- **`components/player/`** — `PlayerBar`, shown at the bottom while a song is in the player
- **`components/queue/`** — `SaveQueue`, at the bottom of the sidebar while there are jobs
- **`components/rename/`** — Template and regex rename, preview table
- **`components/musicbrainz/`** — MusicBrainz search + batch apply panel

Sizing: the layout is compact. `index.css` sets the base size to 87.5%, which scales all text and spacing; change it there, not per component.

API base URL is set via `VITE_API_BASE_URL` env var (falls back to `http://localhost:8000`).

## Environment Variables

### Backend (`.env` or Docker env)

| Variable | Default | Description |
|---|---|---|
| `ALLOWED_ROOT` | `/music` | The main music folder. Files outside it and the added folders are never touched |
| `FOLDERS_FILE` | `backend/music_folders.json` | List of the music folders added in the app |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | Allowed CORS origins (JSON array) |
| `MUSICBRAINZ_USER_AGENT` | `MP3TagEditor/1.0 (...)` | Name of the app, required by MusicBrainz and LRCLIB, also sent to Apple |
| `MAX_SCAN_DEPTH` | `5` | Max directory recursion depth |

### Frontend

| Variable | Default |
|---|---|
| `VITE_API_BASE_URL` | `http://localhost:8000` |
