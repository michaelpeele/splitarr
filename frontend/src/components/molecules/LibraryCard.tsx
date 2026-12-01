import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Icon from '../atoms/Icon'
import { useLibrary } from '../../context/LibraryContext'
import { posterUrl, type CandidateState, type Show } from '../../data/library'

function candidateLabel(state: CandidateState) {
  if (state === 'ready') return 'Candidate'
  if (state === 'pending') return 'Candidate pending'
  return 'Not a candidate'
}

// One click marks a show as a candidate (green) and one click clears it.
function nextCandidate(state: CandidateState): CandidateState {
  return state === 'off' ? 'ready' : 'off'
}

export default function LibraryCard({
  show,
  onScan,
  scanning = false,
}: {
  show: Show
  onScan?: (show: Show) => void | Promise<void>
  scanning?: boolean
}) {
  const navigate = useNavigate()
  const { setCandidate, hideShow, unhideShow, selectedLibraryId, scan } = useLibrary()
  const [busy, setBusy] = useState(false)
  const [posterFailed, setPosterFailed] = useState(false)
  const poster = posterUrl(show.posterPath)
  const canScan = Boolean(onScan && selectedLibraryId && !scanning && !busy && !scan?.active)

  useEffect(() => {
    setPosterFailed(false)
  }, [show.posterPath])

  const openShow = () => navigate(`/shows/${show.id}`)

  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    try {
      await action()
    } finally {
      setBusy(false)
    }
  }

  return (
    <article
      className={`poster-card${show.hidden ? ' is-hidden' : ''}${
        show.pendingHide ? ' is-pending-hide' : ''
      }`}
    >
      <div className="poster-art">
        <button
          type="button"
          className="poster-art-open"
          onClick={openShow}
          aria-label={`Open ${show.title}`}
        >
          {poster && !posterFailed && (
            <img
              key={show.posterPath ?? 'no-poster'}
              className="poster-image"
              src={poster}
              alt=""
              loading="lazy"
              onError={() => setPosterFailed(true)}
            />
          )}
          {(!poster || posterFailed) && (
            <span className="poster-fallback">{show.posterLabel}</span>
          )}
        </button>
        {/* Fuzzy matching can miss a show entirely; open the manual picker. */}
        {(!poster || posterFailed) && (
          <button
            type="button"
            className="poster-search"
            onClick={() => navigate(`/shows/${show.id}?match=1`)}
            aria-label={`Find metadata for ${show.title}`}
            title="Find metadata"
          >
            <Icon name="search" size={14} />
          </button>
        )}
        {show.pendingHide && <span className="pending-hide-badge">Hide pending</span>}
      </div>
      <div className="poster-meta">
        <button type="button" className="poster-title" onClick={openShow}>
          {show.title}
        </button>
        <div className="tiny muted poster-facts">
          {show.year || '—'}
          {show.seasons > 0 &&
            ` · ${show.seasons} ${show.seasons === 1 ? 'season' : 'seasons'}`}
          {show.approved && <span className="approved-mark" title="Approved"> · approved</span>}
        </div>
      </div>
      <div className="card-actions">
        {show.hidden ? (
          <button
            type="button"
            className="icon-button action-hidden"
            onClick={() => run(() => unhideShow(show.id))}
            disabled={busy}
            aria-label={`Unhide ${show.title}`}
            title="Unhide"
          >
            <Icon name="eyeOff" size={14} />
          </button>
        ) : (
          <>
            <button
              type="button"
              className={`icon-button candidate-${show.candidate}`}
              onClick={() => run(() => setCandidate(show.id, nextCandidate(show.candidate)))}
              disabled={busy || show.pendingHide}
              aria-label={`${candidateLabel(show.candidate)}: ${show.title}`}
              title={show.pendingHide ? 'Hide pending' : candidateLabel(show.candidate)}
            >
              <Icon name="candidate" size={14} />
            </button>
            <button
              type="button"
              className="icon-button action-hide"
              onClick={() => run(() => hideShow(show.id))}
              disabled={busy || show.pendingHide}
              aria-label={`Hide ${show.title}`}
              title={show.pendingHide ? 'Hide pending' : 'Hide'}
            >
              <Icon name="eye" size={14} />
            </button>
          </>
        )}
        {onScan && (
          <button
            type="button"
            className="icon-button"
            disabled={!canScan}
            onClick={() => void onScan(show)}
            aria-label={`Scan ${show.title}`}
            title={scan?.active ? 'Scan already active' : 'Scan show metadata'}
          >
            <Icon name="scan" size={14} />
          </button>
        )}
        <button
          type="button"
          className="icon-button action-open muted"
          onClick={openShow}
          aria-label={`Open ${show.title}`}
          title="Open show"
        >
          <Icon name="chevron" size={14} />
        </button>
      </div>
    </article>
  )
}
