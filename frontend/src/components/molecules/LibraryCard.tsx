import { useNavigate } from 'react-router-dom'
import Icon from '../atoms/Icon'
import { useMockLibrary } from '../../context/MockLibraryContext'
import type { CandidateState, Show } from '../../data/mockLibrary'

function candidateLabel(state: CandidateState) {
  if (state === 'ready') return 'Candidate ready'
  if (state === 'pending') return 'Candidate pending'
  return 'Not a candidate'
}

function nextCandidate(state: CandidateState): CandidateState {
  if (state === 'off') return 'pending'
  if (state === 'pending') return 'ready'
  return 'off'
}

export default function LibraryCard({ show }: { show: Show }) {
  const navigate = useNavigate()
  const { setCandidate, hideShow, unhideShow } = useMockLibrary()

  const openShow = () => navigate(`/shows/${show.id}`)

  return (
    <article className={`poster-card${show.hidden ? ' is-hidden' : ''}`}>
      <button type="button" className="poster-art" onClick={openShow} aria-label={`Open ${show.title}`}>
        <span className="poster-fallback">{show.posterLabel}</span>
        <span className="poster-kind">TV</span>
      </button>
      <div className="poster-meta">
        <button type="button" className="poster-title" onClick={openShow}>
          {show.title}
        </button>
        <div className="tiny muted">
          {show.year} · {show.seasons} seasons
        </div>
      </div>
      <div className="card-actions">
        {show.hidden ? (
          <button
            type="button"
            className="icon-button action-hidden"
            onClick={() => unhideShow(show.id)}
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
              onClick={() => setCandidate(show.id, nextCandidate(show.candidate))}
              aria-label={`${candidateLabel(show.candidate)}: ${show.title}`}
              title={candidateLabel(show.candidate)}
            >
              <Icon name="candidate" size={14} />
            </button>
            <button
              type="button"
              className="icon-button action-hide"
              onClick={() => hideShow(show.id)}
              aria-label={`Hide ${show.title}`}
              title="Hide"
            >
              <Icon name="eye" size={14} />
            </button>
          </>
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
