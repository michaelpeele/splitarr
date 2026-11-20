import { useEffect, useState } from 'react'
import { api } from '../api/client'
import StatusBadge from '../components/StatusBadge'
import ReviewModal from '../components/ReviewModal'

export default function Queue() {
  const [jobs, setJobs] = useState<any[]>([])
  const [filter, setFilter] = useState<string>('awaiting_review')
  const [selectedJob, setSelectedJob] = useState<any>(null)

  const loadJobs = async () => {
    try {
      const data = await api.getQueue(filter)
      setJobs(data)
    } catch (err) {
      console.error(err)
    }
  }

  useEffect(() => {
    loadJobs()
  }, [filter])

  // Keep the queue fresh while analysis or splitting is running.
  useEffect(() => {
    const hasLiveJob = jobs.some((job) =>
      ['pending', 'analyzing', 'processing'].includes(job.status)
    )
    if (!hasLiveJob) return

    const poll = setInterval(loadJobs, 2000)
    return () => clearInterval(poll)
  }, [jobs, filter])

  const handleApproved = () => {
    setSelectedJob(null)
    loadJobs()
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '24px' }}>
        <h2>Queue</h2>
        <div style={{ display: 'flex', gap: '8px' }}>
          {['all', 'awaiting_review', 'pending', 'processing', 'completed', 'failed', 'cancelled'].map((status) => (
            <button
              key={status}
              onClick={() => setFilter(status)}
              style={{
                background: filter === status ? '#2e7d32' : '#333',
                color: filter === status ? '#fff' : '#999',
                padding: '6px 12px',
                fontSize: '12px',
              }}
            >
              {status.replace('_', ' ')}
            </button>
          ))}
        </div>
      </div>

      {jobs.length === 0 ? (
        <p style={{ color: '#999' }}>No jobs in this queue.</p>
      ) : (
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
                <td>{job.expected_episodes}</td>
                <td>{job.detection_method || '-'}</td>
                <td><StatusBadge status={job.status} /></td>
                <td>
                  {job.status === 'awaiting_review' && (
                    <button onClick={() => setSelectedJob(job)}>Review</button>
                  )}
                  {['pending', 'analyzing'].includes(job.status) && (
                    <button onClick={() => api.cancelJob(job.id).then(loadJobs)}>Cancel</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {selectedJob && (
        <ReviewModal
          job={selectedJob}
          onClose={() => setSelectedJob(null)}
          onApproved={handleApproved}
        />
      )}
    </div>
  )
}
