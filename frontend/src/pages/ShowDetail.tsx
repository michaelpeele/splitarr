import { useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  api,
  type BackendJob,
  type BackendMetadataCandidate,
  type BackendShowProfile,
} from '../api/client';
import Icon from '../components/atoms/Icon';
import EpisodeRow from '../components/molecules/EpisodeRow';
import SeasonTabs from '../components/molecules/SeasonTabs';
import { useLibrary } from '../context/LibraryContext';
import { groupSeasonEpisodes, posterUrl, type Show } from '../data/library';

function settingNumber(value: unknown, fallback: number): number {
  const raw =
    value && typeof value === 'object' && 'value' in value
      ? (value as { value?: unknown }).value
      : value;
  const parsed = Number(raw);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

export default function ShowDetail() {
  const { showId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const {
    getShow,
    loadShow,
    setCandidate,
    hideShow,
    unhideShow,
    selectedLibraryId,
    startScopedScan,
    startScopedProbe,
    scan,
  } = useLibrary();
  const [detail, setDetail] = useState<Show | null>(() => getShow(showId) ?? null);
  const [season, setSeason] = useState(1);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const [scanBusy, setScanBusy] = useState<'show' | 'season' | 'probe' | null>(null);
  const [scanError, setScanError] = useState('');
  const [queueBusy, setQueueBusy] = useState<'show' | 'season' | null>(null);
  const [queueNotice, setQueueNotice] = useState('');
  const [queueError, setQueueError] = useState('');
  const [profile, setProfile] = useState<BackendShowProfile | null>(null);
  const [autoJobs, setAutoJobs] = useState<BackendJob[]>([]);
  const [autoThresholds, setAutoThresholds] = useState({ season: 3, show: 5 });
  const [autoBusy, setAutoBusy] = useState(false);
  const [autoError, setAutoError] = useState('');
  const [analysisJobs, setAnalysisJobs] = useState<{ id: number; status: string }[]>([]);
  const [posterFailed, setPosterFailed] = useState(false);
  const [backdropFailed, setBackdropFailed] = useState(false);
  // Manual re-match: the library grid opens this with ?match=1 when a show
  // has no poster, so the escape hatch is one click away.
  const [matchOpen, setMatchOpen] = useState(
    () => new URLSearchParams(location.search).get('match') === '1',
  );
  const [matchQuery, setMatchQuery] = useState('');
  const [matchResults, setMatchResults] = useState<BackendMetadataCandidate[] | null>(null);
  const [matchBusy, setMatchBusy] = useState(false);
  const [matchError, setMatchError] = useState('');
  const poster = posterUrl(detail?.posterPath ?? null, 'w342');
  const backdrop = backdropFailed ? null : posterUrl(detail?.backdropPath ?? null, 'w1280');

  useEffect(() => {
    setPosterFailed(false)
  }, [detail?.posterPath])

  // The library card's search icon links here with ?match=1; keep the picker
  // open even when this page is already mounted for the same show.
  useEffect(() => {
    if (new URLSearchParams(location.search).get('match') === '1') setMatchOpen(true)
  }, [location.search])

  useEffect(() => {
    setBackdropFailed(false)
  }, [detail?.backdropPath])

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
    loadShow(showId, true)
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

  useEffect(() => {
    if (!detail) return
    let cancelled = false
    setAutoError('')
    ;(async () => {
      try {
        const [nextProfile, settings, jobs] = await Promise.all([
          api.getShowProfile(Number(detail.id)),
          api.getSettings().catch(() => ({} as Record<string, any>)),
          api.getQueue().catch(() => []),
        ])
        if (cancelled) return
        setProfile(nextProfile)
        setAutoJobs(jobs as BackendJob[])
        // Pick up analyses that were already running before this page opened.
        const fileIds = new Set(
          detail.episodes.flatMap((episode) => episode.files.map((file) => file.id)),
        )
        setAnalysisJobs(
          (jobs as BackendJob[])
            .filter(
              (job) =>
                (job.status === 'pending' || job.status === 'analyzing') &&
                job.episode_file_id != null &&
                fileIds.has(Number(job.episode_file_id)),
            )
            .map((job) => ({ id: job.id, status: job.status })),
        )
        setAutoThresholds({
          season: settingNumber(settings.season_auto_threshold, 3),
          show: settingNumber(settings.show_auto_threshold, 5),
        })
      } catch (err) {
        if (!cancelled) setAutoError(err instanceof Error ? err.message : String(err))
      }
    })()
    return () => {
      cancelled = true
    }
  }, [detail?.id])

  const seasonByFile = useMemo(() => {
    const map = new Map<number, number>()
    detail?.episodes.forEach((episode) => {
      episode.files.forEach((file) => map.set(file.id, episode.season))
    })
    return map
  }, [detail])

  useEffect(() => {
    const active = analysisJobs.filter(
      (job) => job.status === 'pending' || job.status === 'analyzing',
    )
    if (active.length === 0) return
    let cancelled = false
    const timer = window.setTimeout(async () => {
      try {
        const rows = await Promise.all(active.map((job) => api.getJob(job.id)))
        if (cancelled) return
        setAnalysisJobs((current) =>
          current.map((job) => {
            const row = rows.find((item) => item.id === job.id)
            return row ? { id: job.id, status: String(row.status) } : job
          }),
        )
      } catch {
        // Leave the states as they are; the next poll retries.
      }
    }, 3000)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [analysisJobs])

  const acceptedBySeason = useMemo(() => {
    const counts: Record<number, number> = {}
    if (!profile) return counts
    const jobSeason = new Map<number, number>()
    autoJobs.forEach((job) => {
      const fileId = job.episode_file_id
      if (fileId === null || fileId === undefined) return
      const seasonNumber = seasonByFile.get(Number(fileId))
      if (seasonNumber !== undefined) jobSeason.set(job.id, seasonNumber)
    })
    profile.history.forEach((entry) => {
      if (!entry.was_correct || entry.split_job_id == null) return
      const seasonNumber = jobSeason.get(entry.split_job_id)
      if (seasonNumber === undefined) return
      counts[seasonNumber] = (counts[seasonNumber] ?? 0) + 1
    })
    return counts
  }, [profile, autoJobs, seasonByFile])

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

  const handleQueueReviews = async (scope: 'show' | 'season', id: number) => {
    setQueueError('')
    setQueueNotice('')
    setQueueBusy(scope)
    try {
      const result = await api.queueReviewJobs(scope, id)
      if (result.queued > 0) {
        setAnalysisJobs(result.job_ids.map((jobId) => ({ id: jobId, status: 'pending' })))
      }
      const noun = result.queued === 1 ? 'job' : 'jobs'
      setQueueNotice(
        result.queued > 0
          ? `Queued ${result.queued} review ${noun}${
              result.skipped ? ` (${result.skipped} skipped)` : ''
            }. Analysis runs in the background; open an episode to review it.`
          : 'Nothing new to queue: no dual-episode file is missing a live job or an existing split.',
      )
    } catch (err) {
      setQueueError(err instanceof Error ? err.message : String(err))
    } finally {
      setQueueBusy(null)
    }
  }

  const handleAutoMode = async (value: number) => {
    if (!detail || !profile || autoBusy) return
    setAutoBusy(true)
    setAutoError('')
    try {
      const updated = await api.updateShowProfile(Number(detail.id), {
        auto_split_enabled: value,
        preference:
          value === 1 ? 'split_always' : value === -1 ? 'split_never' : 'review_first',
      })
      setProfile(updated)
    } catch (err) {
      setAutoError(err instanceof Error ? err.message : String(err))
    } finally {
      setAutoBusy(false)
    }
  }

  const handleMatchSearch = async () => {
    if (!detail || matchBusy) return
    setMatchBusy(true)
    setMatchError('')
    try {
      const result = await api.searchShowMetadata(
        Number(detail.id),
        matchQuery.trim() || detail.title,
      )
      setMatchResults(result.results)
      if (result.results.length === 0) {
        setMatchError(`No matches for “${result.query}”. Try the provider's spelling of the title.`)
      }
    } catch (err) {
      setMatchError(err instanceof Error ? err.message : String(err))
    } finally {
      setMatchBusy(false)
    }
  }

  const applyMatch = async (
    body: { provider: 'tmdb' | 'tvmaze' | null; id?: number | null },
  ) => {
    if (!detail || matchBusy) return
    setMatchBusy(true)
    setMatchError('')
    try {
      await api.setShowMetadata(Number(detail.id), body)
      const refreshed = await loadShow(detail.id, true)
      if (refreshed) setDetail(refreshed)
      setMatchOpen(false)
      setMatchResults(null)
    } catch (err) {
      setMatchError(err instanceof Error ? err.message : String(err))
    } finally {
      setMatchBusy(false)
    }
  }

  const handleProbe = async (id: number) => {
    if (!selectedLibraryId) {
      setScanError('No library selected')
      return
    }
    setScanError('')
    setScanBusy('probe')
    try {
      const result = await startScopedProbe(id, selectedLibraryId)
      if (!result) setScanError('Could not start runtime probe')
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
  const analysisActive = analysisJobs.filter(
    (job) => job.status === 'pending' || job.status === 'analyzing',
  ).length;
  const analysisAnalyzing = analysisJobs.filter(
    (job) => job.status === 'analyzing',
  ).length;
  const analysisQueued = analysisJobs.filter((job) => job.status === 'pending').length;
  const seasonAccepted = acceptedBySeason[season] ?? 0;
  const showAccepted = profile?.history.filter((entry) => entry.was_correct).length ?? 0;
  const episodes = detail.episodes.filter((episode) => episode.season === season);
  const episodeGroups = groupSeasonEpisodes(episodes);
  const candidateClass = detail.candidate
  const candidateLabel =
    detail.candidate === 'ready'
      ? 'Candidate'
      : detail.candidate === 'pending'
        ? 'Candidate pending'
        : 'Not candidate';
  const candidateDisabled = busy || detail.hidden || detail.pendingHide;
  const selectedSeasonId = detail.seasonIds[season];
  const canScan = Boolean(selectedLibraryId && !scan?.active && !busy && !scanBusy);
  const seasonFileCount = new Set(
    episodes.flatMap((episode) => episode.files.map((file) => file.id)),
  ).size;
  const splitOutputCount = new Set(
    episodes.flatMap((episode) => episode.splitOutputs.map((output) => output.id)),
  ).size;
  const splitEpisodeCount = episodes.filter(
    (episode) => episode.splitOutputs.length > 0,
  ).length;
  // One flagged file can hold two episodes; count review units, not rows.
  const flaggedCount = episodeGroups.filter((group) =>
    group.episodes.some(
      (episode) =>
        episode.potentialDouble &&
        !episode.reviewedAt &&
        !episode.approvedAsIs &&
        episode.splitOutputs.length === 0,
    ),
  ).length;
  const seasonBaseline = detail.seasonBaselines[season] ?? null;
  const seasonBaselineLabel = seasonBaseline?.minutes
    ? `Runtime baseline ${Math.round(seasonBaseline.minutes)} min ${
        seasonBaseline.source === 'measured' ? '(measured from files)' : '(TMDB sample)'
      }`
    : null;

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

      {queueError && (
        <div className="error-banner" role="alert">
          <Icon name="close" size={13} /> {queueError}
        </div>
      )}

      {queueNotice && (
        <div className="notice-banner" role="status">
          <Icon name="check" size={13} /> {queueNotice}
        </div>
      )}

      <div className={`detail-hero${backdrop ? ' has-image' : ''}`}>
        {backdrop && (
          <img
            className="detail-hero-image"
            src={backdrop}
            alt=""
            onError={() => setBackdropFailed(true)}
          />
        )}
        <div className="detail-hero-scrim" aria-hidden="true" />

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
          {analysisActive > 0 && (
            <div className="poster-analyzing" role="status">
              <span className="spinner lg" />
              <span>
                {analysisAnalyzing > 0
                  ? `${analysisAnalyzing} analyzing`
                  : `${analysisQueued} queued`}
              </span>
              {analysisAnalyzing > 0 && analysisQueued > 0 && (
                <span className="tiny">{analysisQueued} queued</span>
              )}
            </div>
          )}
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
            {detail.metadataSource && (
              <span
                className="status-chip muted-chip"
                title={`Metadata source: ${detail.metadataSource}`}
              >
                {detail.metadataSource === 'tvmaze' ? 'TVmaze' : 'TMDB'}
              </span>
            )}
            <button
              className="ghost"
              type="button"
              title="Search TMDB and TVmaze and pick the right show by hand"
              onClick={() => setMatchOpen((open) => !open)}
            >
              <Icon name="search" size={12} /> Match metadata
            </button>
            {detail.pendingHide && <span className="status-chip warning">Hide pending</span>}
            {detail.hidden && <span className="status-chip muted-chip">Hidden</span>}
            {detail.approved && <span className="status-chip approved-chip">Approved</span>}
            <button
              className="ghost"
              type="button"
              disabled={!canScan}
              title={scan?.active ? `Scan active: ${scan.status}` : 'Refresh show metadata from TMDB'}
              onClick={() => void handleScan('show', Number(detail.id), 'show')}
            >
              <Icon name="scan" size={12} /> Refresh metadata
            </button>
            <button
              className="ghost"
              type="button"
              disabled={!selectedLibraryId || !canScan}
              title={scan?.active ? `Scan active: ${scan.status}` : 'Read file runtimes for this show'}
              onClick={() => void handleProbe(Number(detail.id))}
            >
              <Icon name="activity" size={12} /> Probe episodes
            </button>
            <button
              className="ghost"
              type="button"
              disabled={!canScan || !selectedSeasonId}
              title={scan?.active ? `Scan active: ${scan.status}` : `Refresh season ${season} metadata`}
              onClick={() =>
                selectedSeasonId && void handleScan('season', selectedSeasonId, `season ${season}`)
              }
            >
              <Icon name="scan" size={12} /> Refresh season {season}
            </button>
            <button
              className="ghost"
              type="button"
              disabled={queueBusy !== null}
              title="Queue split review jobs for every dual-episode file in this show"
              onClick={() => void handleQueueReviews('show', Number(detail.id))}
            >
              <Icon name="candidate" size={12} />{' '}
              {queueBusy === 'show' ? 'Queueing…' : 'Queue reviews'}
            </button>
            <button
              className="ghost"
              type="button"
              disabled={candidateDisabled}
              onClick={() =>
                run(() =>
                  setCandidate(
                    detail.id,
                    detail.candidate === 'ready' ? 'off' : 'ready',
                  ),
                )
              }
            >
              <Icon name="candidate" size={12} />{' '}
              {detail.candidate === 'ready' ? 'Remove candidate' : 'Add candidate'}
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
      </div>

      {matchOpen && (
        <section className="panel match-panel">
          <div className="panel-header">
            <h3>Match metadata</h3>
            <button className="text-button" type="button" onClick={() => setMatchOpen(false)}>
              <Icon name="close" size={12} /> Close
            </button>
          </div>
          <p className="muted tiny">
            Searches TMDB, then TVmaze. Picking a result replaces this show&apos;s poster and
            overview; only metadata changes, never the files or episode numbering.
          </p>
          <div className="match-search">
            <input
              value={matchQuery}
              placeholder={detail.title}
              onChange={(event) => setMatchQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') void handleMatchSearch()
              }}
              aria-label="Metadata search title"
            />
            <button
              className="ghost"
              type="button"
              disabled={matchBusy}
              onClick={() => void handleMatchSearch()}
            >
              <Icon name="search" size={12} /> {matchBusy ? 'Searching…' : 'Search'}
            </button>
          </div>
          {matchError && (
            <div className="error-banner" role="alert">
              <Icon name="close" size={13} /> {matchError}
            </div>
          )}
          {matchResults && matchResults.length > 0 && (
            <div className="match-results">
              {matchResults.map((candidate) => (
                <div key={`${candidate.provider}-${candidate.id}`} className="match-result">
                  <div className="match-poster">
                    {candidate.poster_url ? (
                      <img src={candidate.poster_url} alt="" loading="lazy" />
                    ) : (
                      <span className="poster-fallback">{candidate.provider.toUpperCase()}</span>
                    )}
                  </div>
                  <div className="match-copy">
                    <strong>{candidate.title}</strong>
                    <span className="tiny muted">
                      {candidate.provider === 'tvmaze' ? 'TVmaze' : 'TMDB'} ·{' '}
                      {candidate.year ?? 'Unknown year'}
                    </span>
                    {candidate.overview && (
                      <p className="tiny muted match-overview">{candidate.overview}</p>
                    )}
                  </div>
                  <button
                    className="primary"
                    type="button"
                    disabled={matchBusy}
                    onClick={() =>
                      void applyMatch({ provider: candidate.provider, id: candidate.id })
                    }
                  >
                    Use this
                  </button>
                </div>
              ))}
            </div>
          )}
          {(detail.overview || detail.posterPath) && (
            <button
              className="text-button"
              type="button"
              disabled={matchBusy}
              onClick={() => void applyMatch({ provider: null })}
            >
              <Icon name="close" size={12} /> Clear stored metadata
            </button>
          )}
        </section>
      )}

      <SeasonTabs
        seasons={detail.seasons}
        seasonNumbers={seasonNumbers}
        selected={season}
        onSelect={setSeason}
      />

      <section className="auto-split-bar panel">
        <span className="auto-split-heading">
          <Icon name="candidate" size={14} /> Auto-split
        </span>
        <span
          className="auto-split-progress muted tiny"
          title="Accepted split points are advisory. Splitting starts automatically only when the mode is Always split (or the global auto-split setting is on)."
        >
          Season {season}: {seasonAccepted}/{autoThresholds.season} accepted · Show:{' '}
          {showAccepted}/{autoThresholds.show}
        </span>
        <label className="auto-split-mode">
          <span className="muted tiny">Mode</span>
          <select
            value={profile?.auto_split_enabled ?? 0}
            onChange={(event) => void handleAutoMode(Number(event.target.value))}
            disabled={autoBusy || !profile}
            aria-label="Auto-split mode"
          >
            <option value={0}>Follow global setting</option>
            <option value={1}>Always split</option>
            <option value={-1}>Never auto-split</option>
          </select>
        </label>
      </section>
      {autoError && (
        <div className="error-banner" role="alert">
          <Icon name="close" size={13} /> {autoError}
        </div>
      )}

      <div className="season-summary">
        <span>
          {episodes.length} {episodes.length === 1 ? 'episode' : 'episodes'}
        </span>
        <span>
          {seasonFileCount} source {seasonFileCount === 1 ? 'file' : 'files'}
        </span>
        {splitOutputCount > 0 && (
          <span className="season-split">
            {splitEpisodeCount} {splitEpisodeCount === 1 ? 'episode' : 'episodes'} split ·{' '}
            {splitOutputCount} {splitOutputCount === 1 ? 'file' : 'files'}
          </span>
        )}
        <span className={flaggedCount ? 'season-flag' : 'season-clear'}>
          {flaggedCount} flagged for review
        </span>
        {analysisActive > 0 && (
          <span className="season-analyzing">
            <span className="spinner" />{' '}
            {analysisAnalyzing > 0
              ? `${analysisAnalyzing} analyzing`
              : `${analysisQueued} queued`}
            {analysisAnalyzing > 0 && analysisQueued > 0 ? ` · ${analysisQueued} queued` : ''}
          </span>
        )}
        {flaggedCount > 0 && (
          <button
            className="text-button"
            type="button"
            disabled={queueBusy !== null || !selectedSeasonId}
            title="Queue split review jobs for this season's dual-episode files"
            onClick={() =>
              selectedSeasonId && void handleQueueReviews('season', selectedSeasonId)
            }
          >
            {queueBusy === 'season' ? 'Queueing…' : `Queue ${flaggedCount} for review`}
          </button>
        )}
        {seasonBaselineLabel ? (
          <span title="Episodes whose file has no usable TMDB runtime are judged against this sampled episode length">
            {seasonBaselineLabel}
          </span>
        ) : null}
      </div>

      <section className="episode-list">
        {episodes.length === 0 ? (
          <div className="empty-state tiny">No episodes in this season.</div>
        ) : (
          <>
            <div className="episode-list-header" aria-hidden="true">
              <span />
              <span />
              <span>Episode</span>
              <span>Title</span>
              <span>Runtime</span>
              <span>Source file</span>
            </div>
            {episodeGroups.map((group) => (
              <EpisodeRow key={group.id} episodes={group.episodes} />
            ))}
          </>
        )}
      </section>
    </div>
  );
}
