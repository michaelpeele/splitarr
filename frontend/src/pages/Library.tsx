import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import FilterSelect from '../components/atoms/FilterSelect';
import Icon from '../components/atoms/Icon';
import LibraryCard from '../components/molecules/LibraryCard';
import { useLibrary } from '../context/LibraryContext';
import { posterUrl, type Show } from '../data/library';

type LibraryView = 'all' | 'candidates' | 'unmarked' | 'hidden';

const SEARCH_DEBOUNCE_MS = 1250;

const PAGE_SIZE = 60;

function groupLetter(show: Show): string {
  return show.title.charAt(0).toUpperCase() || '#';
}

function normalizeShowTitle(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
}

// The scan reports a media path; its parent of "Season N" is the show folder.
function showForScanPath(path: string | null | undefined, shows: Show[]): Show | undefined {
  if (!path) return undefined;
  const parts = path.split(/[\\/]/);
  const seasonIndex = parts.findIndex((part) => /^season\s*\d+/i.test(part));
  const folder = seasonIndex > 0 ? parts[seasonIndex - 1] : '';
  const wanted = normalizeShowTitle(folder);
  if (!wanted) return undefined;
  return shows.find((show) => normalizeShowTitle(show.title) === wanted);
}

interface ScanFlyer {
  key: string;
  showId: string;
  title: string;
  poster: string;
  top: number;
  delay: number;
}

const VIEW_OPTIONS = [
  { value: 'candidates', label: 'Candidates' },
  { value: 'unmarked', label: 'Unmarked' },
  { value: 'hidden', label: 'Hidden' },
];

const RATING_OPTIONS = [
  { value: '8', label: '8.0+' },
  { value: '7', label: '7.0+' },
  { value: '6', label: '6.0+' },
];

