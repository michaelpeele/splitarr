import { useMemo, useState } from 'react';
import Icon from '../components/atoms/Icon';
import LibraryCard from '../components/molecules/LibraryCard';
import ViewDropdown, { type LibraryView } from '../components/molecules/ViewDropdown';
import { useMockLibrary } from '../context/MockLibraryContext';

export default function Library() {
  const { shows } = useMockLibrary();
  const [view, setView] = useState<LibraryView>('candidates');
  const [query, setQuery] = useState('');

  const visible = useMemo(() => {
    const term = query.trim().toLowerCase();
    return shows.filter((show) => {
      if (view === 'hidden' && !show.hidden) return false;
      if (view !== 'hidden' && show.hidden) return false;
      if (view === 'candidates' && show.candidate === 'off') return false;
      if (term && !`${show.title} ${show.genre}`.toLowerCase().includes(term)) return false;
      return true;
    });
  }, [shows, view, query]);

  const groups = useMemo(() => {
    const result: Record<string, typeof visible> = {};
    visible.forEach((show) => {
      const letter = show.title.charAt(0).toUpperCase();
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

  return (
    <div className="page">
      <div className="page-header">
        <h2>Library</h2>
        <p className="muted">TV shows · placeholder library data</p>
      </div>

      <div className="library-toolbar">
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
        <button className="ghost" type="button"><Icon name="scan" size={12} /> Scan</button>
        <span className="muted tiny toolbar-hint">TV only</span>
      </div>

      {visible.length === 0 ? (
        <div className="empty-state panel">{emptyText}</div>
      ) : (
        <div className="library-columns">
          <div>
            {query ? (
              <div className="poster-grid">
                {visible.map((show) => <LibraryCard key={show.id} show={show} />)}
              </div>
            ) : (
              groups.map(([letter, items]) => (
                <section key={letter}>
                  <h3 className="group-title">{letter}</h3>
                  <div className="poster-grid">
                    {items.map((show) => <LibraryCard key={show.id} show={show} />)}
                  </div>
                </section>
              ))
            )}
          </div>

          {view === 'hidden' ? (
            <aside>
              <h3 className="group-title">HIDDEN ONLY</h3>
              <div className="hidden-grid">
                {visible.map((show) => <LibraryCard key={show.id} show={show} />)}
              </div>
            </aside>
          ) : (
            <aside className="panel">
              <h3 className="group-title">Candidate states</h3>
              <p className="muted tiny">Frames icon: gray off, yellow pending build, green ready.</p>
              <p className="muted tiny">Eye hides a show. Hidden view uses red eye-off to unhide.</p>
            </aside>
          )}
        </div>
      )}

      <p className="library-note">
        All excludes hidden · Candidates can also appear in All · Hidden is unhide-only
      </p>
    </div>
  );
}
