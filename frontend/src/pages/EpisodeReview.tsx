import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import Icon from '../components/atoms/Icon';
import ReviewFrameStrip from '../components/molecules/ReviewFrameStrip';
import { useMockLibrary } from '../context/MockLibraryContext';
import { findEpisode } from '../data/mockLibrary';

export default function EpisodeReview() {
  const { episodeId } = useParams();
  const navigate = useNavigate();
  const { shows } = useMockLibrary();
  const [selected, setSelected] = useState(3);
  const [manualTime, setManualTime] = useState('');

  const found = findEpisode(shows, episodeId || '');
  if (!found) {
    return (
      <div className="empty-state">
        <p>Episode not found.</p>
        <button className="text-button" onClick={() => navigate('/')}>
          <Icon name="back" /> Back to library
        </button>
      </div>
    );
  }

  const { show, episode } = found;
  const seasonEpisodes = show.episodes.filter((item) => item.season === episode.season);

  return (
    <div className="page">
      <button className="text-button back-button" onClick={() => navigate(`/shows/${show.id}`)}>
        <Icon name="back" /> Back to show
      </button>

      <div className="review-layout">
        <aside className="review-episodes panel">
          <h3>{show.title}</h3>
          <p className="muted tiny">Episode list · compact</p>
          <div className="mini-episode-list">
            {seasonEpisodes.map((item) => (
              <button
                key={item.id}
                className={`mini-episode-row${item.id === episode.id ? ' active' : ''}`}
                onClick={() => navigate(`/episodes/${item.id}/review`)}
              >
                <Icon name={item.status === 'reviewed' ? 'check' : 'candidate'} size={12} />
                <span className="mini-code">{item.code}</span>
                <span className="mini-title">{item.title}</span>
                {item.status === 'potential_double' && <span className="flag">double</span>}
              </button>
            ))}
          </div>
        </aside>

        <section className="review-panel panel">
          <div className="panel-header">
            <button className="text-button" onClick={() => navigate(`/shows/${show.id}`)}>
              <Icon name="back" /> Back to episode list
            </button>
            <span className="status-chip warning">Potential double</span>
          </div>

          <h2>{episode.code} · Review</h2>
          <p className="muted tiny">
            {show.title} · {episode.runtime} min · placeholder frame data
          </p>

          <ReviewFrameStrip selected={selected} onSelect={setSelected} />

          <div className="large-frame">
            <div className="large-frame-inner">
              <Icon name="candidate" size={34} color="#4caf50" />
              <strong>Selected frame</strong>
              <span className="muted tiny">offset +0s</span>
            </div>
          </div>

          <div className="review-controls">
            <button className="ghost" type="button" onClick={() => setSelected(0)}>&lt;&lt;</button>
            <span className="muted tiny">frame {selected + 1} / 7</span>
            <button className="ghost" type="button" onClick={() => setSelected(6)}>&gt;&gt;</button>
          </div>

          <div className="split-summary">
            <strong>Detected split points</strong>
            <div className="split-point">00:21:10 · candidate</div>
            <div className="split-point muted">00:41:30 · rejected</div>
          </div>

          <div className="manual-row">
            <label htmlFor="manual-time">Manual time (seconds)</label>
            <input
              id="manual-time"
              type="number"
              value={manualTime}
              placeholder="e.g. 690"
              onChange={(event) => setManualTime(event.target.value)}
            />
            <button className="ghost" type="button">Use time</button>
          </div>

          <div className="form-actions">
            <button className="danger" type="button">Reject</button>
            <button className="primary" type="button">Approve Split</button>
          </div>
        </section>
      </div>
    </div>
  );
}
