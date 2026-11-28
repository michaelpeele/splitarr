import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api, type BackendJob, type EpisodeReviewOut, type ReviewFrame } from '../api/client';
import Icon from '../components/atoms/Icon';
import ReviewFrameStrip from '../components/molecules/ReviewFrameStrip';
import { useLibrary } from '../context/LibraryContext';
import { applyEpisodeReview, findShowEpisode, type Episode, type Show } from '../data/library';
import { formatTime } from '../utils/format';

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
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
    shows,
    loading: libraryLoading,
    loadShow,
    error: contextError,
    approveEpisodeAsIs,
    overrideEpisode,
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
  const [splitPoints, setSplitPoints] = useState<number[]>([]);
  const [selected, setSelected] = useState(0);
  const [manualTime, setManualTime] = useState('');
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const [episodeScanBusy, setEpisodeScanBusy] = useState(false);
  const [resplitTime, setResplitTime] = useState('');
  const [resplitNotice, setResplitNotice] = useState('');
  const [childJob, setChildJob] = useState<BackendJob | null>(null);
  const [pendingChildId, setPendingChildId] = useState<number | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [history, setHistory] = useState<BackendJob[]>([]);
  const searchKeyRef = useRef('');

  useEffect(() => {
    if (libraryLoading) {
      setLoading(true)
      return
    }
    const key = `${episodeId ?? ''}|${shows.map((item) => item.id).join(',')}`
    if (searchKeyRef.current === key) return
    searchKeyRef.current = key

    let cancelled = false
    setLoading(true)
    setNotFound(false)
    setLoadError('')
    ;(async () => {
      try {
        let match: { show: Show; episode: Episode } | undefined
        for (const item of shows) {
          const full = await loadShow(item.id)
          if (cancelled) return
          match = findShowEpisode(full ? [full] : [item], episodeId)
          if (match) break
        }
        if (cancelled) return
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
  }, [episodeId, libraryLoading, loadShow, shows])

  const jobLookupKey = found
    ? [found.show.id, found.episode.id, ...found.episode.files.map((file) => file.filePath)].join('|')
    : ''

  useEffect(() => {
    let cancelled = false
    setJob(null)
    setFrames([])
    setSplitPoints([])
    setSelected(0)
    setActionError('')
    setChildJob(null)
    setResplitNotice('')
    setHistory([])
    const paths = new Set(found?.episode.files.map((file) => file.filePath) ?? [])
    if (!found || paths.size === 0) return

    ;(async () => {
      try {
        const jobs = await api.getQueue()
        const match = jobs.find(
          (item) =>
            typeof item.source_path === 'string' && paths.has(item.source_path),
        )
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
      } catch (err) {
        if (!cancelled) setActionError(errorMessage(err))
      }
    })()

    return () => {
      cancelled = true
    }
  }, [jobLookupKey, reloadKey])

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
  const centerTime = job?.selected_point ?? splitPoints[0] ?? null
  const safeSelected = frames.length
    ? Math.min(selected, frames.length - 1)
    : selected
  const selectedFrame = frames[safeSelected]
  const frameOffset =
    selectedFrame && centerTime !== null
      ? `${selectedFrame.timestamp - centerTime >= 0 ? '+' : ''}${(selectedFrame.timestamp - centerTime).toFixed(1)}s`
      : 'selected frame'
  const canReview = job?.status === 'awaiting_review'
  const resplitDisabled = Boolean(
    !job ||
      job.status !== 'completed' ||
      job.parent_job_id ||
      job.expected_episodes < 2 ||
      childJob,
  )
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
  const alreadyReviewed = Boolean(
    episode.reviewedAt || episode.approvedAsIs || episode.overridePoint !== null,
  )
  const showReviewState = Boolean(
    episode.reviewedAt ||
      episode.approvedAsIs ||
      episode.overridePoint !== null ||
      (episode.potentialDouble && !alreadyReviewed),
  )

  const applyReview = (review: EpisodeReviewOut) => {
    setFound((current) =>
      current
        ? {
            ...current,
            show: applyEpisodeReview(current.show, current.episode.id, review),
          }
        : current,
    )
  }

  const runEpisodeReviewAction = async (
    action: () => Promise<EpisodeReviewOut>,
    refreshJob: boolean,
  ) => {
    setBusy(true)
    setActionError('')
    try {
      const review = await action()
      applyReview(review)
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
    const id = Number(episode.id)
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

  const handleReject = () => {
    if (!job || !canReview) return
    void runAction(job.id, () => api.rejectJob(job.id))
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

  const handleApproveAsIs = () => {
    if (busy || alreadyReviewed) return
    void runEpisodeReviewAction(() => approveEpisodeAsIs(episode.id), true)
  }

  const handleOverride = () => {
    if (busy || alreadyReviewed || !canReview || !selectedFrame || !(selectedFrame.timestamp > 0)) return
    void runEpisodeReviewAction(
      () => overrideEpisode(episode.id, selectedFrame.timestamp),
      true,
    )
  }

  const handleClearReview = () => {
    if (busy || !alreadyReviewed) return
    void runEpisodeReviewAction(() => clearEpisodeReview(episode.id), false)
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
                className={`mini-episode-row${item.id === episode.id ? ' active' : ''}`}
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

          <h2>{episode.code} · Review</h2>
          <p className="muted tiny">
            {show.title} · {episode.runtime || '—'} min ·{' '}
            {episode.airDate ? `aired ${episode.airDate}` : 'no air date'}
          </p>
          {episode.overview && <p className="review-overview muted tiny">{episode.overview}</p>}
          <p className="review-files muted tiny">
            {episode.files.length
              ? episode.files.map((file) => file.filePath).join(' · ')
              : 'No linked media files'}
          </p>
          {showReviewState && (
            <div className="review-state">
              {episode.approvedAsIs && (
                <span className="status-chip approved-chip">
                  <Icon name="check" size={12} /> Approved as is
                </span>
              )}
              {episode.overridePoint !== null && (
                <span className="status-chip">
                  <Icon name="candidate" size={12} /> Override {formatTime(episode.overridePoint)}
                </span>
              )}
              {episode.reviewedAt && (
                <span className="status-chip muted-chip">
                  <Icon name="check" size={12} /> Reviewed
                </span>
              )}
              {episode.potentialDouble && !alreadyReviewed && (
                <span className="status-chip warning">
                  <Icon name="candidate" size={12} /> Potential double
                </span>
              )}
            </div>
          )}

          {!job && (
            <div className="review-notice" role="status">
              <Icon name="candidate" size={14} /> No split review job for this episode
            </div>
          )}
          {actionError && (
            <div className="error-banner" role="alert">
              <Icon name="close" size={13} /> {actionError}
            </div>
          )}

          <div className="review-actions">
            <button
              className="ghost"
              type="button"
              onClick={handleApproveAsIs}
              disabled={busy || alreadyReviewed}
              title={
                alreadyReviewed
                  ? 'Clear review before approving again.'
                  : 'Mark reviewed, clear potential double, create no split job.'
              }
            >
              <Icon name="check" size={13} /> Approve as is
            </button>
            <button
              className="ghost"
              type="button"
              onClick={handleOverride}
              disabled={busy || alreadyReviewed || !canReview || !selectedFrame || !(selectedFrame.timestamp > 0)}
              title={
                alreadyReviewed
                  ? 'Clear review before overriding.'
                  : !canReview
                    ? 'Override requires a linked split job in awaiting review.'
                    : !selectedFrame || !(selectedFrame.timestamp > 0)
                      ? 'Select a frame with a positive timestamp.'
                      : 'Use the selected frame timestamp for the split override.'
              }
            >
              <Icon name="candidate" size={13} /> Override
            </button>
            <button
              className="ghost"
              type="button"
              onClick={handleClearReview}
              disabled={busy || !alreadyReviewed}
              title={
                alreadyReviewed
                  ? 'Reset approved as is, override point, and reviewed at.'
                  : 'No review state to clear.'
              }
            >
              <Icon name="close" size={13} /> Clear review
            </button>
            <button
              className="ghost"
              type="button"
              onClick={() => void handleScanEpisode()}
              disabled={busy || !selectedLibraryId || episodeScanBusy || Boolean(scan?.active)}
              title={
                scan?.active
                  ? `Scan active: ${scan.status}`
                  : 'Scan episode metadata'
              }
            >
              <Icon name="scan" size={13} /> Scan episode
            </button>
          </div>
          <p className="muted tiny">
            {alreadyReviewed
              ? 'Episode reviewed. Clear review before changing review state.'
              : 'Approve as is needs no split job. Override needs an awaiting review split job.'}
          </p>

          <div className={job ? '' : 'review-disabled'}>
            <ReviewFrameStrip
              selected={safeSelected}
              onSelect={setSelected}
              frames={frames}
            />

            <div className="large-frame">
              <div className="large-frame-inner">
                {selectedFrame ? (
                  <img className="large-frame-image" src={selectedFrame.url} alt="Selected split frame" />
                ) : (
                  <>
                    <Icon name="candidate" size={34} color="#4caf50" />
                    <strong>Selected frame</strong>
                    <span className="muted tiny">{frameOffset}</span>
                  </>
                )}
              </div>
            </div>

            <div className="review-controls">
              <button className="ghost" type="button" onClick={() => setSelected(0)} disabled={!canReview}>&lt;&lt;</button>
              <span className="muted tiny">
                frame {frames.length ? safeSelected + 1 : 0} / {frames.length || 0}
              </span>
              <button
                className="ghost"
                type="button"
                onClick={() => setSelected(Math.max(0, frames.length - 1))}
                disabled={!canReview}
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

            {history.length > 0 && (
              <div className="split-summary">
                <strong>Split lineage</strong>
                {history.map((entry) => (
                  <div className="split-point" key={entry.id}>
                    job {entry.id} · {entry.status.replace('_', ' ')} ·{' '}
                    {entry.selected_point === null || entry.selected_point === undefined
                      ? 'no split point'
                      : formatTime(entry.selected_point)}{' '}
                    ·{' '}
                    {entry.parent_job_id
                      ? `re-split of job ${entry.parent_job_id}`
                      : 'initial split'}
                    {entry.id === job?.id ? ' · viewing' : ''}
                  </div>
                ))}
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
            {resplitNotice && (
              <div className="review-notice" role="status">
                <Icon name="check" size={14} /> {resplitNotice}
              </div>
            )}
            {childJob && (
              <p className="muted tiny">
                Re-split child job {childJob.id} · {childJob.status.replace('_', ' ')}
              </p>
            )}

            <div className="form-actions">
              <button className="danger" type="button" onClick={handleReject} disabled={busy || !canReview}>
                Reject
              </button>
              <button className="primary" type="button" onClick={handleApprove} disabled={busy || !canReview}>
                Approve Split
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
