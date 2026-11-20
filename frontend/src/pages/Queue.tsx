import { useState } from 'react'
import { api } from '../api/client'
import StatusBadge from '../components/atoms/StatusBadge'
import FilterTabs from '../components/molecules/FilterTabs'
import ReviewModal from '../components/organisms/ReviewModal'
import { useQueue } from '../hooks/useQueue'
import { theme } from '../theme/tokens'

const filterOptions = ['all', 'awaiting_review', 'pending', 'processing', 'completed', 'failed', 'cancelled']

export default function Queue() {
  const { jobs, filter, setFilter, loadJobs } = useQueue()
  const [selectedJob, setSelectedJob] = useState<any>(null)

  const handleApproved = () => {
    setSelectedJob(null)
    loadJobs()
  }

  const handleCancel = (id: number) => {
    api.cancelJob(id).then(loadJobs)
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '24px' }}>
        <h2>Queue</h2>
        <FilterTabs options={filterOptions} value={filter} onChange={setFilter} />
      </div>

      {jobs.length === 0 ? (
        <p style={{ color: theme.color.muted }}>No jobs in this queue.</p>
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
                <td>{job.expected_episodes ?? '-'}</td>
                <td>{job.detection_method || '-'}</td>
                <td>
                  <StatusBadge status={job.status} />
                </td>
                <td>
                  {job.status === 'awaiting_review' && (
                    <button onClick={() => setSelectedJob(job)}>Review</button>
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
      )}

      {selectedJob && (
        <ReviewModal job={selectedJob} onClose={() => setSelectedJob(null)} onApproved={handleApproved} />
      )}
    </div>
  )
}
