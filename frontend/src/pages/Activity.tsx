import { useMemo, useState } from 'react';
import Icon, { type IconName } from '../components/atoms/Icon';
import { useLibrary } from '../context/LibraryContext';

type Category = 'all' | 'scan' | 'review' | 'library'

interface ActivityRow {
  id: string
  time: string
  icon: IconName
  type: string
  detail: string
  category: Exclude<Category, 'all'>
}

function shortTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

export default function Activity() {
  const { shows, selectedLibrary, scan, loading, error, refresh, stopScan } = useLibrary();
  const [filter, setFilter] = useState<Category>('all');

  const rows = useMemo<ActivityRow[]>(() => {
    const result: ActivityRow[] = []
    if (scan) {
      result.push({
        id: `scan-${scan.id}`,
        time: 'live',
        icon: 'scan',
        type: 'Scan',
        detail: `${scan.status} · ${scan.processedFiles}/${scan.totalFiles} files${
          scan.currentFile ? ` · ${scan.currentFile}` : ''
        }`,
        category: 'scan',
      })
      if (scan.errorMessage) {
        result.push({
          id: `scan-error-${scan.id}`,
          time: 'live',
          icon: 'close',
          type: 'Scan',
          detail: scan.errorMessage,
          category: 'scan',
        })
      }
    }

    shows.forEach((show) => {
      const time = shortTime(show.syncedAt)
      if (show.candidate !== 'off') {
        result.push({
          id: `${show.id}-candidate`,
          time,
          icon: 'candidate',
          type: 'Candidate',
          detail: `${show.title} · ${show.candidate}`,
          category: 'library',
        })
      }
      if (show.pendingHide) {
        result.push({
          id: `${show.id}-pending-hide`,
          time,
          icon: 'eye',
          type: 'Library',
          detail: `${show.title} · hide pending Sync`,
          category: 'library',
        })
      }
      if (show.hidden) {
        result.push({
          id: `${show.id}-hidden`,
          time,
          icon: 'eyeOff',
          type: 'Library',
          detail: `${show.title} · hidden from library view`,
          category: 'library',
        })
      }
      if (show.approved) {
        result.push({
          id: `${show.id}-approved`,
          time,
          icon: 'check',
          type: 'Review',
          detail: `${show.title} · approved`,
          category: 'review',
        })
      }
    })

    return result
  }, [scan, shows])

  const visible = filter === 'all' ? rows : rows.filter((row) => row.category === filter)
  const progress = scan?.progress ?? 0

  return (
    <div className="page">
      <div className="page-header">
        <h2>Activity</h2>
        <span className="live-badge">
          <span className="live-dot" /> Live · {selectedLibrary?.name ?? 'no library'}
        </span>
      </div>

      {error && (
        <div className="error-banner" role="alert">
          <Icon name="close" size={13} /> {error}
        </div>
      )}

      <section className="panel progress-card">
        <div className="section-title">
          <Icon name="scan" size={18} color="#2e7d32" />
          <h3>Library scan</h3>
          {scan?.active && (
            <button className="ghost stop-button" type="button" onClick={() => void stopScan()}>
              <Icon name="close" size={12} /> Stop
            </button>
          )}
        </div>
        <div className="progress-meta">
          <span className="muted tiny">{scan ? scan.status : 'idle'}</span>
          <span className="muted tiny">
            {scan?.processedFiles ?? 0} / {scan?.totalFiles ?? 0} files
          </span>
        </div>
        <div className="progress-track">
          <div className="progress-fill" style={{ width: `${progress}%` }} />
        </div>
        {scan?.currentFile && <p className="muted tiny scan-current">{scan.currentFile}</p>}
      </section>

      <section className="panel activity-section">
        <div className="activity-toolbar">
          <label className="muted tiny" htmlFor="activity-filter">Category</label>
          <select
            id="activity-filter"
            value={filter}
            onChange={(event) => setFilter(event.target.value as Category)}
          >
            <option value="all">All</option>
            <option value="scan">Scan</option>
            <option value="review">Review</option>
            <option value="library">Library</option>
          </select>
          <button className="ghost" type="button" onClick={() => void refresh()} disabled={loading}>
            <Icon name="sync" size={12} /> Refresh
          </button>
        </div>

        {loading ? (
          <div className="loading-state">Loading activity…</div>
        ) : visible.length === 0 ? (
          <div className="empty-state tiny">No activity for this library yet.</div>
        ) : (
          <div className="event-list">
            {visible.map((row) => (
              <div className="event-row" key={row.id}>
                <span className="muted tiny">{row.time}</span>
                <Icon name={row.icon} size={14} color="#999" />
                <strong>{row.type}</strong>
                <span className="muted tiny">{row.detail}</span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
