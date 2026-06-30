# StemTok Studio

A **free, local-first** desktop/web app that turns any audio or video file you
own into a TikTok-style vertical video. It extracts the audio, separates stems
(vocals / drums / bass / other), analyzes the track, **explains** what's
happening musically, and renders a 1080×1920 MP4 with an animated waveform,
captions, a progress bar, a pulsing beat marker, stem labels and a title.

Everything runs on your machine. **No cloud. No paid APIs. No accounts.**

> ⚠️ Use only audio/video you have the rights to. StemTok does **not** download
> songs from YouTube/TikTok, does not scrape, and does not log into anything.

---

## What it does

1. **Upload** a local audio or video file (MP3, WAV, FLAC, M4A, MP4, MOV…).
2. **Extract audio** with FFmpeg.
3. **Separate stems** with Demucs/HTDemucs (vocals, drums, bass, other).
   *Falls back to a rough FFmpeg band-split if Demucs isn't installed.*
4. **Analyze** the track:
   - BPM (+ confidence and alternate candidates)
   - Approximate key (Krumhansl–Schmuckler) + confidence
   - Loudness, peak, dynamic range (crest factor)
   - Waveform peaks + energy curve
   - Beats and onsets
   - Spectral features (centroid, rolloff, bandwidth, flatness, ZCR, contrast)
   - Frequency-band balance (sub/bass/low-mid/mid/high-mid/high)
   - Harmonic/percussive ratio + derived **danceability / energy / brightness / mood**
   - Rough section map (intro / verse / chorus / drop / breakdown / outro) from energy
5. **Explain it** — generates caption lines from the analysis (e.g. *"The drums hit
   hardest around 0:32."*, *"Locked in at 128 BPM."*). Templates by default;
   optional **local Gemma** model via Ollama for richer captions (see below).
6. **Look up the track on the web** (optional, free) — reads embedded tags and
   queries open sources (MusicBrainz + Wikipedia) for artist, release year,
   genre and a short description. *This only fetches info about a song you
   already have — it never downloads audio.* Disable with `STEMTOK_WEB_LOOKUP=0`.
7. **Render** a premium 9:16 video with an "Apple-keynote" look:
   - drifting gradient backdrop
   - neon waveform with a soft bloom/glow
   - **3D perspective reflection floor** under the waveform
   - **3D glossy sphere orb** that breathes on the beat
   - sweeping glowing playhead
   - stem labels, thin progress bar, title text, burned-in captions
   - smooth fade-in/out + per-caption fades, gentle vignette
   - optional stem-cycling audio
8. **Export** locally to `exports/` as MP4.
9. **History** page of past renders, backed by SQLite.

---

## Architecture

```
stemtok-studio/
  backend/                 FastAPI + FFmpeg + Demucs + librosa
    app/
      main.py              app entrypoint
      config.py            paths, binaries, feature detection
      routes/              projects.py, settings.py
      services/
        audio_extract.py   FFmpeg/ffprobe wrappers
        stem_split.py      Demucs (+ band-split fallback)
        analyze.py         librosa analysis (+ stdlib fallback)
        captions.py        template + optional local Gemma captions
        ai_director.py     AI/heuristic edit planner (style, hook, captions)
        web_lookup.py      tags + MusicBrainz/Wikipedia track info (best-effort)
        render_video.py    premium FFmpeg filtergraph + ASS subtitles (3D/bloom)
        project_store.py   SQLite persistence
      models/schemas.py    Pydantic models
    requirements.txt
  frontend/                React + Vite UI
  exports/                 rendered MP4s land here
  projects/                per-project working files + SQLite db
```

The pipeline runs in FastAPI background tasks and persists progress
(`extracting_audio → splitting_stems → analyzing → rendering`) so the UI can
poll and show live status.

---

## Prerequisites

| Tool    | Why                         | Required? |
|---------|-----------------------------|-----------|
| Python 3.10+ | backend                | **Yes**   |
| FFmpeg + ffprobe | audio/video + render | **Yes**   |
| Node 18+ | frontend dev server        | **Yes**   |
| Demucs (PyTorch) | real stem separation | Recommended (fallback exists) |
| Ollama + a Gemma model | optional AI captions | Optional |

### Install FFmpeg

- **Windows:** download a build from <https://www.gyan.dev/ffmpeg/builds/> (the
  "release full" zip), unzip to e.g. `C:\ffmpeg`, and add `C:\ffmpeg\bin` to your
  PATH. Verify with `ffmpeg -version`. (Or `winget install Gyan.FFmpeg`, or
  `choco install ffmpeg`.)
