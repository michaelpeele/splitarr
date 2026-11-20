import { Link } from 'react-router-dom'
import Icon from '../atoms/Icon'
import type { Episode } from '../../data/library'
import { formatTime } from '../../utils/format'

const labels = {
  ready: 'Ready',
  potential_double: 'Potential double',
  reviewed: 'Reviewed',
}

function stateLabel(episode: Episode) {
  if (episode.approvedAsIs) return 'Approved as is'
  if (episode.overridePoint !== null) return `Override ${formatTime(episode.overridePoint)}`
  if (episode.reviewedAt) return 'Reviewed'
  return labels[episode.status]
}

export default function EpisodeRow({ episode }: { episode: Episode }) {
  const label = stateLabel(episode)
  const reviewed = Boolean(
    episode.reviewedAt || episode.approvedAsIs || episode.overridePoint !== null,
  )
  const stateTitle = episode.overridePoint !== null
    ? `Override point ${formatTime(episode.overridePoint)}`
    : episode.reviewedAt
      ? `Reviewed ${episode.reviewedAt}`
      : label

  return (
    <div className="episode-row">
      <span className={`episode-status status-${episode.status}`}>
        <Icon name={reviewed ? 'check' : 'candidate'} size={12} />
      </span>
      <span className="episode-code">{episode.code}</span>
      <span className="episode-title">{episode.title}</span>
      <span className="tiny muted">{episode.runtime} min</span>
      <span className={`episode-state state-${episode.status}`} title={stateTitle}>
        {label}
      </span>
      <Link className="row-link" to={`/episodes/${episode.id}/review`}>
        <Icon name="chevron" size={12} />
        Review
      </Link>
    </div>
  )
}
