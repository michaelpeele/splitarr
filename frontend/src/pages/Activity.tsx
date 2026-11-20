import Icon, { type IconName } from '../components/atoms/Icon';

const events: Array<{ time: string; icon: IconName; type: string; detail: string }> = [
  { time: '12:04', icon: 'scan', type: 'Scan', detail: 'Alpha Station · 12 files queued (placeholder)' },
  { time: '11:58', icon: 'candidate', type: 'Candidate', detail: 'Beacon Hill marked pending metadata build' },
  { time: '11:42', icon: 'check', type: 'Review', detail: 'City Lights S01E02 approved (placeholder)' },
  { time: '11:20', icon: 'eye', type: 'Library', detail: 'Harbor Lights hidden from library view' },
];

export default function Activity() {
  return (
    <div className="page">
      <div className="page-header">
        <h2>Activity</h2>
        <span className="live-badge"><span className="live-dot" /> Live (placeholder)</span>
      </div>

      <section className="panel progress-card">
        <div className="section-title">
          <Icon name="scan" size={18} color="#2e7d32" />
          <h3>Library scan</h3>
        </div>
        <div className="progress-meta">
          <span className="muted tiny">idle</span>
          <span className="muted tiny">0 / 0 files</span>
        </div>
        <div className="progress-track"><div className="progress-fill" /></div>
      </section>

      <section className="panel activity-section">
        <div className="activity-toolbar">
          <label className="muted tiny" htmlFor="activity-filter">Category</label>
          <select id="activity-filter" defaultValue="all">
            <option value="all">All</option>
            <option value="scan">Scan</option>
            <option value="review">Review</option>
            <option value="library">Library</option>
          </select>
          <button className="ghost" type="button"><Icon name="scan" size={12} /> Refresh</button>
        </div>

        <div className="event-list">
          {events.map((event) => (
            <div className="event-row" key={`${event.time}-${event.type}`}>
              <span className="muted tiny">{event.time}</span>
              <Icon name={event.icon} size={14} color="#999" />
              <strong>{event.type}</strong>
              <span className="muted tiny">{event.detail}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
