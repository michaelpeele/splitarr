import Icon from '../components/atoms/Icon';

const rows = [
  { time: '12:04:18', level: 'INFO', message: 'UI placeholder log loaded' },
  { time: '12:04:17', level: 'DEBUG', message: 'Candidate filter set to pending' },
  { time: '11:58:02', level: 'INFO', message: 'Show hidden: Harbor Lights (placeholder)' },
  { time: '11:42:39', level: 'WARN', message: 'Potential double flag: City Lights S01E02' },
];

export default function Log() {
  return (
    <div className="page">
      <div className="page-header">
        <h2>Log</h2>
        <p className="muted">Static log shell · placeholder data</p>
      </div>

      <section className="panel log-toolbar">
        <button className="ghost" type="button"><Icon name="scan" size={12} /> Refresh</button>
        <button className="ghost" type="button"><Icon name="activity" size={12} /> Monitor live</button>
        <select defaultValue="all" aria-label="Level">
          <option value="all">All levels</option>
          <option value="info">Info</option>
          <option value="warn">Warn</option>
          <option value="debug">Debug</option>
        </select>
        <select defaultValue="7" aria-label="Retention">
          <option value="7">7 days</option>
          <option value="30">30 days</option>
        </select>
        <button className="ghost" type="button">Save</button>
      </section>

      <div className="debug-warning">
        <Icon name="activity" size={14} color="#ff9800" />
        Debug entries are shown in this placeholder view.
      </div>

      <section className="panel log-table-wrap">
        <table className="log-table">
          <thead>
            <tr><th>Time</th><th>Level</th><th>Message</th></tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.time}-${row.message}`}>
                <td>{row.time}</td>
                <td className={`log-level level-${row.level.toLowerCase()}`}>{row.level}</td>
                <td>{row.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
