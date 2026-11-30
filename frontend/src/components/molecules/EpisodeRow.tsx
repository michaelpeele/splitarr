import { Link } from 'react-router-dom'
import Icon from '../atoms/Icon'
import { formatEpisodeRange, type Episode, type EpisodeFile } from '../../data/library'
import { formatTime } from '../../utils/format'

function baseName(path: string): string {
  const parts = path.split(/[\\/]/)
  return parts[parts.length - 1] || path
}

function runtimeLabel(episodes: Episode[]): string {
  const runtimes = episodes
    .map((episode) => episode.runtime)
    .filter((value) => value > 0)
  if (runtimes.length === 0) return '— min'
  if (episodes.length > 1 && runtimes.length > 1) {
    return `${runtimes.join(' + ')} min`
  }
  return `${runtimes[0]} min`
}

function dedupeFiles(files: EpisodeFile[]): EpisodeFile[] {
  const seen = new Set<number>()
  return files.filter((file) => {
    if (seen.has(file.id)) return false
    seen.add(file.id)
    return true
  })
}

export default function EpisodeRow({ episodes }: { episodes: Episode[] }) {
  const primary = episodes[0]
  const combined = episodes.length > 1
  const files = dedupeFiles(episodes.flatMap((episode) => episode.files))
  const file = files[0]
  // Repeated re-splits can leave several rows for the same output path;
  // the newest row is the one that reflects the file on disk.
  const outputsByPath = new Map<string, Episode['splitOutputs'][number]>()
  episodes
    .flatMap((episode) => episode.splitOutputs)
    .forEach((output) => outputsByPath.set(output.finalPath, output))
  const splitOutputs = [...outputsByPath.values()]
  const split = splitOutputs.length > 0
  const reviewed = !split && episodes.every(
    (episode) =>
      episode.reviewedAt || episode.approvedAsIs || episode.overridePoint !== null,
  )
  const potential = episodes.some((episode) => episode.potentialDouble)
  // A split moves the source away; that also covers rows whose split outputs
  // are linked through an older file row and do not appear here.
  const archived = Boolean(file && !file.exists)
  const done = split || reviewed || archived
  const code = formatEpisodeRange(episodes)
  const title = episodes.map((episode) => episode.title).join(' · ')
  const actualRuntime = file?.durationSeconds ? formatTime(file.durationSeconds) : null
  const frameTitle = split
    ? 'Split into one file per episode'
    : archived
      ? 'Source file archived after a split'
      : combined
        ? `One file holds ${formatEpisodeRange(episodes)}`
        : potential
          ? 'Flagged as a possible two-episode file'
          : 'Single-episode file'

  return (
    <div className="episode-row">
      <div className="episode-row-main">
        <Link
          className="episode-action"
          to={`/episodes/${primary.id}/review`}
          aria-label={`Review ${code} ${title}`}
          title={`Review ${code}${split ? ' or re-split' : ''}`}
        >
          <Icon name="scissors" size={13} />
        </Link>
        <span
          className={`episode-frame${combined ? ' double' : ''}${done ? ' done' : potential ? ' potential' : ''}`}
          title={frameTitle}
        >
          <span className="frame-box" />
          {combined && <span className="frame-box" />}
        </span>
        <span className="episode-code">{code}</span>
        <span className="episode-title">{title}</span>
        <span className="episode-runtime">
          {runtimeLabel(episodes)}
          {actualRuntime && <span className="episode-runtime-actual">· {actualRuntime}</span>}
        </span>
        <span
          className="episode-source"
          title={
            files.length
              ? files.map((item) => item.filePath).join('\n')
              : 'No file mapped to this episode'
          }
        >
          {file ? (
            <span className="episode-file-name">{baseName(file.filePath)}</span>
          ) : (
            <span className="muted">No file</span>
          )}
        </span>
      </div>
      {splitOutputs.length > 0 && (
        <div className="episode-lineage">
          <span className="episode-lineage-label">Split</span>
          {splitOutputs.map((output) => (
            <span
              key={output.id}
              className="split-chip"
              title={`${output.finalPath}${output.durationSeconds ? ` · ${formatTime(output.durationSeconds)}` : ''}`}
            >
              {baseName(output.finalPath)}
              {output.durationSeconds ? ` · ${formatTime(output.durationSeconds)}` : ''}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}
