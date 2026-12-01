import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  api,
  type BackendJob,
  type EpisodeReviewOut,
  type ReviewFrame,
  type SplitOutput,
} from '../api/client';
import Icon from '../components/atoms/Icon';
import ReviewFrameStrip from '../components/molecules/ReviewFrameStrip';
import { useLibrary } from '../context/LibraryContext';
import {
  applyEpisodeReview,
  findEpisodeGroup,
  findShowEpisode,
  groupSeasonEpisodes,
  pad,
  type Episode,
  type EpisodeGroup,
  type Show,
} from '../data/library';
import { formatTime } from '../utils/format';

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

function baseName(path: string): string {
  const parts = path.split(/[\\/]/)
  return parts[parts.length - 1] || path
}

function nearestFrameIndex(frames: ReviewFrame[], center: number | null): number {
  if (frames.length === 0) return 0
  if (center === null || !Number.isFinite(center)) {
    const zero = frames.findIndex((frame) => frame.timestamp === 0)
    return zero >= 0 ? zero : Math.floor(frames.length / 2)
  }
  let best = 0
  let bestDistance = Math.abs(frames[0].timestamp - center)
  frames.forEach((frame, index) => {
    const distance = Math.abs(frame.timestamp - center)
    if (distance < bestDistance) {
      best = index
      bestDistance = distance
    }
  })
  return best
}

