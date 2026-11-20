import { Link } from 'react-router-dom'
import Icon from '../atoms/Icon'
import type { Episode } from '../../data/mockLibrary'

const labels = {
  ready: 'Ready',
  potential_double: 'Potential double',
  reviewed: 'Reviewed',
}

export default function EpisodeRow({ episode }: { episode: Episode }) {
  return (
    <div className="episode-row">
      <span className={`episode-status status-${episode.status}`}>
        <Icon name={episode.status === 'reviewed' ? 'check' : 'candidate'} size={12} />
      </span>
      <span className="episode-code">{episode.code}</span>
      <span className="episode-title">{episode.title}</span>
      <span className="tiny muted">{episode.runtime} min</span>
      <span className={`episode-state state-${episode.status}`}>{labels[episode.status]}</span>
      <Link className="row-link" to={`/episodes/${episode.id}/review`}>
        <Icon name="chevron" size={12} />
        Review
      </Link>
    </div>
  )
}
