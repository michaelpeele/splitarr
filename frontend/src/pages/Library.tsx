import { useMemo, useState } from 'react';
import Icon from '../components/atoms/Icon';
import LibraryCard from '../components/molecules/LibraryCard';
import ViewDropdown, { type LibraryView } from '../components/molecules/ViewDropdown';
import { useLibrary } from '../context/LibraryContext';
import type { Show } from '../data/library';

export default function Library() {
  const {
    shows,
    libraries,
    selectedLibraryId,
    selectedLibrary,
    scan,
    loading,
    error,
    selectLibrary,
    startScan,
    startScopedScan,
    syncLibrary,
    refresh,
  } = useLibrary();
  const [view, setView] = useState<LibraryView>('candidates');
  const [query, setQuery] = useState('');
  const [busy, setBusy] = useState(false);
  const [showScanBusy, setShowScanBusy] = useState<string | null>(null);

  const pendingHideCount = shows.filter((show) => show.pendingHide).length;

  const visible = useMemo(() => {
    const term = query.trim().toLowerCase();
    return shows.filter((show) => {
      if (view === 'hidden' && !show.hidden) return false;
      if (view !== 'hidden' && show.hidden) return false;
      if (view === 'candidates' && show.candidate === 'off' && !show.pendingHide) return false;
      if (term && !`${show.title} ${show.genre}`.toLowerCase().includes(term)) return false;
      return true;
    });
  }, [shows, view, query]);

  const groups = useMemo(() => {
    const result: Record<string, typeof visible> = {};
    visible.forEach((show) => {
      const letter = show.title.charAt(0).toUpperCase() || '#';
      (result[letter] ||= []).push(show);
    });
    return Object.entries(result).sort(([a], [b]) => a.localeCompare(b));
  }, [visible]);

  const emptyText =
    view === 'candidates'
      ? 'No split candidates yet. Add a show with the frames icon.'
      : view === 'hidden'
        ? 'No hidden shows.'
        : 'No shows match this view.';

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await action();
    } finally {
      setBusy(false);
    }
  };

  const scanShow = async (show: Show) => {
    setShowScanBusy(show.id);
    try {
      await startScopedScan('show', show.id, selectedLibraryId ?? 0);
    } catch {
      // Context error banner shows the status-prefixed message.
    } finally {
      setShowScanBusy(null);
    }
  };

  return (
    <div className="page">
      <div className="page-header">
        <h2>Library</h2>
        <p className="muted">
          TV shows · {selectedLibrary?.name ?? 'no library selected'}
        </p>
        {pendingHideCount > 0 && (
          <span className="pending-hide-count" title="Hides waiting for Sync">
            <Icon name="eye" size={12} /> {pendingHideCount} hide pending
          </span>
        )}
      </div>

      {error && (
        <div className="error-banner" role="alert">
          <Icon name="close" size={13} />
          <span>{error}</span>
          <button className="text-button" type="button" onClick={() => run(refresh)}>Retry</button>
        </div>
      )}

      <div className="library-toolbar">
        <label className="library-select">
          <Icon name="book" size={12} />
          <select
            value={selectedLibraryId ?? ''}
            onChange={(event) => selectLibrary(Number(event.target.value))}
            disabled={libraries.length === 0}
            aria-label="Select library"
          >
            {libraries.length === 0 && <option value="">No libraries</option>}
            {libraries.map((library) => (
              <option key={library.id} value={library.id}>{library.name}</option>
            ))}
          </select>
        </label>
        <ViewDropdown value={view} onChange={setView} />
        <label className="search-field">
          <Icon name="search" size={14} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search shows…"
            aria-label="Search shows"
          />
        </label>
        <button
          className="ghost"
          type="button"
          disabled={busy || !selectedLibraryId || scan?.active}
          onClick={() => run(startScan)}
          title={scan?.active ? `Scan ${scan.status}` : 'Scan selected library'}
        >
          <Icon name="scan" size={12} /> {scan?.active ? 'Scanning' : 'Scan'}
        </button>
        <button
          className="ghost"
          type="button"
          disabled={busy || !selectedLibraryId}
          onClick={() => run(syncLibrary)}
          title="Apply pending hides"
        >
          <Icon name="sync" size={12} /> Sync
        </button>
        <span className="muted tiny toolbar-hint">TV only</span>
      </div>

      {loading && <div className="loading-state panel">Loading library…</div>}

      {!loading && visible.length === 0 ? (
        <div className="empty-state panel">{error ? 'Could not load shows.' : emptyText}</div>
      ) : !loading ? (
        <div className="library-columns">
          <div>
            {query ? (
              <div className="poster-grid">
                {visible.map((show) => <LibraryCard
                  key={show.id}
                  show={show}
                  scanning={showScanBusy === show.id}
                  onScan={(item) => scanShow(item)}
                />)}
              </div>
            ) : (
              groups.map(([letter, items]) => (
                <section key={letter}>
                  <h3 className="group-title">{letter}</h3>
                  <div className="poster-grid">
                    {items.map((show) => <LibraryCard
                      key={show.id}
                      show={show}
                      scanning={showScanBusy === show.id}
                      onScan={(item) => scanShow(item)}
                    />)}
                  </div>
                </section>
              ))
            )}
          </div>

          {view === 'hidden' ? (
            <aside>
              <h3 className="group-title">HIDDEN ONLY</h3>
              <div className="hidden-grid">
                {visible.map((show) => <LibraryCard
                  key={show.id}
                  show={show}
                  scanning={showScanBusy === show.id}
                  onScan={(item) => scanShow(item)}
                />)}
              </div>
            </aside>
          ) : (
            <aside className="panel">
              <h3 className="group-title">Candidate states</h3>
              <p className="muted tiny">Frames icon: gray off, yellow pending build, green ready.</p>
              <p className="muted tiny">Eye hides a show. Hidden view uses red eye-off to unhide.</p>
              {pendingHideCount > 0 && (
                <p className="muted tiny">Hide pending shows stay visible until Sync applies them.</p>
              )}
            </aside>
          )}
        </div>
      ) : null}

      <p className="library-note">
        All excludes hidden · Candidates can also appear in All · Hidden is unhide-only
      </p>
    </div>
  );
}