const DECADE_OPTIONS = [
  { value: '2020', label: '2020s' },
  { value: '2010', label: '2010s' },
  { value: '2000', label: '2000s' },
  { value: '1990', label: '1990s' },
  { value: 'pre1990', label: 'Pre-1990' },
];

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
    startProbe,
    startScopedScan,
    syncLibrary,
    stopScan,
    refresh,
  } = useLibrary();
  const [view, setView] = useState<LibraryView>('all');
  const [rating, setRating] = useState<string | null>(null);
  const [decade, setDecade] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [filtersHidden, setFiltersHidden] = useState(false);
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [showScanBusy, setShowScanBusy] = useState<string | null>(null);
  const [flyers, setFlyers] = useState<ScanFlyer[]>([]);
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [activeLetter, setActiveLetter] = useState<string | null>(null);
  const [pendingLetter, setPendingLetter] = useState<string | null>(null);
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const lastPostersRef = useRef<Map<string, string | null>>(new Map());
  const flyerInitRef = useRef(false);
  const flyerSeqRef = useRef(0);
  const lastFlyerShowRef = useRef<string | null>(null);

  // Curatarr's grid debounces search by 1250 ms before it queries.
  useEffect(() => {
    const handle = window.setTimeout(() => setQuery(search), SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(handle);
  }, [search]);

  // While a scan runs, every refreshed show whose artwork just arrived flies
  // through the progress card, mirroring how the grid fills in behind it.
  useEffect(() => {
    const next = new Map(shows.map((show) => [show.id, show.posterPath]));
    if (!flyerInitRef.current) {
      flyerInitRef.current = true;
      lastPostersRef.current = next;
      return;
    }
    const previous = lastPostersRef.current;
    lastPostersRef.current = next;
    if (!scan?.active) return;
    const fresh = shows.filter(
      (show) => Boolean(show.posterPath) && previous.get(show.id) !== show.posterPath,
    );
    let flyerShows = fresh.slice(0, 8);
    if (flyerShows.length === 0) {
      // Most rescans update shows whose poster is already cached, so keep the
      // strip moving with the show currently being scanned instead of going idle.
      const withPoster = shows.filter((show) => Boolean(show.posterPath));
      if (withPoster.length === 0) return;
      const current = showForScanPath(scan?.currentFile, shows);
      const cursor = (scan?.processedFiles ?? 0) + flyerSeqRef.current;
      const fallback =
        current && current.posterPath && current.id !== lastFlyerShowRef.current
          ? current
          : withPoster[cursor % withPoster.length];
      if (!fallback.posterPath) return;
      lastFlyerShowRef.current = fallback.id;
      flyerShows = [fallback];
    }
    const batch = flyerShows.map((show, index) => {
      flyerSeqRef.current += 1;
      return {
        key: `${show.id}-${flyerSeqRef.current}`,
        showId: show.id,
        title: show.title,
        poster: posterUrl(show.posterPath, 'w92') ?? '',
        top: 10,
        delay: flyerShows.length > 1 ? index * 1.5 : 0,
      };
    });
    setFlyers((current) => [...current, ...batch].slice(-16));
  }, [shows, scan?.active]);

  const pendingHideCount = shows.filter((show) => show.pendingHide).length;

  // The metadata pass finishes before runtime probing, so processed == total
  // still means work is happening. Name the stage instead of showing 100%.
  const findingFiles = Boolean(scan?.active && scan.processedFiles === 0)
  const scanStage =
    scan?.active && scan.processedFiles >= scan.totalFiles && scan.totalFiles > 0
      ? scan.status === 'running'
        ? 'probing runtimes'
        : scan.status
      : findingFiles
        ? 'finding files'
        : scan?.status === 'pending'
          ? 'starting'
          : scan?.status;

  const visible = useMemo(() => {
    const term = query.trim().toLowerCase();
    const minRating = rating ? Number(rating) : null;
    return shows.filter((show) => {
      if (view === 'hidden' && !show.hidden) return false;
      if (view !== 'hidden' && show.hidden) return false;
      if (view === 'candidates' && show.candidate === 'off') return false;
      if (view === 'unmarked' && (show.candidate !== 'off' || show.approved || show.pendingHide)) {
        return false;
      }
      if (minRating !== null && (show.voteAverage ?? 0) < minRating) return false;
      if (decade === 'pre1990') {
        if (!show.year || show.year >= 1990) return false;
      } else if (decade !== null) {
        const start = Number(decade);
        if (!show.year || show.year < start || show.year >= start + 10) return false;
      }
      if (term && !`${show.title} ${show.genre}`.toLowerCase().includes(term)) return false;
      return true;
    });
  }, [shows, view, query, rating, decade]);

  const groups = useMemo(() => {
    const result: Record<string, typeof visible> = {};
    visible.forEach((show) => {
      (result[groupLetter(show)] ||= []).push(show);
    });
    return Object.entries(result).sort(([a], [b]) => a.localeCompare(b));
  }, [visible]);

  // Render the grid in pages so a large library does not mount every poster at
  // once. Filters still run over the full set before paging.
  const pagedVisible = useMemo(() => visible.slice(0, limit), [visible, limit]);
  const pagedGroups = useMemo(() => {
    let remaining = limit;
    return groups
      .map(([letter, items]) => {
        if (remaining <= 0) return [letter, [] as Show[]] as const;
        const slice = items.slice(0, remaining);
        remaining -= slice.length;
        return [letter, slice] as const;
      })
      .filter(([, items]) => items.length > 0);
  }, [groups, limit]);

  useEffect(() => {
    setLimit(PAGE_SIZE);
    setActiveLetter(null);
    setPendingLetter(null);
  }, [query, view, rating, decade, selectedLibraryId]);

  useEffect(() => {
    const node = sentinelRef.current;
    if (!node) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setLimit((current) => current + PAGE_SIZE);
        }
      },
      { rootMargin: '400px' },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [limit, visible.length]);

  useEffect(() => {
    if (!pendingLetter) return;
    const node = document.getElementById(`letter-${pendingLetter}`);
    if (!node) return;
    node.scrollIntoView({ behavior: 'smooth', block: 'start' });
    setPendingLetter(null);
  }, [pendingLetter, pagedGroups]);

  const jumpToLetter = (letter: string) => {
    setActiveLetter(letter);
    const index = visible.findIndex((show) => groupLetter(show) === letter);
    if (index >= limit) setLimit(index + PAGE_SIZE);
    setPendingLetter(letter);
  };

  const activeFilterCount =
    (view === 'all' ? 0 : 1) + (rating ? 1 : 0) + (decade ? 1 : 0) + (search.trim() ? 1 : 0);

  const clearFilters = () => {
    setView('all');
    setRating(null);
    setDecade(null);
    setSearch('');
    setQuery('');
  };

  const emptyText =
    view === 'candidates'
      ? 'No candidates yet. Mark a show with the frames icon to add it here.'
      : view === 'unmarked'
        ? 'No unmarked shows match these filters.'
        : view === 'hidden'
          ? 'No hidden shows.'
          : 'No shows match these filters.';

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

      <div className={`library-toolbar${filtersHidden ? ' is-filters-hidden' : ''}`}>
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

        <button
          className="filter-toggle"
          type="button"
          onClick={() => {
            setFiltersHidden(false);
            setMobileFiltersOpen((open) => !open);
          }}
          aria-expanded={mobileFiltersOpen}
          aria-controls="library-filters"
        >
          Filters{activeFilterCount > 0 ? ` (${activeFilterCount})` : ''}
          <span className="filter-toggle-chevron">
            <Icon name="down" size={12} />
          </span>
        </button>

        {filtersHidden ? (
          <button
            className="text-button desktop-only"
            type="button"
            onClick={() => setFiltersHidden(false)}
            aria-expanded={false}
          >
            Show{activeFilterCount > 0 ? ` (${activeFilterCount} active)` : ''}
          </button>
        ) : (
          <div
            id="library-filters"
            className={`filter-fields${mobileFiltersOpen ? ' is-open' : ''}`}
          >
            <span className="muted tiny filter-label desktop-only">Filter:</span>
            <FilterSelect
              ariaLabel="Filter by view"
              allLabel="All TV Shows"
              value={view === 'all' ? null : view}
              options={VIEW_OPTIONS}
              onChange={(next) => setView((next as LibraryView) ?? 'all')}
            />
            <FilterSelect
              ariaLabel="Filter by rating"
              allLabel="All Ratings"
              value={rating}
              options={RATING_OPTIONS}
              onChange={setRating}
            />
            <FilterSelect
              ariaLabel="Filter by decade"
              allLabel="All Decades"
              value={decade}
              options={DECADE_OPTIONS}
              onChange={setDecade}
            />
            <button
              className="text-button filter-clear"
              type="button"
              onClick={clearFilters}
              disabled={activeFilterCount === 0}
            >
              Clear
            </button>
            <button
              className="text-button desktop-only"
              type="button"
              onClick={() => setFiltersHidden(true)}
              aria-expanded={true}
            >
              Hide filters
            </button>
          </div>
        )}

        <label className="search-field">
          <Icon name="search" size={14} />
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search shows…"
            aria-label="Search shows"
          />
        </label>

        <button
          className="ghost"
          type="button"
          disabled={busy || !selectedLibraryId || scan?.active}
          onClick={() => run(startScan)}
          title={scan?.active ? `Scan ${scan.status}` : 'Refresh show metadata from TMDB'}
        >
          <Icon name="scan" size={12} /> Refresh metadata
        </button>
        <button
          className="ghost"
          type="button"
          disabled={busy || !selectedLibraryId || scan?.active}
          onClick={() => run(startProbe)}
          title="Read file runtimes to flag double episodes (slow on network storage)"
        >
          <Icon name="activity" size={12} /> Probe shows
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

      {scan && (
        <section className="panel progress-card" aria-live="polite">
          <div className="section-title">
            <Icon name="scan" size={18} color="#2e7d32" />
            <h3>Library scan</h3>
            {scan.active && (
              <button
                className="ghost stop-button"
                type="button"
                onClick={() => run(stopScan)}
                disabled={busy}
              >
                <Icon name="close" size={12} /> Stop
              </button>
            )}
          </div>
          <div className="progress-meta">
            <span className="muted tiny">
              {scanStage}
              {scan.unchangedFiles > 0 && ` · ${scan.unchangedFiles} unchanged skipped`}
              {scan.skippedFiles > 0 && ` · ${scan.skippedFiles} unparseable`}
            </span>
            <span className="muted tiny">
              {findingFiles
                ? `${scan.totalFiles} files found`
                : `${scan.processedFiles} / ${scan.totalFiles} files · ${scan.progress}%`}
            </span>
          </div>
          <div className="progress-track">
            <div className="progress-fill" style={{ width: `${scan.progress}%` }} />
          </div>
          {flyers.length > 0 && (
                          <div className="scan-poster-stage">
              {flyers.map((flyer) => (
                <Link
                  key={flyer.key}
                  className="scan-flyer"
                  to={`/shows/${flyer.showId}`}
                  title={`Open ${flyer.title}`}
                  style={{ top: `${flyer.top}px`, animationDelay: `${flyer.delay}s` }}
                  onAnimationEnd={() =>
                    setFlyers((current) => current.filter((item) => item.key !== flyer.key))
                  }
                >
                  <img className="scan-flyer-poster" src={flyer.poster} alt="" />
                  <span className="scan-flyer-title">{flyer.title}</span>
                </Link>
              ))}
            </div>
          )}
          {scan.currentFile && (
            <p className="muted tiny scan-current">{scan.currentFile}</p>
          )}
          {scan.errorMessage && (
            <p className="muted tiny scan-current">{scan.errorMessage}</p>
          )}
        </section>
      )}

      {loading && <div className="loading-state panel">Loading library…</div>}

      {!loading && visible.length === 0 ? (
        <div className="empty-state panel">{error ? 'Could not load shows.' : emptyText}</div>
      ) : !loading ? (
        <div className="library-columns">
          <div>
            {query ? (
              <div className="poster-grid">
                {pagedVisible.map((show) => <LibraryCard
                  key={show.id}
                  show={show}
                  scanning={showScanBusy === show.id}
                  onScan={(item) => scanShow(item)}
                />)}
              </div>
            ) : (
              pagedGroups.map(([letter, items]) => (
                <section key={letter} id={`letter-${letter}`} className="letter-group">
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

          <nav
            className={`letter-rolodex${query ? ' is-hidden' : ''}`}
            aria-label="Jump to letter"
          >
            {!query && groups.map(([letter]) => (
              <button
                key={letter}
                type="button"
                className={activeLetter === letter ? 'active' : ''}
                onClick={() => jumpToLetter(letter)}
                aria-label={`Jump to ${letter}`}
              >
                {letter}
              </button>
            ))}
          </nav>
        </div>
      ) : null}

      {visible.length > limit && (
        <div ref={sentinelRef} className="library-sentinel" aria-hidden="true" />
      )}

      <p className="library-note">
        All shows visible by default · Candidates are marked by hand · Hidden is unhide-only
      </p>
    </div>
  );
}
