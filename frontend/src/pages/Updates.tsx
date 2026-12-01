import Icon from '../components/atoms/Icon';

const notes = [
  { version: '0.3.0', title: 'Auto-split is opt-in', body: 'Accepted split points are now advisory: splitting starts only for shows set to Always split or when auto-split is switched on, and a deploy no longer drains the pending queue.' },
  { version: '0.2.0', title: 'Review workspace and mobile layouts', body: 'Tabbed review queue, compact phone and iPad layouts, and refresh-safe installed-app updates.' },
  { version: '0.1.0', title: 'Phase 1 baseline', body: 'Sandbox verification and core split workflow.' },
];

export default function Updates() {
  return (
    <div className="page">
      <div className="page-header">
        <h2>Updates</h2>
        <p className="muted">Release status · placeholder data</p>
      </div>

      <section className="panel settings-section">
        <div className="section-title">
          <Icon name="updates" size={18} color="#2e7d32" />
          <h3>Current version</h3>
        </div>
        <div className="update-current">
          <strong>0.3.0</strong>
          <span className="status-chip muted-chip">Up to date</span>
          <button className="primary" type="button">Check for updates</button>
        </div>
        <p className="muted tiny">Update checks are not wired in this pass.</p>
      </section>

      <section className="panel settings-section">
        <div className="section-title">
          <Icon name="log" size={18} />
          <h3>Release notes</h3>
        </div>
        <div className="note-list">
          {notes.map((note) => (
            <article className="note-row" key={note.version}>
              <strong>{note.version}</strong>
              <span>{note.title}</span>
              <p className="muted tiny">{note.body}</p>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
