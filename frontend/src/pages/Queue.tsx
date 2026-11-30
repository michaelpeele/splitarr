import { useEffect, useState } from 'react'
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

export default function Queue() {
  const { jobs, filter, setFilter, loadJobs } = useQueue()
  const [selectedJob, setSelectedJob] = useState<any>(null)
  const [flagged, setFlagged] = useState<FlaggedEpisode[]>([])
  const [flaggedError, setFlaggedError] = useState('')
  // Split jobs are the default view; the flagged list and the job being
  // reviewed live in their own tabs instead of stacking down the page.
  const [tab, setTab] = useState<ReviewTab>('jobs')

  useEffect(() => {
    let cancelled = false
    api
      .getFlaggedEpisodes()
      .then((rows) => {
        if (cancelled) return
        setFlagged(rows)
        setFlaggedError('')
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setFlaggedError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      cancelled = true
    }
  }, [])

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

          {jobs.length === 0 ? (
            <p style={{ color: theme.color.muted }}>No jobs in this queue.</p>
          ) : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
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
                    <tr key={job.id}>
                      <td>{job.id}</td>
                      <td>{job.original_filename}</td>
                      <td>{job.expected_episodes ?? '-'}</td>
                      <td>{job.detection_method || '-'}</td>
                      <td>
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

          {flagged.length === 0 ? (
            <p className="muted" style={{ marginBottom: '24px' }}>
              Nothing flagged for review.
            </p>
          ) : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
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
                    <tr key={episode.id}>
                      <td className="cell-ellipsis" title={episode.show_title}>
                        {episode.show_title}
                      </td>
                      <td className="nowrap">{episodeCode(episode)}</td>
                      <td className="cell-ellipsis" title={episode.title ?? ''}>
                        {episode.title || '—'}
                      </td>
                      <td className="cell-ellipsis" title={episode.file_path ?? ''}>
                        {baseName(episode.file_path)}
                      </td>
                      <td className="nowrap">
                        {episode.duration_seconds ? formatTime(episode.duration_seconds) : '—'}
                      </td>
                      <td className="nowrap">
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