- **macOS:** `brew install ffmpeg`
- **Linux:** `sudo apt install ffmpeg` (Debian/Ubuntu)

If FFmpeg isn't on your PATH you can point StemTok at it directly:
`set STEMTOK_FFMPEG=C:\ffmpeg\bin\ffmpeg.exe` and
`set STEMTOK_FFPROBE=C:\ffmpeg\bin\ffprobe.exe`.

### Install Python & Node

- **Windows:** install Python from <https://www.python.org/downloads/> (check
  "Add python.exe to PATH") and Node LTS from <https://nodejs.org/>.
- **macOS/Linux:** use your package manager or the official installers.

---

## Setup & run

### 1. Backend

```bash
cd stemtok-studio/backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

> **Heads up on Demucs:** it pulls in PyTorch, which is large. Install PyTorch
> first per <https://pytorch.org/get-started/locally/> (pick CPU or your CUDA
> version), then `pip install demucs`. If you skip Demucs, the app still runs and
> uses a rough band-split fallback for stems.
>
> **Heads up on librosa:** it pulls in numpy/scipy/soundfile. If that install is
> a problem on your machine, the app degrades to a stdlib-only analysis (BPM is
> assumed, no key/sections) so the pipeline still works end-to-end.

Run the API:

```bash
uvicorn app.main:app --reload --port 8000
```

Open <http://localhost:8000/docs> to see the API. Check
<http://localhost:8000/api/health> to confirm FFmpeg/Demucs detection.

### 2. Frontend

```bash
cd stemtok-studio/frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The dev server proxies `/api` to the backend on
port 8000.

### First-run test (local MP3/WAV)

1. Start both servers (backend on 8000, frontend on 5173).
2. Open the UI, drag in an MP3/WAV you own, click **Upload & continue**.
3. Click **Run analysis** — watch the status move through
   *extracting → splitting → analyzing*. The waveform, sections and analysis
   stats appear.
4. Pick a clip length (15/30/60s), a visual style, stems to show, and click
   **Render MP4**. When it finishes, the video preview and a download link
   appear, and the file is in `stemtok-studio/exports/`.

