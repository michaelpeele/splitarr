import { useEffect, useState } from 'react'
import { api } from '../api/client'
import StatusBadge from '../components/StatusBadge'

export default function Dashboard() {
  const [queue, setQueue] = useState<any[]>([])
  const [scanId, setScanId] = useState<number | null>(null)
  const [scanProgress, setScanProgress] = useState<any>(null)

  useEffect(() => {
    api.getQueue().then(setQueue).catch(console.error)
  }, [])

  useEffect(() => {
    if (!scanId) return
    const poll = setInterval(async () => {
      try {
        const progress = await api.getScan(scanId)
        setScanProgress(progress)
        if (progress.status === 'completed' || progress.status === 'failed') {
          clearInterval(poll)
          // Refresh queue after scan
          api.getQueue().then(setQueue).catch(console.error)
        }
      } catch (err) {
        console.error(err)
        clearInterval(poll)
      }
    }, 1000)
    return () => clearInterval(poll)
  }, [scanId])

  const handleScan = async () => {
    try {
      const result = await api.startScan()
      setScanId(result.scan_id)
      setScanProgress({ status: 'started', processed_files: 0, total_files: 0 })
    } catch (err) {
      console.error(err)
    }
  }

  const awaitingReview = queue.filter(j => j.status === 'awaiting_review').length
  const completed = queue.filter(j => j.status === 'completed').length
  const failed = queue.filter(j => j.status === 'failed').length

  return (
    <div>
      <h2 style={{ marginBottom: '24px' }}>Dashboard</h2>

      {/* Scan button */}
      <div style={{ marginBottom: '24px' }}>
        <button onClick={handleScan} disabled={!!scanProgress}>
          {scanProgress ? 'Scanning...' : 'Scan Watch Folders'}
        </button>
        {scanProgress && (
          <div style={{ marginTop: '12px', background: '#1a1a1a', padding: '16px', borderRadius: '6px' }}>
            <div style={{ marginBottom: '8px' }}>
              Status: <StatusBadge status={scanProgress.status} />
            </div>
            {scanProgress.total_files > 0 && (
              <>
                <div style={{ marginBottom: '8px' }}>
                  {scanProgress.processed_files} / {scanProgress.total_files} files
                </div>
                <div style={{
                  background: '#333',
                  borderRadius: '4px',
                  height: '8px',
                  overflow: 'hidden',
                }}>
                  <div style={{
                    background: '#2e7d32',
                    height: '100%',
                    width: `${(scanProgress.processed_files / scanProgress.total_files) * 100}%`,
                    transition: 'width 0.3s',
                  }} />
                </div>
              </>
            )}
          </div>
        )}
      </div>

      {/* Stats */}
      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
        gap: '16px',
        marginBottom: '32px',
      }}>
        <StatCard label="In Queue" value={queue.length} color="#888" />
        <StatCard label="Awaiting Review" value={awaitingReview} color="#ff9800" />
        <StatCard label="Completed" value={completed} color="#4caf50" />
        <StatCard label="Failed" value={failed} color="#f44336" />
      </div>

      {/* Recent activity */}
      <h3 style={{ marginBottom: '16px' }}>Recent Activity</h3>
      {queue.length === 0 ? (
        <p style={{ color: '#999' }}>No activity yet. Configure watch folders in Settings and run a scan.</p>
      ) : (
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
                <td><StatusBadge status={job.status} /></td>
                <td>{job.detection_method || '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

function StatCard({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div style={{
      background: '#1a1a1a',
      borderLeft: `4px solid ${color}`,
      padding: '20px',
      borderRadius: '6px',
    }}>
      <div style={{ fontSize: '2rem', fontWeight: 'bold', color: '#fff' }}>{value}</div>
      <div style={{ color: '#999', fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
        {label}
      </div>
    </div>
  )
}
