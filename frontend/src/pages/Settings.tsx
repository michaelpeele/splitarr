import { useState } from 'react';
import Icon from '../components/atoms/Icon';
import ShellCard from '../components/molecules/ShellCard';
import { useLibrary } from '../context/LibraryContext';

export default function Settings() {
  const {
    libraries,
    selectedLibraryId,
    selectedLibrary,
    roots,
    error,
    selectLibrary,
    syncLibrary,
    createLibrary,
    deleteLibrary,
    addRoot,
    deleteRoot,
  } = useLibrary();
  const [newLibrary, setNewLibrary] = useState('');
  const [newRoot, setNewRoot] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    setNotice('')
    try {
      await action()
    } finally {
      setBusy(false)
    }
  }

  const handleCreateLibrary = () => {
    const name = newLibrary.trim()
    if (!name || busy) return
    void run(async () => {
      const created = await createLibrary(name)
      if (created) {
        setNewLibrary('')
        setNotice(`Library "${created.name}" created.`)
      }
    })
  }

  const handleDeleteLibrary = () => {
    if (!selectedLibrary || busy) return
    if (!window.confirm(`Delete library "${selectedLibrary.name}"?`)) return
    void run(async () => {
      const deleted = await deleteLibrary(selectedLibrary.id)
      if (deleted) setNotice('Library deleted.')
    })
  }

  const handleAddRoot = () => {
    const path = newRoot.trim()
    if (!path || !selectedLibraryId || busy) return
    void run(async () => {
      const created = await addRoot(selectedLibraryId, path)
      if (created) {
        setNewRoot('')
        setNotice('Include root added.')
      }
    })
  }

  const handleSync = () => {
    if (!selectedLibraryId || busy) return
    void run(async () => {
      const result = await syncLibrary()
      if (result) {
        setNotice(`Sync complete · ${result.synced} staged · ${result.hidden} hidden.`)
      }
    })
  }

  return (
    <div className="page">
      <div className="page-header">
        <h2>Settings</h2>
        <p className="muted">Local metadata libraries · TV only</p>
      </div>

      {error && (
        <div className="error-banner" role="alert">
          <Icon name="close" size={13} /> {error}
        </div>
      )}
      {notice && <div className="notice-banner"><Icon name="check" size={13} /> {notice}</div>}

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

      <section className="panel settings-section">
        <div className="section-title">
          <Icon name="folder" size={18} color="#2e7d32" />
          <h3>Library metadata</h3>
        </div>
        <p className="muted tiny">
          TV only. The TMDB key is read from the server environment; it is not stored in the UI.
          Include roots define what a library scan may read. Hides apply only after Sync.
        </p>

        <div className="admin-grid">
          <div className="admin-block">
            <h4 className="group-title">Create library</h4>
            <div className="admin-form">
              <input
                value={newLibrary}
                onChange={(event) => setNewLibrary(event.target.value)}
                placeholder="Library name"
                aria-label="New library name"
              />
              <button className="ghost" type="button" onClick={handleCreateLibrary} disabled={busy || !newLibrary.trim()}>
                <Icon name="plus" size={12} /> Add
              </button>
            </div>
          </div>

          <div className="admin-block">
            <h4 className="group-title">Selected library</h4>
            <div className="admin-form">
              <select
                value={selectedLibraryId ?? ''}
                onChange={(event) => selectLibrary(Number(event.target.value))}
                disabled={libraries.length === 0}
                aria-label="Selected library"
              >
                {libraries.length === 0 && <option value="">No libraries</option>}
                {libraries.map((library) => (
                  <option key={library.id} value={library.id}>{library.name}</option>
                ))}
              </select>
              <button className="danger" type="button" onClick={handleDeleteLibrary} disabled={busy || !selectedLibrary}>
                <Icon name="trash" size={12} /> Delete
              </button>
              <button className="ghost" type="button" onClick={handleSync} disabled={busy || !selectedLibraryId}>
                <Icon name="sync" size={12} /> Sync
              </button>
            </div>
          </div>
        </div>

        <div className="admin-block root-block">
          <h4 className="group-title">Include-only roots</h4>
          <div className="admin-form">
            <input
              value={newRoot}
              onChange={(event) => setNewRoot(event.target.value)}
              placeholder="/path/to/tv"
              aria-label="New include root path"
              disabled={!selectedLibraryId}
            />
            <button className="ghost" type="button" onClick={handleAddRoot} disabled={busy || !selectedLibraryId || !newRoot.trim()}>
              <Icon name="plus" size={12} /> Add root
            </button>
          </div>
          <div className="admin-list">
            {roots.length === 0 ? (
              <p className="muted tiny">No include roots for this library.</p>
            ) : (
              roots.map((root) => (
                <div className="admin-row" key={root.id}>
                  <Icon name="folder" size={13} />
                  <span className="admin-path" title={root.path}>{root.path}</span>
                  <button
                    className="icon-button action-hide"
                    type="button"
                    onClick={() =>
                      void run(async () => {
                        const removed = await deleteRoot(root.libraryId, root.id)
                        if (removed) setNotice('Root deleted.')
                      })
                    }
                    disabled={busy}
                    aria-label={`Delete root ${root.path}`}
                    title="Delete root"
                  >
                    <Icon name="trash" size={13} />
                  </button>
                </div>
              ))
            )}
          </div>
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