No sample track is bundled (we don't ship copyrighted audio). To generate a
tiny royalty-free test tone:

```bash
ffmpeg -f lavfi -i "sine=frequency=220:duration=20" -ar 44100 sample_assets/test_tone.wav
```

### Headless smoke test (no UI, no system FFmpeg)

`scripts/first_run_test.py` runs the whole pipeline on a synthetic tone it
generates itself and writes an MP4 to `exports/`. If you don't have FFmpeg
installed system-wide, `pip install static-ffmpeg` and the script will use its
bundled binaries automatically:

```bash
pip install static-ffmpeg          # optional: bundled ffmpeg/ffprobe
python scripts/first_run_test.py   # → exports/smoketest_dark_neon_12s.mp4
```

---

## CUDA / GPU acceleration (optional)

Demucs runs much faster on an NVIDIA GPU. Install a CUDA build of PyTorch from
<https://pytorch.org/get-started/locally/> (e.g. the `cu121` wheels). Demucs
auto-detects CUDA. CPU works fine too — it's just slower.

---

## AI director (free, local, accurate)

StemTok can let **AI plan the whole edit**, end to end — while staying accurate
and free. The trick is the split of responsibilities:

- **Accuracy comes from deterministic DSP.** All timings (BPM, beats, key,
  section boundaries, the "hook" to clip, caption timing) come from the librosa
  analysis. The AI is *never* allowed to invent a timestamp or a number.
- **The AI makes the creative/structural calls.** A local **Gemma** model (via
  Ollama) reads the analysis and decides the visual style, the title, and the
  caption wording, returning a structured *edit plan* that's validated and
  clamped against the real analysis before use.
- **It works offline & free.** With no model available, a deterministic
  heuristic director produces a solid plan on its own (style from genre/energy,
  hook from the section map, section-timed captions).

Use it from the project page with **"✨ Auto-edit with AI"** — it fills in every
render control (style, start, stems, audio mode, spectrum, captions) and shows
its reasoning, so you stay in the loop and can tweak before rendering. Or call
`POST /api/projects/{id}/autoplan` directly. Enable the Gemma layer exactly like
captions below (`STEMTOK_USE_AI=1` + `ollama pull gemma2:2b`); without it you get
the heuristic director automatically.

## Local AI captions (optional, free)

By default captions are generated from templates (instant, offline, no AI). You
can optionally have a **small local Gemma model** write them via
[Ollama](https://ollama.com) — still 100% local and free:

```bash
# 1. Install Ollama, then pull a small Gemma model:
ollama pull gemma2:2b
# 2. Enable AI captions for the backend:
#    Windows:  set STEMTOK_USE_AI=1
#    macOS/Linux:  export STEMTOK_USE_AI=1
# 3. (optional) pick a different model / host:
#    STEMTOK_OLLAMA_MODEL=gemma2:2b   STEMTOK_OLLAMA_URL=http://localhost:11434
```

If Ollama isn't running or the model isn't pulled, StemTok silently falls back
to template captions — it never blocks rendering and never calls the cloud.

---

## API reference

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/projects` | Create a project from an uploaded file |
| POST | `/api/projects/{id}/analyze` | Extract audio, split stems, analyze |
| POST | `/api/projects/{id}/render` | Render the video |
| POST | `/api/projects/{id}/autoplan` | AI director: build an edit plan from the analysis (`{clip_length, use_ai}`) |
| GET  | `/api/ai/status` | Whether the local Gemma model is reachable |
| POST | `/api/projects/{id}/lookup` | (Re)fetch public track info; optional `{title, artist}` override |
| GET  | `/api/projects` | List projects (history) |
| GET  | `/api/projects/{id}` | Project detail + analysis + exports |
| GET  | `/api/projects/{id}/status` | Progress state for polling |
| GET  | `/api/projects/{id}/exports` | Exported MP4 filenames |
| GET  | `/api/exports/{filename}` | Download/stream an exported MP4 |
| GET  | `/api/settings/tiktok` | TikTok upload placeholder info |
| GET  | `/api/settings/ai` | Local AI caption status |

Render options (`POST /render` body): `clip_length` (15/30/60), `start_time`,
`style` (`dark_neon`/`clean_minimal`/`analyzer_grid`), `stems`, `audio_mode`
(`original`/`cycle_stems`), `title`, `include_captions`, `show_progress_bar`,
`show_beat_marker`.

---

## What's implemented vs. intentionally stubbed

**Implemented (working):**
- Upload, FFmpeg audio extraction, Demucs stem separation (+ fallback)
- Full librosa analysis (+ stdlib fallback) with the rich feature set above
- Template caption/script generation (+ optional local Gemma)
- AI director: a local-Gemma (or deterministic) planner that picks style, hook
  timing, stems and writes section-timed captions — accurate (DSP-grounded) & free
- Best-effort web lookup of public track info (tags → MusicBrainz/Wikipedia)
- Premium FFmpeg filtergraph render with 3D depth: bloomed waveform, perspective
  reflection floor, glossy sphere orb, sweeping playhead, captions, progress bar,
  title, stem labels, smooth fades, vignette, 3 visual styles, stem-cycling audio
- Local MP4 export, SQLite project history, progress polling, error handling

**Intentionally stubbed / not built (by design):**
- **TikTok uploading** — there's a placeholder *TikTok Upload* settings page.
  A future version would use TikTok's official Content Posting API + OAuth.
  No passwords, no browser automation, no scraping.
- **Searching the web / YouTube / TikTok for songs** — deliberately omitted.
  Downloading copyrighted tracks isn't supported. Bring your own files.

---

## Troubleshooting

- **"Could not find 'ffmpeg'"** — FFmpeg isn't on PATH. Install it (above) or set
  `STEMTOK_FFMPEG` / `STEMTOK_FFPROBE` to the full binary paths.
- **Stems look like a rough EQ split** — Demucs isn't installed; that's the
  band-split fallback. `pip install demucs` (after PyTorch) for real separation.
- **Analysis says `engine: basic`** — librosa isn't installed; you get a reduced
  analysis. `pip install librosa numpy soundfile`.
- **Render is slow** — Demucs on CPU is the slow part; use a GPU build of
  PyTorch, or skip stems you don't need.
- **Captions are generic** — enable local Gemma (above) for richer text.
