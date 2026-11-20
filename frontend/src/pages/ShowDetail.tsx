import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import Icon from '../components/atoms/Icon';
import EpisodeRow from '../components/molecules/EpisodeRow';
import SeasonTabs from '../components/molecules/SeasonTabs';
import { useMockLibrary } from '../context/MockLibraryContext';

export default function ShowDetail() {
  const { showId } = useParams();
  const navigate = useNavigate();
  const { getShow, hideShow, setCandidate } = useMockLibrary();
  const show = getShow(showId || '');
  const [season, setSeason] = useState(1);

  if (!show) {
    return (
      <div className="empty-state">
        <p>Show not found.</p>
        <button className="text-button" onClick={() => navigate('/')}>
          <Icon name="back" /> Back to library
        </button>
      </div>
    );
  }

  const episodes = show.episodes.filter((episode) => episode.season === season);
  const candidateClass = show.candidate === 'ready' ? 'ready' : show.candidate === 'pending' ? 'pending' : 'off';
  const candidateLabel = show.candidate === 'ready' ? 'Candidate ready' : show.candidate === 'pending' ? 'Metadata pending' : 'Not candidate';

  return (
    <div className="page">
      <button className="text-button back-button" onClick={() => navigate('/')}>
        <Icon name="back" /> Back to library
      </button>

      <div className="detail-backdrop" />

      <header className="detail-header">
        <div className="detail-poster">
          <span className="poster-fallback">{show.posterLabel}</span>
        </div>
        <div className="detail-copy">
          <h2 className="detail-title">{show.title}</h2>
          <div className="detail-meta">
            <span>{show.year}</span>
            <span>{show.seasons} seasons</span>
            <span>{show.genre}</span>
            <span>Latest {show.latest}</span>
          </div>
          <p className="detail-overview">{show.overview}</p>
          <div className="detail-actions">
            <span className={`candidate-chip ${candidateClass}`}>{candidateLabel}</span>
            <button
              className="ghost"
              type="button"
              onClick={() => setCandidate(show.id, show.candidate === 'off' ? 'pending' : 'off')}
            >
              <Icon name="candidate" size={12} /> {show.candidate === 'off' ? 'Add candidate' : 'Remove candidate'}
            </button>
            <button className="ghost" type="button" onClick={() => hideShow(show.id)}>
              <Icon name="eye" size={12} /> Hide show
            </button>
          </div>
        </div>
      </header>

      <SeasonTabs seasons={show.seasons} selected={season} onSelect={setSeason} />

      <section className="episode-list">
        {episodes.map((episode) => <EpisodeRow key={episode.id} episode={episode} />)}
      </section>
    </div>
  );
}