export default function EpisodeReview() {
  const { episodeId } = useParams();
  const navigate = useNavigate();
  const {
    loadShow,
    error: contextError,
    approveEpisodeAsIs,
    clearEpisodeReview,
    selectedLibraryId,
    startScopedScan,
    scan,
  } = useLibrary();
  const [found, setFound] = useState<{ show: Show; episode: Episode } | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [job, setJob] = useState<BackendJob | null>(null);
  const [frames, setFrames] = useState<ReviewFrame[]>([]);
  const [outputs, setOutputs] = useState<SplitOutput[]>([]);
  const [splitPoints, setSplitPoints] = useState<number[]>([]);
  const [selected, setSelected] = useState(0);
  const [manualTime, setManualTime] = useState('');
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const [episodeScanBusy, setEpisodeScanBusy] = useState(false);
  const [resplitTime, setResplitTime] = useState('');
  const [resplitNotice, setResplitNotice] = useState('');
  const [mergeNotice, setMergeNotice] = useState('');
  const [childJob, setChildJob] = useState<BackendJob | null>(null);
  const [pendingChildId, setPendingChildId] = useState<number | null>(null);
  // A job queued from this page is analyzed in the background; follow it until
  // it leaves the pending states so the frames and split point appear here.
  const [pendingReviewJobId, setPendingReviewJobId] = useState<number | null>(null);
  const [queueBusy, setQueueBusy] = useState(false);
  const [queueNotice, setQueueNotice] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [history, setHistory] = useState<BackendJob[]>([]);
  const searchKeyRef = useRef('');
  const loadedFileKeyRef = useRef('');

  useEffect(() => {
    const key = episodeId ?? ''
    if (searchKeyRef.current === key) return
    searchKeyRef.current = key

    let cancelled = false
    setLoading(true)
    setNotFound(false)
    setLoadError('')
    ;(async () => {
      try {
        const numericId = Number(episodeId)
        if (!episodeId || !Number.isInteger(numericId) || numericId <= 0) {
          if (!cancelled) setNotFound(true)
          return
        }
        // Ask the backend which show owns the episode. Crawling every show's
        // detail until one contained it meant thousands of requests on a big
        // library, which is what left this page on "Loading episode…".
        const context = await api.getEpisodeContext(numericId)
        if (cancelled) return
        const full = await loadShow(String(context.show_id))
        if (cancelled) return
        const match = full ? findShowEpisode([full], episodeId) : undefined
        setFound(match ?? null)
        setNotFound(!match)
      } catch (err) {
        if (!cancelled) setLoadError(errorMessage(err))
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()

    return () => {
      cancelled = true
    }
  }, [episodeId, loadShow])

  // Review is per file: a dual-episode file resolves to the episodes it
  // covers, so the page shows both and the nav steps file by file.
  const activeGroup: EpisodeGroup | null = found
    ? findEpisodeGroup(found.show, found.episode)
    : null
  const jobLookupKey = found && activeGroup
    ? [
        found.show.id,
        ...activeGroup.episodes.map((item) => item.id),
        ...activeGroup.files.map((file) => file.filePath),
      ].join('|')
    : ''

  useEffect(() => {
    let cancelled = false
    // Only clear the shell when the file changes; a reload after analysis
    // finishes should refresh in place instead of flashing an empty page.
    const isNewFile = loadedFileKeyRef.current !== jobLookupKey
    loadedFileKeyRef.current = jobLookupKey
    if (isNewFile) {
      setJob(null)
      setFrames([])
      setOutputs([])
      setSplitPoints([])
      setSelected(0)
      setActionError('')
      setChildJob(null)
      setResplitNotice('')
      setMergeNotice('')
      setHistory([])
    }
    const files = activeGroup?.files ?? found?.episode.files ?? []
    const paths = new Set(files.map((file) => file.filePath))
    const names = new Set(files.map((file) => baseName(file.filePath)))
    const fileIds = new Set(files.map((file) => String(file.id)))
    if (!found || files.length === 0) return

    ;(async () => {
      try {
        const jobs = await api.getQueue()
        // A job keeps the path its file had when it was queued; a library
        // rescan can move the media, so match on the linked file id and on the
        // filename as well as the exact path.
        const match = jobs.find((item) => {
          if (
            item.episode_file_id !== null &&
            item.episode_file_id !== undefined &&
            fileIds.has(String(item.episode_file_id))
          ) {
            return true
          }
          if (typeof item.source_path !== 'string') return false
          return paths.has(item.source_path) || names.has(baseName(item.source_path))
        })
        if (cancelled || !match) return
        setJob(match)
        setResplitTime(
          match.selected_point === null || match.selected_point === undefined
            ? ''
            : String(match.selected_point),
        )
        setChildJob(
          (jobs.find((item) => item.parent_job_id === match.id) as BackendJob | undefined) ?? null,
        )

        try {
          const lineage = await api.getEpisodeHistory(Number(found.episode.id))
          if (!cancelled) setHistory(lineage)
        } catch {
          if (!cancelled) setHistory([])
        }

        let points: number[] = []
        try {
          const parsed = JSON.parse(match.split_points_json || '[]')
          points = Array.isArray(parsed)
            ? parsed.filter((point): point is number => typeof point === 'number')
            : []
        } catch {
          points = []
        }
        setSplitPoints(points)

        const frameRows = await api.getJobFrames(match.id)
        if (cancelled) return
        const center = match.selected_point ?? points[0] ?? null
        setSelected(nearestFrameIndex(frameRows, center))
        setFrames(frameRows)

        const outputRows = await api.getJobOutputs(match.id).catch(() => [])
        if (cancelled) return
        setOutputs(outputRows)
      } catch (err) {
        if (!cancelled) setActionError(errorMessage(err))
      }
    })()

    return () => {
      cancelled = true
    }
  }, [jobLookupKey, reloadKey])


  // A job queued elsewhere (or left analyzing from an earlier visit) is
  // analyzed in the background; follow it so the page updates by itself when
  // the analysis finishes instead of sitting on a stale empty review.
  useEffect(() => {
    if (!job || (job.status !== 'pending' && job.status !== 'analyzing')) return
    let cancelled = false
    const timer = window.setTimeout(() => {
      if (!cancelled) setReloadKey((value) => value + 1)
    }, 4000)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [job])

  // A re-split runs in the background; follow the child until it leaves the
  // processing states, then reload the queue and the review shell for it.
  useEffect(() => {
    if (pendingChildId === null) return
    let cancelled = false
    let timer: number | undefined
    const poll = async () => {
      try {
        const child = (await api.getJob(pendingChildId)) as BackendJob
        if (cancelled) return
        setChildJob(child)
        if (child.status === 'queued' || child.status === 'processing') {
          timer = window.setTimeout(() => void poll(), 2000)
        } else {
          setPendingChildId(null)
          setReloadKey((value) => value + 1)
        }
      } catch {
        if (!cancelled) setPendingChildId(null)
      }
    }
    void poll()
    return () => {
      cancelled = true
      if (timer !== undefined) window.clearTimeout(timer)
    }
  }, [pendingChildId])

  useEffect(() => {
    if (pendingReviewJobId === null) return
    let cancelled = false
    let timer: number | undefined
    const poll = async () => {
      try {
        const current = (await api.getJob(pendingReviewJobId)) as BackendJob
        if (cancelled) return
        setJob(current)
        if (current.status === 'pending' || current.status === 'analyzing') {
          timer = window.setTimeout(() => void poll(), 4000)
        } else {
          setPendingReviewJobId(null)
          setReloadKey((value) => value + 1)
        }
      } catch {
        if (!cancelled) setPendingReviewJobId(null)
      }
    }
    void poll()
    return () => {
      cancelled = true
      if (timer !== undefined) window.clearTimeout(timer)
    }
  }, [pendingReviewJobId])

  const runAction = async (jobId: number, action: () => Promise<unknown>) => {
    setBusy(true)
    setActionError('')
    try {
      await action()
      const updated = await api.getJob(jobId)
      setJob(updated)
    } catch (err) {
      setActionError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  if (loading) {
    return <div className="loading-state panel">Loading episode…</div>
  }

  if (notFound || !found) {
    return (
      <div className="empty-state">
        <p>Episode not found.</p>
        <button className="text-button" onClick={() => navigate('/')}>
          <Icon name="back" /> Back to library
        </button>
      </div>
    );
  }

  const { show, episode } = found
  const seasonEpisodes = show.episodes.filter(
    (item) => item.season === episode.season,
  )
  // A dual-episode file is one review unit, so show every episode it covers
  // together and let Previous/Next step between files rather than episodes.
  const group = activeGroup ?? findEpisodeGroup(show, episode)
  const anchorEpisode = group.episodes[0]
  const seasonGroups = groupSeasonEpisodes(seasonEpisodes)
  const groupPosition = seasonGroups.findIndex((item) => item.id === group.id)
  const previousGroup = groupPosition > 0 ? seasonGroups[groupPosition - 1] : null
  const nextGroup =
    groupPosition >= 0 && groupPosition < seasonGroups.length - 1
      ? seasonGroups[groupPosition + 1]
      : null
  const groupReviewed = group.episodes.every(
    (item) => item.reviewedAt || item.approvedAsIs || item.overridePoint !== null,
  )
  const groupPotentialDouble = group.episodes.some((item) => item.potentialDouble)
  const overridePoint =
    group.episodes.find((item) => item.overridePoint !== null)?.overridePoint ?? null
  const centerTime = job?.selected_point ?? splitPoints[0] ?? null
  const safeSelected = frames.length
    ? Math.min(selected, frames.length - 1)
    : selected
  const selectedFrame = frames[safeSelected]
  const frameOffset =
    selectedFrame && centerTime !== null
      ? `${selectedFrame.timestamp - centerTime >= 0 ? '+' : ''}${(selectedFrame.timestamp - centerTime).toFixed(1)}s`
      : ''
  const canReview = job?.status === 'awaiting_review'
  const hasSplitPoint = Boolean(
    selectedFrame ||
      splitPoints.length > 0 ||
      typeof job?.selected_point === 'number',
  )
  const canApprove = canReview && hasSplitPoint
  // A queued review is analyzed in the background; make that visible where
  // the frames will appear instead of leaving an empty frame box.
  const analyzingJob = Boolean(
    pendingReviewJobId !== null ||
      job?.status === 'pending' ||
      job?.status === 'analyzing',
  )
  const resplitDisabled = Boolean(
    !job ||
      job.status !== 'completed' ||
      job.parent_job_id ||
      job.expected_episodes < 2 ||
      childJob,
  )
  // A merge rebuilds the pre-split file (archived original, or the two parts
  // joined) and queues a fresh review job, so a lost original can be re-split.
  const mergeDisabled = Boolean(
    !job ||
      job.status !== 'completed' ||
      job.kind === 'merge' ||
      (job.expected_episodes ?? 0) < 2 ||
      outputs.length !== 2,
  )
  const mergeTitle = !job
    ? 'No split job to merge.'
    : job.kind === 'merge'
      ? 'A merge job has nothing to merge back.'
      : job.status !== 'completed'
        ? 'Merge needs a completed split job.'
        : (job.expected_episodes ?? 0) < 2
          ? 'Only dual-episode splits can be merged.'
          : outputs.length !== 2
            ? 'Both split files must still exist.'
            : 'Rebuild the pre-split file and queue a fresh review job for a new split point.'
  const resplitTitle = !job
    ? 'No split job to re-split.'
    : job.parent_job_id
      ? 'A re-split child cannot be re-split again.'
      : job.status !== 'completed'
        ? 'Re-split needs a completed split job.'
        : job.expected_episodes < 2
          ? 'Only dual-episode splits can be re-split.'
          : childJob
            ? `Job already has a re-split child (job ${childJob.id}).`
            : 'Rebuild both parts at the edited split point without re-encoding.'
  const alreadyReviewed = group.episodes.every(
    (item) => item.reviewedAt || item.approvedAsIs || item.overridePoint !== null,
  )
  const showReviewState =
    groupReviewed ||
    groupPotentialDouble ||
    group.episodes.some(
      (item) => item.reviewedAt || item.approvedAsIs || item.overridePoint !== null,
    )

  const applyReview = (review: EpisodeReviewOut) => {
    setFound((current) => {
      if (!current) return current
      const show = applyEpisodeReview(current.show, String(review.id), review)
      // Keep the episode in sync with the patched show; reading the old
      // episode object left the review buttons stale until a page reload.
      const episode =
        show.episodes.find((item) => item.id === current.episode.id) ?? current.episode
      return { show, episode }
    })
  }

  const runEpisodeReviewAction = async (
    action: () => Promise<EpisodeReviewOut[]>,
    refreshJob: boolean,
  ) => {
    setBusy(true)
    setActionError('')
    try {
      const reviews = await action()
      reviews.forEach(applyReview)
      if (refreshJob && job) {
        const updatedJob = await api.getJob(job.id)
        setJob(updatedJob)
        if (updatedJob.status !== 'awaiting_review') {
          setFrames([])
          setSplitPoints([])
          setSelected(0)
        }
      }
    } catch (err) {
      setActionError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const handleScanEpisode = async () => {
    if (!selectedLibraryId) {
      setActionError('No library selected')
      return
    }
    const id = Number(anchorEpisode.id)
    if (!Number.isInteger(id) || id <= 0) {
      setActionError('Invalid episode')
      return
    }
    setActionError('')
    setEpisodeScanBusy(true)
    try {
      await startScopedScan('episode', id, selectedLibraryId)
    } catch (err) {
      setActionError(errorMessage(err))
    } finally {
      setEpisodeScanBusy(false)
    }
  }

  const handleApprove = () => {
    if (!job || !canReview) return
    const time = selectedFrame?.timestamp ?? job.selected_point ?? splitPoints[0]
    if (time === null || time === undefined) {
      setActionError('No split point available for approval.')
      return
    }
    void runAction(job.id, () => api.approveJob(job.id, time))
  }

  // Rejecting keeps the file whole, so it also clears the review state that
  // would otherwise bring the same episode back to the flagged list.
  const handleRejectSplit = () => {
    if (!job || !canReview) return
    void runEpisodeReviewAction(async () => {
      await api.rejectJob(job.id)
      return Promise.all(group.episodes.map((item) => approveEpisodeAsIs(item.id)))
    }, true)
  }

  const handleManual = () => {
    if (!job || !canReview) return
    const time = Number.parseFloat(manualTime)
    if (!Number.isFinite(time) || time <= 0) {
      setActionError('Enter a valid time in seconds.')
      return
    }
    void runAction(job.id, () => api.manualSplit(job.id, time))
  }

  const handleClearReview = () => {
    if (busy || !alreadyReviewed) return
    void runEpisodeReviewAction(
      () => Promise.all(group.episodes.map((item) => clearEpisodeReview(item.id))),
      false,
    )
  }

  const handleResplit = async () => {
    if (!job || resplitDisabled) return
    const time = Number.parseFloat(resplitTime)
    if (!Number.isFinite(time) || time <= 0) {
      setActionError('Enter a valid re-split time in seconds.')
      return
    }
    setBusy(true)
    setActionError('')
    setResplitNotice('')
    try {
      const result = await api.resplitJob(job.id, time)
      setResplitNotice(
        `Re-split queued as job ${result.job_id} from job ${result.parent_job_id} at ${formatTime(result.selected_point)}.`,
      )
      setPendingChildId(result.job_id)
    } catch (err) {
      setActionError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  // A watched-folder scan is the only other thing that creates jobs, so a
  // flagged file that was never scanned there has no review job at all.
  const handleQueueReview = async () => {
    if (queueBusy) return
    setQueueBusy(true)
    setActionError('')
    setQueueNotice('')
    try {
      const result = await api.queueReviewJobs('episode', Number(anchorEpisode.id))
      if (result.queued > 0 && result.job_ids.length > 0) {
        setQueueNotice(
          'Review job queued. Analysis is running; frames and a split point appear when it finishes.',
        )
        setPendingReviewJobId(result.job_ids[0])
      } else {
        setQueueNotice(
          'Nothing to queue: no dual-episode file for this episode is available for a new split.',
        )
      }
    } catch (err) {
      setActionError(errorMessage(err))
    } finally {
      setQueueBusy(false)
    }
  }

  const handleMerge = async () => {
    if (!job || mergeDisabled) return
    setBusy(true)
    setActionError('')
    setMergeNotice('')
    setResplitNotice('')
    try {
      const result = await api.mergeJob(job.id)
      setMergeNotice(
        `Merging job ${job.id} back into one file as job ${result.job_id}. A new split point can be set when it finishes.`,
      )
      setPendingChildId(result.job_id)
    } catch (err) {
      setActionError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page">
      <button className="text-button back-button" onClick={() => navigate(`/shows/${show.id}`)}>
        <Icon name="back" /> Back to show
      </button>

      {(loadError || contextError) && (
        <div className="error-banner" role="alert">
          <Icon name="close" size={13} /> {loadError || contextError}
        </div>
      )}

      <div className="review-layout">
        <aside className="review-episodes panel">
          <h3>{show.title}</h3>
          <p className="muted tiny">Episode list · compact</p>
          <div className="mini-episode-list">
            {seasonEpisodes.map((item) => (
              <button
                key={item.id}
                className={`mini-episode-row${
                  group.episodes.some((member) => member.id === item.id) ? ' active' : ''
                }`}
                onClick={() => navigate(`/episodes/${item.id}/review`)}
              >
                <Icon name={item.status === 'reviewed' ? 'check' : 'candidate'} size={12} />
                <span className="mini-code">{item.code}</span>
                <span className="mini-title">{item.title}</span>
                {item.status === 'potential_double' && <span className="flag">double</span>}
              </button>
            ))}
          </div>
        </aside>

        <section className="review-panel panel">
          <div className="panel-header">
            <button className="text-button" onClick={() => navigate(`/shows/${show.id}`)}>
              <Icon name="back" /> Back to episode list
            </button>
            {job ? (
              <span className={`status-chip ${job.status === 'awaiting_review' ? 'warning' : 'muted-chip'}`}>
                {job.status.replace('_', ' ')}
              </span>
            ) : (
              <span className="status-chip muted-chip">No review job</span>
            )}
          </div>

          <nav className="review-nav" aria-label="File navigation">
            {previousGroup ? (
              <button
                className="text-button review-nav-link"
                type="button"
                onClick={() => navigate(`/episodes/${previousGroup.episodes[0].id}/review`)}
                title={`${previousGroup.code} · ${previousGroup.episodes
                  .map((item) => item.title)
                  .join(' · ')}`}
              >
                <Icon name="back" size={13} /> Previous File · {previousGroup.code}
              </button>
            ) : (
              <span />
            )}
            {nextGroup ? (
              <button
                className="text-button review-nav-link review-nav-next"
                type="button"
                onClick={() => navigate(`/episodes/${nextGroup.episodes[0].id}/review`)}
                title={`${nextGroup.code} · ${nextGroup.episodes
                  .map((item) => item.title)
                  .join(' · ')}`}
              >
                Next File · {nextGroup.code} <Icon name="chevron" size={13} />
              </button>
            ) : (
              <span />
            )}
          </nav>

          <h2>{group.code} · Review</h2>
          {group.episodes.map((item) => (
            <div className="review-episode-block" key={item.id}>
              <h3>
                {item.code} · {item.title}
              </h3>
              <p className="muted tiny">
                {show.title} · {item.runtime || '—'} min ·{' '}
                {item.airDate ? `aired ${item.airDate}` : 'no air date'}
              </p>
              {item.overview && (
                <p className="review-overview muted tiny">{item.overview}</p>
              )}
            </div>
          ))}
          <div className="review-files">
            {group.files.length === 0 ? (
              <p className="muted tiny">No linked media files</p>
            ) : (
              group.files.map((file) => (
                <div className="review-file" key={file.id}>
                  <span className="episode-file-name" title={file.filePath}>
                    {baseName(file.filePath)}
                  </span>
                  <span className="tiny muted">
                    {file.durationSeconds ? formatTime(file.durationSeconds) : 'not probed'}
                  </span>
                  {file.coveredEpisodes.length > 1 && (
                    <span
                      className="coverage-chip"
                      title="The filename names more than one episode in this file"
                    >
                      {file.coveredEpisodes.map((number) => `E${pad(number)}`).join('–')}
                    </span>
                  )}
                  {file.potentialDouble && (
                    <span className="status-chip warning">Runtime flag</span>
                  )}
                </div>
              ))
            )}
            {groupPotentialDouble && !alreadyReviewed && (
              <p className="muted tiny review-flag-note">
                {group.files[0]?.durationSeconds
                  ? `Measured ${formatTime(group.files[0].durationSeconds)} against ${
                      anchorEpisode.runtime
                        ? `${anchorEpisode.runtime} min`
                        : 'the sampled season baseline'
                    } - long enough to hold two episodes.`
                  : 'Flagged as a likely two-episode file.'}
              </p>
            )}
          </div>
          {showReviewState && (
            <div className="review-state">
              {group.episodes.some((item) => item.approvedAsIs) && (
                <span className="status-chip approved-chip">
                  <Icon name="check" size={12} /> Kept as one file
                </span>
              )}
              {overridePoint !== null && (
                <span className="status-chip">
                  <Icon name="candidate" size={12} /> Override {formatTime(overridePoint)}
                </span>
              )}
              {groupReviewed && (
                <span className="status-chip muted-chip">
                  <Icon name="check" size={12} /> Reviewed
                </span>
              )}
              {groupPotentialDouble && !alreadyReviewed && (
                <span className="status-chip warning">
                  <Icon name="candidate" size={12} /> Potential double
                </span>
              )}
            </div>
          )}

          {!job && (
            <div className="review-notice" role="status">
              <Icon name="candidate" size={14} /> No split review job for this file. Queue a
              review to analyze it.
            </div>
          )}
          {queueNotice && (
            <div className="notice-banner" role="status">
              <Icon name="check" size={13} /> {queueNotice}
            </div>
          )}
          {actionError && (
            <div className="error-banner" role="alert">
              <Icon name="close" size={13} /> {actionError}
            </div>
          )}
          {analyzingJob && (
            <div className="analyzing-banner" role="status">
              <span className="spinner" />
              {job?.status === 'analyzing'
                ? 'Analyzing the file and extracting split frames…'
                : 'Queued for analysis…'}
            </div>
          )}

          <div className="review-actions">
            <button
              className="primary"
              type="button"
              onClick={handleApprove}
              disabled={busy || !canApprove}
              title={
                canApprove
                  ? 'Split the file at the selected frame and publish both parts into the library.'
                  : canReview
                    ? 'Approve Split needs a detected or selected split point.'
                    : 'Approve Split needs a linked job awaiting review.'
              }
            >
              <Icon name="check" size={13} /> Approve Split
            </button>
            <button
              className="danger"
              type="button"
              onClick={handleRejectSplit}
              disabled={busy || !canReview}
              title={
                canReview
                  ? 'Keep this file whole: cancel the split job and mark the episode reviewed.'
                  : 'Reject Split needs a linked job awaiting review.'
              }
            >
              <Icon name="close" size={13} /> Reject Split
            </button>
            {!job && (
              <button
                className="ghost"
                type="button"
                onClick={() => void handleQueueReview()}
                disabled={queueBusy || busy}
                title="Create a split job for this file and analyze it."
              >
                <Icon name="candidate" size={13} /> {queueBusy ? 'Queueing…' : 'Queue review'}
              </button>
            )}
            <button
              className="ghost"
              type="button"
              onClick={handleClearReview}
              disabled={busy || !alreadyReviewed}
              title={
                alreadyReviewed
                  ? 'Reset the reviewed state for this episode.'
                  : 'No review state to clear.'
              }
            >
              <Icon name="close" size={13} /> Clear Review
            </button>
            <button
              className="ghost"
              type="button"
              onClick={() => void handleScanEpisode()}
              disabled={busy || !selectedLibraryId || episodeScanBusy || Boolean(scan?.active)}
              title={
                scan?.active
                  ? `Scan active: ${scan.status}`
                  : 'Scan this episode\'s file for metadata and a split point'
              }
            >
              <Icon name="scan" size={13} />
              {group.files.length ? ' Rescan file' : ' Scan file'}
            </button>
          </div>
          <p className="muted tiny">
            {alreadyReviewed
              ? 'Episode reviewed. Clear Review to change it.'
              : canApprove
                ? 'Approve Split cuts at the selected frame and publishes both parts; Reject Split keeps the file whole.'
                : canReview
                  ? 'No split point was detected. Enter a manual time below, or Reject Split to keep the file whole.'
                  : 'Approve and Reject need a split job awaiting review.'}
          </p>

          <div className={job ? '' : 'review-disabled'}>
            {frames.length > 0 ? (
              <ReviewFrameStrip
                selected={safeSelected}
                onSelect={setSelected}
                frames={frames}
              />
            ) : (
              <div className="review-notice" role="status">
                <Icon name="candidate" size={14} />
                {analyzingJob
                  ? 'Frames appear once the analysis finishes.'
                  : canReview
                    ? 'No split point was detected for this file. Enter a manual time below.'
                    : 'No frames extracted for this job yet.'}
              </div>
            )}

            <div className={`large-frame${analyzingJob ? ' is-analyzing' : ''}`}>
              <div className="large-frame-inner">
                {selectedFrame ? (
                  <img className="large-frame-image" src={selectedFrame.url} alt="Selected split frame" />
                ) : analyzingJob ? null : (
                  <>
                    <Icon name="candidate" size={34} color="#4caf50" />
                    <strong>{frames.length ? 'Selected frame' : 'No split point detected'}</strong>
                    <span className="muted tiny">
                      {frames.length
                        ? 'No frame image'
                        : canReview
                          ? 'Enter a manual time in seconds to split this file.'
                          : 'No frames for this job'}
                    </span>
                  </>
                )}
                {analyzingJob && (
                  <div className="frame-spinner-overlay" role="status">
                    <span className="spinner lg" />
                    <span>
                      {job?.status === 'analyzing' ? 'Analyzing the file…' : 'Waiting in line…'}
                    </span>
                  </div>
                )}
              </div>
              <span className="frame-caption muted tiny">
                {selectedFrame
                  ? `${formatTime(selectedFrame.timestamp)}${frameOffset ? ` · ${frameOffset} vs split` : ''}`
                  : 'Frames appear once the job has a split point.'}
              </span>
            </div>

            <div className="review-controls">
              <button
                className="ghost"
                type="button"
                onClick={() =>
                  setSelected((value) => Math.max(0, Math.min(value, frames.length - 1) - 1))
                }
                disabled={!frames.length || safeSelected <= 0}
                title="Previous frame"
              >
                &lt;&lt;
              </button>
              <span className="muted tiny">
                frame {frames.length ? safeSelected + 1 : 0} / {frames.length || 0}
                {selectedFrame ? ` · ${formatTime(selectedFrame.timestamp)}` : ''}
              </span>
              <button
                className="ghost"
                type="button"
                onClick={() =>
                  setSelected((value) => Math.min(frames.length - 1, Math.max(0, value) + 1))
                }
                disabled={!frames.length || safeSelected >= frames.length - 1}
                title="Next frame"
              >
                &gt;&gt;
              </button>
            </div>

            <div className="split-summary">
              <strong>Detected split points</strong>
              {splitPoints.length === 0 ? (
                <div className="split-point muted">No split points detected</div>
              ) : (
                splitPoints.map((point) => (
                  <div className="split-point" key={point}>{formatTime(point)} · candidate</div>
                ))
              )}
            </div>

            {outputs.length > 0 && (
              <div className="split-summary">
                <strong>Split outputs</strong>
                {outputs.map((output) => (
                  <div className="split-point split-output" key={output.id} title={output.final_path}>
                    <span>{baseName(output.final_path)}</span>
                    <span className="muted tiny">
                      {output.duration_seconds ? formatTime(output.duration_seconds) : 'unknown length'}
                      {output.file_size
                        ? ` · ${(output.file_size / 1024 / 1024 / 1024).toFixed(2)} GB`
                        : ''}
                    </span>
                  </div>
                ))}
              </div>
            )}

            {history.length > 0 && (
              <div className="split-summary">
                <strong>Split lineage</strong>
                <p className="muted tiny">
                  {history.length} job{history.length === 1 ? '' : 's'} for this episode,
                  oldest first
                </p>
                {history.map((entry) => {
                  const isMerge = entry.kind === 'merge'
                  const kindLabel = isMerge
                    ? 'Merge back'
                    : entry.parent_job_id
                      ? 'Re-split'
                      : 'Split'
                  const parentJob = entry.parent_job_id
                    ? history.find((item) => item.id === entry.parent_job_id)
                    : null
                  const splitPoint =
                    entry.selected_point === null || entry.selected_point === undefined
                      ? 'no split point'
                      : isMerge
                        ? `rejoined at ${formatTime(entry.selected_point)}`
                        : `split at ${formatTime(entry.selected_point)}`
                  const parentPoint =
                    parentJob &&
                    parentJob.selected_point !== null &&
                    parentJob.selected_point !== undefined
                      ? ` (was ${formatTime(parentJob.selected_point)})`
                      : ''
                  const relation = isMerge
                    ? `rejoined the parts of job ${entry.parent_job_id}`
                    : entry.parent_job_id
                      ? `rebuilt from job ${entry.parent_job_id}${parentPoint} · no re-encode`
                      : 'first split'
                  return (
                    <div
                      className={`lineage-row${entry.id === job?.id ? ' is-viewing' : ''}`}
                      key={entry.id}
                    >
                      <span
                        className={`lineage-kind${isMerge ? ' is-merge' : entry.parent_job_id ? ' is-resplit' : ''}`}
                      >
                        {kindLabel}
                      </span>
                      <span className="lineage-main">
                        Job {entry.id} · {splitPoint}
                        <span className="muted tiny"> · {relation}</span>
                      </span>
                      <span className="lineage-status">
                        {entry.status.replace('_', ' ')}
                        {entry.id === job?.id ? ' · viewing' : ''}
                      </span>
                    </div>
                  )
                })}
              </div>
            )}

            <div className="manual-row">
              <label htmlFor="manual-time">Manual time (seconds)</label>
              <input
                id="manual-time"
                type="number"
                value={manualTime}
                placeholder="e.g. 690"
                onChange={(event) => setManualTime(event.target.value)}
              />
              <button className="ghost" type="button" onClick={handleManual} disabled={busy || !canReview}>
                Use time
              </button>
            </div>

            <div className="manual-row">
              <label htmlFor="resplit-time">Re-split time (seconds)</label>
              <input
                id="resplit-time"
                type="number"
                value={resplitTime}
                placeholder="e.g. 700"
                onChange={(event) => setResplitTime(event.target.value)}
                disabled={busy || resplitDisabled}
              />
              <button
                className="ghost"
                type="button"
                onClick={() => void handleResplit()}
                disabled={busy || resplitDisabled}
                title={resplitTitle}
              >
                <Icon name="candidate" size={13} /> Re-split
              </button>
            </div>
            <div className="manual-row">
              <label htmlFor="merge-action">Merge back</label>
              <button
                id="merge-action"
                className="ghost"
                type="button"
                onClick={() => void handleMerge()}
                disabled={busy || mergeDisabled}
                title={mergeTitle}
              >
                <Icon name="sync" size={13} /> Merge to original
              </button>
            </div>
            {resplitNotice && (
              <div className="review-notice" role="status">
                <Icon name="check" size={14} /> {resplitNotice}
              </div>
            )}
            {mergeNotice && (
              <div className="review-notice" role="status">
                <Icon name="check" size={14} /> {mergeNotice}
              </div>
            )}
            {job?.publish_status && (
              <p className="muted tiny">{job.publish_status}</p>
            )}
            {childJob && (
              <p className="muted tiny">
                Child job {childJob.id} · {childJob.status.replace('_', ' ')}
              </p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
