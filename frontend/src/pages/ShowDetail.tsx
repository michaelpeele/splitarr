import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import Icon from '../components/atoms/Icon';
import EpisodeRow from '../components/molecules/EpisodeRow';
import SeasonTabs from '../components/molecules/SeasonTabs';
import { useLibrary } from '../context/LibraryContext';
import { posterUrl, type Show } from '../data/library';

export default function ShowDetail() {
  const { showId } = useParams();
  const navigate = useNavigate();
  const {
    getShow,
    loadShow,
    setCandidate,
    hideShow,
    unhideShow,
    selectedLibraryId,
    startScopedScan,
    scan,
  } = useLibrary();
  const [detail, setDetail] = useState<Show | null>(() => getShow(showId) ?? null);
  const [season, setSeason] = useState(1);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const [scanBusy, setScanBusy] = useState<'show' | 'season' | null>(null);
  const [scanError, setScanError] = useState('');
  const [posterFailed, setPosterFailed] = useState(false);
  const poster = posterUrl(detail?.posterPath ?? null, 'w342');

  useEffect(() => {
    setPosterFailed(false)
  }, [detail?.posterPath])

  useEffect(() => {
    let cancelled = false
    if (!showId || !/^\d+$/.test(showId)) {
      setDetail(null)
      setNotFound(true)
      setLoading(false)
      return
    }

    setLoading(true)
    setNotFound(false)
    setLoadError('')
    setDetail(null)
    loadShow(showId)
      .then((result) => {
        if (cancelled) return
        if (!result) {
          setNotFound(true)
          return
        }
        setDetail(result)
        const numbers = result.seasonNumbers.length ? result.seasonNumbers : [1]
        setSeason((current) => (numbers.includes(current) ? current : numbers[0]))
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : String(err))
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [showId, loadShow])

  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    try {
      await action()
    } finally {
      setBusy(false)
    }
  }

  const handleScan = async (
    kind: 'show' | 'season',
    id: number,
    label: string,
  ) => {
    if (!selectedLibraryId) {
      setScanError('No library selected')
      return
    }
    if (!Number.isInteger(id) || id <= 0) {
      setScanError(`Invalid ${label} scan target`)
      return
    }
    setScanError('')
    setScanBusy(kind)
    try {
      const result = await startScopedScan(kind, id, selectedLibraryId)
      if (!result) setScanError(`Could not start ${label} scan`)
    } catch (err) {
      setScanError(err instanceof Error ? err.message : String(err))
    } finally {
      setScanBusy(null)
    }
  }

  if (loading) {
    return <div className="loading-state panel">Loading show…</div>
  }

  if (notFound || !detail) {
    return (
      <div className="empty-state">
        <p>Show not found.</p>
        <button className="text-button" onClick={() => navigate('/')}>
          <Icon name="back" /> Back to library
        </button>
      </div>
    );
  }

  const seasonNumbers = detail.seasonNumbers.length ? detail.seasonNumbers : [1];
  const episodes = detail.episodes.filter((episode) => episode.season === season);
  const candidateClass = detail.candidate
  const candidateLabel =
    detail.candidate === 'ready'
      ? 'Candidate ready'
      : detail.candidate === 'pending'
        ? 'Metadata pending'
        : 'Not candidate';
  const candidateDisabled = busy || detail.hidden || detail.pendingHide;
  const selectedSeasonId = detail.seasonIds[season];
  const canScan = Boolean(selectedLibraryId && !scan?.active && !busy && !scanBusy);

  return (
    <div className="page">
      <button className="text-button back-button" onClick={() => navigate('/')}>
        <Icon name="back" /> Back to library
      </button>

      {loadError && (
        <div className="error-banner" role="alert">
          <Icon name="close" size={13} /> {loadError}
        </div>
      )}

      {scanError && (
        <div className="error-banner" role="alert">
          <Icon name="close" size={13} /> {scanError}
        </div>
      )}

      <div className="detail-backdrop" />

      <header className="detail-header">
        <div className="detail-poster">
          {poster && !posterFailed ? (
            <img
              className="poster-image"
              src={poster}
              alt=""
              onError={() => setPosterFailed(true)}
            />
          ) : (
            <span className="poster-fallback">{detail.posterLabel}</span>
          )}
          <span className="poster-kind">TV</span>
        </div>
        <div className="detail-copy">
          <h2 className="detail-title">{detail.title}</h2>
          <div className="detail-meta">
            <span>{detail.year || 'Unknown year'}</span>
            <span>{detail.seasons} seasons</span>
            <span>{detail.genre}</span>
            {detail.latest && <span>Latest {detail.latest}</span>}
          </div>
          <p className="detail-overview">{detail.overview || 'No overview available.'}</p>
          <div className="detail-actions">
            <span className={`candidate-chip ${candidateClass}`}>{candidateLabel}</span>
            {detail.pendingHide && <span className="status-chip warning">Hide pending</span>}
            {detail.hidden && <span className="status-chip muted-chip">Hidden</span>}
            {detail.approved && <span className="status-chip approved-chip">Approved</span>}
            <button
              className="ghost"
              type="button"
              disabled={!canScan}
              title={scan?.active ? `Scan active: ${scan.status}` : 'Scan show metadata'}
              onClick={() => void handleScan('show', Number(detail.id), 'show')}
            >
              <Icon name="scan" size={12} /> Scan show
            </button>
            <button
              className="ghost"
              type="button"
              disabled={!canScan || !selectedSeasonId}
              title={scan?.active ? `Scan active: ${scan.status}` : `Scan season ${season}`}
              onClick={() =>
                selectedSeasonId && void handleScan('season', selectedSeasonId, `season ${season}`)
              }
            >
              <Icon name="scan" size={12} /> Scan season {season}
            </button>
            <button
              className="ghost"
              type="button"
              disabled={candidateDisabled}
              onClick={() =>
                run(() =>
                  setCandidate(
                    detail.id,
                    detail.candidate === 'off' ? 'pending' : 'off',
                  ),
                )
              }
            >
              <Icon name="candidate" size={12} />{' '}
              {detail.candidate === 'off' ? 'Add candidate' : 'Remove candidate'}
            </button>
            {detail.hidden || detail.pendingHide ? (
              <button
                className="ghost"
                type="button"
                disabled={busy}
                onClick={() => run(() => unhideShow(detail.id))}
              >
                <Icon name="eyeOff" size={12} /> Unhide show
              </button>
            ) : (
              <button
                className="ghost"
                type="button"
                disabled={busy}
                onClick={() => run(() => hideShow(detail.id))}
              >
                <Icon name="eye" size={12} /> Hide show
              </button>
            )}
          </div>
        </div>
      </header>

      <SeasonTabs
        seasons={detail.seasons}
        seasonNumbers={seasonNumbers}
        selected={season}
        onSelect={setSeason}
      />

      <section className="episode-list">
        {episodes.length === 0 ? (
          <div className="empty-state tiny">No episodes in this season.</div>
        ) : (
          episodes.map((episode) => <EpisodeRow key={episode.id} episode={episode} />)
        )}
      </section>
    </div>
  );
}
