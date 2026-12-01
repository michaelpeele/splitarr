import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type FlaggedEpisode } from '../api/client'
import Icon from '../components/atoms/Icon'
import StatusBadge from '../components/atoms/StatusBadge'
import FilterTabs from '../components/molecules/FilterTabs'
import ReviewModal from '../components/organisms/ReviewModal'
import { useQueue } from '../hooks/useQueue'
import { theme } from '../theme/tokens'
import { formatTime } from '../utils/format'

const filterOptions = ['all', 'awaiting_review', 'pending', 'processing', 'completed', 'failed', 'cancelled']

type ReviewTab = 'jobs' | 'flagged' | 'review'

function baseName(path: string | null | undefined): string {
  if (!path) return '—'
  const parts = path.split(/[\\/]/)
  return parts[parts.length - 1] || path
}

function episodeCode(episode: FlaggedEpisode): string {
  const season = episode.season_number ?? 0
  const number = episode.episode_number ?? 0
  return `S${String(season).padStart(2, '0')}E${String(number).padStart(2, '0')}`
}

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

function toggleId(current: Set<number>, id: number): Set<number> {
  const next = new Set(current)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  return next
}

export default function Queue() {
  const { jobs, filter, setFilter, loadJobs } = useQueue()
  const [selectedJob, setSelectedJob] = useState<any>(null)
  const [flagged, setFlagged] = useState<FlaggedEpisode[]>([])
  const [flaggedError, setFlaggedError] = useState('')
  // Split jobs are the default view; the flagged list and the job being
  // reviewed live in their own tabs instead of stacking down the page.
  const [tab, setTab] = useState<ReviewTab>('jobs')
  const [selectedJobs, setSelectedJobs] = useState<Set<number>>(new Set())
  const [selectedFlagged, setSelectedFlagged] = useState<Set<number>>(new Set())
  const [batchBusy, setBatchBusy] = useState(false)
  const [batchNotice, setBatchNotice] = useState('')
  const [batchError, setBatchError] = useState('')

  const loadFlagged = useCallback(async () => {
    try {
      const rows = await api.getFlaggedEpisodes()
      setFlagged(rows)
      setFlaggedError('')
    } catch (err) {
      setFlaggedError(errorMessage(err))
    }
  }, [])

  useEffect(() => {
    void loadFlagged()
  }, [loadFlagged])

  const handleApproved = () => {
    setSelectedJob(null)
    setTab('jobs')
    loadJobs()
  }

  const handleCancel = (id: number) => {
    api.cancelJob(id).then(loadJobs)
  }

  const openReview = (job: any) => {
    setSelectedJob(job)
    setTab('review')
  }

  const visibleJobIds = jobs.map((job) => job.id)
  const allJobsSelected =
    visibleJobIds.length > 0 && visibleJobIds.every((id) => selectedJobs.has(id))
  const selectedJobCount = visibleJobIds.filter((id) => selectedJobs.has(id)).length
  const allFlaggedSelected =
    flagged.length > 0 && flagged.every((episode) => selectedFlagged.has(episode.id))
  const selectedFlaggedCount = flagged.filter((episode) =>
    selectedFlagged.has(episode.id),
  ).length

  const toggleAllJobs = () => {
    setSelectedJobs(allJobsSelected ? new Set() : new Set(visibleJobIds))
  }

  const toggleAllFlagged = () => {
    setSelectedFlagged(
      allFlaggedSelected ? new Set() : new Set(flagged.map((episode) => episode.id)),
    )
  }

  const runBatch = async (
    action: () => Promise<{ updated?: number; queued?: number; skipped: number }>,
    success: (result: { updated?: number; queued?: number; skipped: number }) => string,
    after?: () => Promise<void> | void,
  ) => {
    if (batchBusy) return
    setBatchBusy(true)
    setBatchError('')
    setBatchNotice('')
    try {
      const result = await action()
      setBatchNotice(success(result))
      await after?.()
    } catch (err) {
      setBatchError(errorMessage(err))
    } finally {
      setBatchBusy(false)
    }
  }

  const handleBatchApproveJobs = () => {
    const ids = visibleJobIds.filter((id) => selectedJobs.has(id))
    if (ids.length === 0) return
    void runBatch(
      () => api.batchApproveJobs(ids),
      (result) =>
        `Queued splits for ${result.updated} job${result.updated === 1 ? '' : 's'}${
          result.skipped ? ` · ${result.skipped} skipped` : ''
        }. Each uses its detected split point.`,
      async () => {
        setSelectedJobs(new Set())
        await loadJobs()
      },
    )
  }

  const handleBatchCancelJobs = () => {
    const ids = visibleJobIds.filter((id) => selectedJobs.has(id))
    if (ids.length === 0) return
    void runBatch(
      () => api.batchCancelJobs(ids),
      (result) =>
        `Cancelled ${result.updated} job${result.updated === 1 ? '' : 's'}${
          result.skipped ? ` · ${result.skipped} already processed` : ''
        }.`,
      async () => {
        setSelectedJobs(new Set())
        await loadJobs()
      },
    )
  }

  const handleBatchQueueFlagged = () => {
    const ids = flagged
      .filter((episode) => selectedFlagged.has(episode.id))
      .map((episode) => episode.id)
    if (ids.length === 0) return
    void runBatch(
      () => api.queueReviewJobsBatch(ids),
      (result) => {
        const queued = result.queued ?? 0
        return queued > 0
          ? `Queued ${queued} review job${queued === 1 ? '' : 's'}${
              result.skipped ? ` · ${result.skipped} skipped` : ''
            }. Analysis runs in the background.`
          : 'Nothing new to queue for the selected episodes.'
      },
      async () => {
        setSelectedFlagged(new Set())
        await Promise.all([loadFlagged(), loadJobs()])
      },
    )
  }

  const handleBatchKeepFlagged = () => {
    const ids = flagged
      .filter((episode) => selectedFlagged.has(episode.id))
      .map((episode) => episode.id)
    if (ids.length === 0) return
    void runBatch(
      () => api.batchApproveEpisodesAsIs(ids),
      (result) =>
        `Kept ${result.updated} episode${result.updated === 1 ? '' : 's'} as one file${
          result.skipped ? ` · ${result.skipped} not found` : ''
        }.`,
      async () => {
        setSelectedFlagged(new Set())
        await loadFlagged()
      },
    )
  }

  const tabs: { id: ReviewTab; label: string }[] = [
    { id: 'jobs', label: 'Split jobs' },
    {
      id: 'flagged',
      label: `Flagged for review${flagged.length > 0 ? ` (${flagged.length})` : ''}`,
    },
  ]
  if (selectedJob) {
    tabs.push({ id: 'review', label: `Review job #${selectedJob.id}` })
  }

  return (
    <div className="page">
      <div className="page-header">
        <h2>Review</h2>
        <p className="muted tiny">
          Queued split jobs, the files waiting for a reviewer, and the split point being
          checked, all in one place.
        </p>
      </div>

      <div className="review-tabs" role="tablist" aria-label="Review sections">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            id={`review-tab-${item.id}`}
            aria-selected={tab === item.id}
            aria-controls={`review-panel-${item.id}`}
            className={`review-tab${tab === item.id ? ' active' : ''}`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {batchError && (
        <div className="error-banner" role="alert">
          <Icon name="close" size={13} /> {batchError}
        </div>
      )}
      {batchNotice && (
        <div className="notice-banner" role="status">
          <Icon name="check" size={13} /> {batchNotice}
        </div>
      )}

      {tab === 'jobs' && (
        <section
          className="queue-section"
          role="tabpanel"
          id="review-panel-jobs"
          aria-labelledby="review-tab-jobs"
        >
          <div className="page-header">
            <h2>Split jobs</h2>
            <FilterTabs options={filterOptions} value={filter} onChange={setFilter} />
          </div>

          {jobs.length > 0 && (
            <div className="batch-bar">
              <span className="batch-count">
                {selectedJobCount} selected
              </span>
              <button
                className="ghost"
                type="button"
                disabled={batchBusy || selectedJobCount === 0}
                onClick={handleBatchApproveJobs}
                title="Approve every selected job that is awaiting review, at its detected point"
              >
                <Icon name="check" size={12} /> Approve selected
              </button>
              <button
                className="ghost"
                type="button"
                disabled={batchBusy || selectedJobCount === 0}
                onClick={handleBatchCancelJobs}
                title="Cancel selected jobs that have not started splitting"
              >
                <Icon name="close" size={12} /> Cancel selected
              </button>
              <span className="muted tiny batch-hint">
                Or use each row's Review / Cancel action.
              </span>
            </div>
          )}

          {jobs.length === 0 ? (
            <p style={{ color: theme.color.muted }}>No jobs in this queue.</p>
          ) : (
            <div className="table-scroll">
              <table className="rows-stack">
                <thead>
                  <tr>
                    <th className="batch-check">
                      <input
                        type="checkbox"
                        checked={allJobsSelected}
                        onChange={toggleAllJobs}
                        aria-label="Select all visible split jobs"
                      />
                    </th>
                    <th>ID</th>
                    <th>Filename</th>
                    <th>Expected Episodes</th>
                    <th>Detection</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {jobs.map((job) => (
                    <tr
                      key={job.id}
                      className={selectedJobs.has(job.id) ? 'row-selected' : undefined}
                    >
                      <td className="batch-check">
                        <input
                          type="checkbox"
                          checked={selectedJobs.has(job.id)}
                          onChange={() => setSelectedJobs((current) => toggleId(current, job.id))}
                          aria-label={`Select job ${job.id}`}
                        />
                      </td>
                      <td className="cell-id nowrap">#{job.id}</td>
                      <td className="cell-file" title={job.original_filename}>
                        {job.original_filename}
                      </td>
                      <td className="cell-meta nowrap">{job.expected_episodes ?? '-'}</td>
                      <td className="cell-meta nowrap">{job.detection_method || '-'}</td>
                      <td className="cell-status">
                        <StatusBadge status={job.status} />
                        {job.publish_status && (
                          <p className="muted tiny" title={job.publish_status}>
                            {job.publish_status}
                          </p>
                        )}
                      </td>
                      <td>
                        {job.status === 'awaiting_review' && (
                          <button onClick={() => openReview(job)}>Review</button>
                        )}
                        {['pending', 'analyzing'].includes(job.status) && (
                          <button className="danger" onClick={() => handleCancel(job.id)}>
                            Cancel
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === 'flagged' && (
        <section
          className="queue-section"
          role="tabpanel"
          id="review-panel-flagged"
          aria-labelledby="review-tab-flagged"
        >
          <div className="page-header">
            <h2>Flagged for review</h2>
            <p className="muted tiny">
              One row per file. A file that holds two episodes covers both, and the row
              leaves this list once its split is written.
            </p>
          </div>

          {flaggedError && (
            <div className="error-banner" role="alert">
              <Icon name="close" size={13} /> {flaggedError}
            </div>
          )}

          {flagged.length > 0 && (
            <div className="batch-bar">
              <span className="batch-count">
                {selectedFlaggedCount} selected
              </span>
              <button
                className="ghost"
                type="button"
                disabled={batchBusy || selectedFlaggedCount === 0}
                onClick={handleBatchQueueFlagged}
                title="Queue a split review job for every selected file"
              >
                <Icon name="candidate" size={12} /> Queue selected
              </button>
              <button
                className="ghost"
                type="button"
                disabled={batchBusy || selectedFlaggedCount === 0}
                onClick={handleBatchKeepFlagged}
                title="Mark the selected episodes reviewed without splitting"
              >
                <Icon name="check" size={12} /> Keep selected as-is
              </button>
              <span className="muted tiny batch-hint">
                Or open a row's Review action for the single-file flow.
              </span>
            </div>
          )}

          {flagged.length === 0 ? (
            <p className="muted" style={{ marginBottom: '24px' }}>
              Nothing flagged for review.
            </p>
          ) : (
            <div className="table-scroll">
              <table className="rows-stack">
                <thead>
                  <tr>
                    <th className="batch-check">
                      <input
                        type="checkbox"
                        checked={allFlaggedSelected}
                        onChange={toggleAllFlagged}
                        aria-label="Select all flagged episodes"
                      />
                    </th>
                    <th>Show</th>
                    <th>Episode</th>
                    <th>Title</th>
                    <th>File</th>
                    <th>Length</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {flagged.map((episode) => (
                    <tr
                      key={episode.id}
                      className={selectedFlagged.has(episode.id) ? 'row-selected' : undefined}
                    >
                      <td className="batch-check">
                        <input
                          type="checkbox"
                          checked={selectedFlagged.has(episode.id)}
                          onChange={() =>
                            setSelectedFlagged((current) => toggleId(current, episode.id))
                          }
                          aria-label={`Select ${episode.show_title} ${episodeCode(episode)}`}
                        />
                      </td>
                      <td className="cell-ellipsis cell-show" title={episode.show_title}>
                        {episode.show_title}
                      </td>
                      <td className="nowrap cell-code">{episodeCode(episode)}</td>
                      <td className="cell-ellipsis cell-title" title={episode.title ?? ''}>
                        {episode.title || '—'}
                      </td>
                      <td className="cell-ellipsis cell-file" title={episode.file_path ?? ''}>
                        {baseName(episode.file_path)}
                      </td>
                      <td className="nowrap cell-length">
                        {episode.duration_seconds ? formatTime(episode.duration_seconds) : '—'}
                      </td>
                      <td className="nowrap cell-actions">
                        <Link
                          className="row-link"
                          to={`/episodes/${episode.id}/review`}
                          aria-label={`Review ${episode.show_title} ${episodeCode(episode)}`}
                          title="Review"
                        >
                          <Icon name="scissors" size={12} />
                          <span className="row-link-text">Review</span>
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === 'review' && selectedJob && (
        <section
          className="queue-section"
          role="tabpanel"
          id="review-panel-review"
          aria-labelledby="review-tab-review"
        >
          <ReviewModal
            inline
            job={selectedJob}
            onClose={() => setTab('jobs')}
            onApproved={handleApproved}
          />
        </section>
      )}

      {tab === 'review' && !selectedJob && (
        <p className="muted">
          Pick a job from Split jobs to review its split point.
        </p>
      )}
    </div>
  )
}
