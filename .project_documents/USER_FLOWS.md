# Splitarr — User Flows

> Living document — last updated: initial v1.
> These describe the intended end-to-end experiences. Items marked
> *(MVP: implemented)* are present in the current code; the rest are planned.

---

## Flow A — Review & Split a Dual-Episode File (MVP)

This is the primary MVP flow.

**Actors:** User

### Steps
1. User adds a watch folder in **Settings → Watch Folders** (e.g.
   `~/Downloads`).
2. User opens **Dashboard** and clicks **"Scan Watch Folders"**.
3. Backend walks the watch folders (recursive), discovers video files, and
   creates an `EpisodeFile` for each new file.
4. For filenames that parse as dual episodes (`S01E01E02`, `S01E01-E02`,
   `S01E0102`), backend creates a `SplitJob` in status `pending`, then runs
   analysis:
   - `ffprobe` duration
   - Detection order: chapters → black frames → silence
5. Job transitions to `awaiting_review`; detected split points are stored in
   `split_points_json`.
6. User opens **Queue**, sees the file in `awaiting_review`, clicks to open the
   **Review Modal**.
7. Review Modal shows:
   - File path, detection method
   - Detected split point list (click to select)
   - **Frame strip** around the selected point (6s before/after, 2s interval)
   - Manual time input field
8. User either:
   - Clicks **Approve Split** (uses selected point), or
   - Enters a manual time and clicks **"Split at this time"**, or
   - Clicks **Reject** (cancels the job).
9. On approval, job → `processing`; splitter runs ffmpeg:
   - part1: `-c copy -t <point>`
   - part2: `-c copy -ss <point>`
10. Renamer renames outputs to Sonarr style (`Show.S01E01.mkv`,
    `Show.S01E02.mkv`) and records `MediaFile` rows.
11. Job → `completed`. Dashboard/Queue stats update.

### Success criteria
User drops a dual-episode file in a watch folder → Splitarr finds it → user
approves → two correctly-named episode files are produced.

---

## Flow B — Configure Settings (MVP)

**Actors:** User

### Steps
1. User opens **Settings**.
2. Manage **Watch Folders** (add with path, recursive toggle; remove).
3. Set **Output folder** path where split files are written.
4. Tune **Detection** settings (black-frame threshold, silence threshold).
5. Toggle **Automation**: global auto-split and probe-on-scan.
6. Changes are saved to the `settings` and `watched_folders` tables via API.

---

## Flow C — Full Library + TMDB Integration (Phase 2)

**Actors:** User

### Steps
1. User configures a TMDB API key in Settings.
2. Backend scans library filenames, matches to TMDB shows by title + year,
   stores `Series`/`Season`/`Episode` data.
3. **Shows** page shows a poster grid (click → Show Detail).
4. **Show Detail** shows backdrop, info, season selector, episode list with
   status icons.
5. User clicks **Scan** on an episode/season/show to trigger a background
   probe job with progress updates.
6. Files with duration > 1.5× TMDB runtime are flagged `potential_double` and
   appear in the review queue.

### Success criteria
User sees all shows with posters/episode metadata, opens a show, sees episode
list, and triggers a one-off scan.

---

## Flow D — Per-Show Learning & Auto-Split (Phase 3)

**Actors:** User / System

### Steps
1. Each approved / marked-wrong split writes a row to `split_point_history` as a
   fraction of total duration.
2. Backend computes median + std-dev of the fraction per show.
3. During detection, the candidate nearest `median × duration` is labeled
   "high confidence".
4. If ≥3 recorded decisions and auto enabled, that candidate is auto-approved
   (skips review UI).
5. User can set per-show preference (`split_always` / `split_never` /
   `review_first`) and reset a profile.
6. **Mark as Wrong** records `was_correct=0`, excludes the point from future
   learning, and offers re-split.

---

## Flow E — Repair & Re-Split (Phase 3)

**Actors:** User

### Steps
1. In **History**, each job shows source file, child outputs, parent job, and
   review thumbnails.
2. User clicks **Re-split**:
   - If the original exists → re-analyze and split.
   - If not → `ffmpeg -f concat -i parts.txt -c copy` reconstructs the original
     losslessly, then splits again.
3. User can **Mark as Wrong** to feed negative learning.

---

## Flow F — Worker Nodes / Distributed Mode (Phase 4)

**Actors:** Admin

### Steps
1. Admin registers worker nodes in the **Workers** settings.
2. Servers and workers communicate over HTTP; workers run ffmpeg detection and
   splitting.
3. Jobs are pulled from the DB `split_jobs` queue and assigned to workers.

---

## Detection Method Preference (all phases)

For any candidate file, detection runs in this order and stops at the first
method that returns points:

```
chapters → black_frames → silence → manual
```

If nothing is found, the file still goes to `awaiting_review` so the user can
manually select a point.
