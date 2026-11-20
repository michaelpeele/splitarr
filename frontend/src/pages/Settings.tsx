import Icon from '../components/atoms/Icon';
import ShellCard from '../components/molecules/ShellCard';

export default function Settings() {
  return (
    <div className="page">
      <div className="page-header">
        <h2>Settings</h2>
        <p className="muted">Static UI shells · placeholder state</p>
      </div>

      <section className="panel settings-section">
        <div className="section-title">
          <Icon name="plex" size={18} color="#2e7d32" />
          <h3>Plex OAuth</h3>
        </div>
        <p className="muted tiny">Connect Plex to enable library integration later.</p>
        <div className="plex-status">
          <span className="status-chip muted-chip">Not connected (placeholder)</span>
          <button className="primary" type="button">Connect to Plex</button>
        </div>
      </section>

      <div className="shell-grid">
        <ShellCard to="/updates" icon="updates" title="Updates" description="Version status and release notes (UI shell)" />
        <ShellCard to="/activity" icon="activity" title="Activity" description="Recent events and scan progress (UI shell)" />
        <ShellCard to="/log" icon="log" title="Log" description="Log viewer and filters (UI shell)" />
      </div>
    </div>
  );
}
