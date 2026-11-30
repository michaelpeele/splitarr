import StatusBadge from '../components/atoms/StatusBadge'
import StatCard from '../components/atoms/StatCard'
import ScanProgressPanel from '../components/molecules/ScanProgressPanel'
import { useScan } from '../hooks/useScan'
import { statusColors, theme } from '../theme/tokens'

export default function Dashboard() {
  const { queue, scanProgress, startScan } = useScan()

  const awaitingReview = queue.filter((job) => job.status === 'awaiting_review').length
  const completed = queue.filter((job) => job.status === 'completed').length
  const failed = queue.filter((job) => job.status === 'failed').length

  return (
    <div>
      <h2 style={{ marginBottom: '24px' }}>Dashboard</h2>

      <div style={{ marginBottom: '24px' }}>
        {/* Scan button */}
        <button className="primary" onClick={startScan} disabled={!!scanProgress}>
          {scanProgress ? 'Scanning...' : 'Scan Watch Folders'}
        </button>
        {scanProgress && <ScanProgressPanel progress={scanProgress} />}
      </div>

      {/* Stats */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
          gap: '16px',
          marginBottom: '32px',
        }}
      >
        <StatCard label="In Queue" value={queue.length} color={statusColors.pending} />
        <StatCard label="Awaiting Review" value={awaitingReview} color={statusColors.awaiting_review} />
        <StatCard label="Completed" value={completed} color={statusColors.completed} />
        <StatCard label="Failed" value={failed} color={statusColors.failed} />
      </div>

      {/* Recent activity */}
      <h3 style={{ marginBottom: '16px' }}>Recent Activity</h3>
      {queue.length === 0 ? (
        <p style={{ color: theme.color.muted }}>
          No activity yet. Configure watch folders in Settings and run a scan.
        </p>
      ) : (
        <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Filename</th>
              <th>Status</th>
              <th>Method</th>
            </tr>
          </thead>
          <tbody>
            {queue.slice(0, 10).map((job) => (
              <tr key={job.id}>
                <td>{job.original_filename}</td>
                <td>
                  <StatusBadge status={job.status} />
                </td>
                <td>{job.detection_method || '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </div>
  )
}
