import type {
  BackendLibrary,
  BackendLibraryRoot,
  BackendLibraryScan,
  BackendEpisode,
  BackendSeason,
  BackendShow,
  BackendShowAction,
  BackendShowDetail,
  BackendSyncResult,
  CandidateState as ApiCandidateState,
  EpisodeReviewOut,
} from '../api/client'

export type CandidateState = ApiCandidateState
export type EpisodeStatus = 'ready' | 'potential_double' | 'reviewed'

export interface EpisodeFile {
  id: number
  filePath: string
  sourceKey: string | null
  sourceKeys: string[]
  fileSize: number | null
  durationSeconds: number | null
  coveredEpisodes: number[]
  potentialDouble: boolean
  exists: boolean
}

export interface SplitOutputFile {
  id: number
  finalPath: string
  fileSize: number | null
  durationSeconds: number | null
}

export interface Episode {
  id: string
  season: number
  number: number
  code: string
  title: string
  overview: string
  runtime: number
  airDate: string | null
  status: EpisodeStatus
  potentialDouble: boolean
  approvedAsIs: boolean
  overridePoint: number | null
  reviewedAt: string | null
  files: EpisodeFile[]
  splitOutputs: SplitOutputFile[]
}

export interface Show {
  id: string
  title: string
  year: number
  seasons: number
  seasonNumbers: number[]
  seasonIds: Record<number, number>
  genre: string
  voteAverage: number
  overview: string
  latest: string
  posterLabel: string
  /** Absolute URL (TVmaze) or a TMDB path; `posterUrl` handles both. */
  posterPath: string | null
  backdropPath: string | null
  metadataSource: 'tmdb' | 'tvmaze' | null
  candidate: CandidateState
  hidden: boolean
  pendingHide: boolean
  approved: boolean
  syncedAt: string | null
  episodes: Episode[]
  /** Sampled episode length per season, for episodes without a TMDB runtime. */
  seasonBaselines: Record<
    number,
    { minutes: number | null; source: 'measured' | 'tmdb' | null }
  >
}

export interface Library {
  id: number
  name: string
  createdAt: string | null
}

export interface LibraryRoot {
  id: number
  libraryId: number
  path: string
}

export interface LibraryScan {
  id: number
  scope: string
  libraryId: number | null
  status: string
  totalFiles: number
  processedFiles: number
  skippedFiles: number
  unchangedFiles: number
  currentFile: string | null
  errorMessage: string | null
  active: boolean
  progress: number
}

export interface LibrarySyncResult {
  synced: number
  hidden: number
}

export const ACTIVE_SCAN_STATUSES = ['pending', 'running']

export function pad(value: number): string {
  return String(value).padStart(2, '0')
}

export function episodeCode(season: number, number: number): string {
  return `S${pad(season)}E${pad(number)}`
}

/** One review unit: a single file and the episodes it still holds. */
export interface EpisodeGroup {
  id: string
  season: number
  code: string
  episodes: Episode[]
  files: EpisodeFile[]
}

export function formatEpisodeRange(episodes: Episode[]): string {
  if (episodes.length === 0) return ''
  if (episodes.length === 1) return episodes[0].code
  const season = episodes[0].season
  const numbers = episodes.map((episode) => episode.number)
  const contiguous = numbers.every(
    (number, index) => index === 0 || number === numbers[index - 1] + 1,
  )
  return contiguous
    ? `S${pad(season)}E${pad(numbers[0])}-${pad(numbers[numbers.length - 1])}`
    : `S${pad(season)}E${numbers.map((number) => pad(number)).join(',')}`
}

function dedupeEpisodeFiles(files: EpisodeFile[]): EpisodeFile[] {
  const seen = new Set<number>()
  return files.filter((file) => {
    if (seen.has(file.id)) return false
    seen.add(file.id)
    return true
  })
}

/**
 * Group a season's episodes by the source file that still holds them.
 * A dual-episode file becomes one group (S01E01-02); once it has been split
 * the episodes go back to one row each so the parts are visible.
 */
export function groupSeasonEpisodes(episodes: Episode[]): EpisodeGroup[] {
  const ordered = [...episodes].sort((a, b) => a.number - b.number)
  const byNumber = new Map(ordered.map((episode) => [episode.number, episode]))
  const assigned = new Set<string>()
  const groups: EpisodeGroup[] = []

  ordered.forEach((episode) => {
    if (assigned.has(episode.id)) return
    let members = [episode]
    const shared = episode.files.find((file) => file.coveredEpisodes.length > 1)
    if (shared) {
      const covered = shared.coveredEpisodes
        .map((number) => byNumber.get(number))
        .filter((item): item is Episode => item !== undefined && !assigned.has(item.id))
        .filter((item) => item.files.some((file) => file.id === shared.id))
        .sort((a, b) => a.number - b.number)
      // Split episodes still carry the source file; keep them separate so the
      // season page shows one row per episode with the new parts.
      if (
        shared.exists &&
        covered.length > 1 &&
        covered.every((item) => item.splitOutputs.length === 0)
      ) {
        members = covered
      }
    }
    members.forEach((member) => assigned.add(member.id))
    groups.push({
      id: members.length > 1 && shared ? `file-${shared.id}` : `episode-${episode.id}`,
      season: episode.season,
      code: formatEpisodeRange(members),
      episodes: members,
      files: dedupeEpisodeFiles(members.flatMap((member) => member.files)),
    })
  })

  return groups
}

export function findEpisodeGroup(show: Show, episode: Episode): EpisodeGroup {
  const seasonEpisodes = show.episodes.filter((item) => item.season === episode.season)
  const match = groupSeasonEpisodes(seasonEpisodes).find((group) =>
    group.episodes.some((item) => item.id === episode.id),
  )
  return (
    match ?? {
      id: `episode-${episode.id}`,
      season: episode.season,
      code: episode.code,
      episodes: [episode],
      files: episode.files,
    }
  )
}

export function isActiveScanStatus(status: string): boolean {
  return ACTIVE_SCAN_STATUSES.includes(status)
}

export function posterUrl(path: string | null, size = 'w185'): string | null {
  if (!path) return null
  if (path.startsWith('http://') || path.startsWith('https://')) return path
  return `https://image.tmdb.org/t/p/${size}${path.startsWith('/') ? path : `/${path}`}`
}

export function initials(title: string): string {
  return title
    .trim()
    .split(/\s+/)
    .map((part) => part[0] ?? '')
    .join('')
    .slice(0, 4)
    .toUpperCase()
}

function yearFromDate(date: string | null | undefined): number {
  const year = Number.parseInt(date?.slice(0, 4) ?? '', 10)
  return Number.isFinite(year) ? year : 0
}

function seasonNumber(season: BackendSeason): number {
  return season.season_number ?? 0
}

function episodeNumber(episode: { episode_number?: number | null }): number {
  return episode.episode_number ?? 0
}

function latestFromSeasons(seasons: BackendSeason[]): string {
  let latestSeason = 0
  let latestEpisode = 0

  seasons.forEach((season) => {
    const number = seasonNumber(season)
    if (number <= latestSeason) return
    const episodes = season.episodes ?? []
    if (episodes.length === 0) return
    latestSeason = number
    latestEpisode = Math.max(...episodes.map(episodeNumber))
  })

  if (!latestSeason && seasons.length > 0) {
    latestSeason = Math.max(...seasons.map(seasonNumber))
  }
  if (!latestSeason) return ''
  return episodeCode(latestSeason, latestEpisode)
}

export function adaptLibrary(raw: BackendLibrary): Library {
  return {
    id: raw.id,
    name: raw.name,
    createdAt: raw.created_at ?? null,
  }
}

export function adaptRoot(raw: BackendLibraryRoot): LibraryRoot {
  return {
    id: raw.id,
    libraryId: raw.library_id,
    path: raw.path,
  }
}

export function adaptScan(raw: BackendLibraryScan): LibraryScan {
  const total = Math.max(0, raw.total_files ?? 0)
  const processed = Math.max(0, raw.processed_files ?? 0)
  // A finished scan is 100% even when the walk skipped whole folders: those
  // files are counted in the total, so a raw processed/total can stay low.
  const finished = raw.status === 'completed' || raw.status === 'partial'
  const active = isActiveScanStatus(raw.status)
  return {
    id: raw.id,
    scope: raw.scope,
    libraryId: raw.scope_id ?? null,
    status: raw.status,
    totalFiles: total,
    processedFiles: processed,
    skippedFiles: Math.max(0, raw.skipped_files ?? 0),
    unchangedFiles: Math.max(0, raw.unchanged_files ?? 0),
    currentFile: raw.current_file ?? null,
    errorMessage: raw.error_message ?? null,
    active,
    progress:
      total > 0
        ? finished
          ? 100
          : Math.min(100, Math.round((processed / total) * 100))
        : 0,
  }
}

export function adaptSyncResult(raw: BackendSyncResult): LibrarySyncResult {
  return { synced: raw.synced, hidden: raw.hidden }
}

function adaptEpisodeRaw(raw: BackendEpisode, season: number): Episode {
  const number = episodeNumber(raw)
  const files = (raw.files ?? []).map((file) => ({
    id: file.id,
    filePath: file.file_path,
    sourceKey: file.source_key ?? null,
    sourceKeys: file.source_keys ?? [],
    fileSize: file.file_size ?? null,
    durationSeconds: file.duration_seconds ?? null,
    coveredEpisodes: file.covered_episodes ?? [],
    potentialDouble: Boolean(file.potential_double),
    exists: file.exists ?? true,
  }))
  const potentialDouble =
    Boolean(raw.potential_double) ||
    (raw.files ?? []).some((file) => Boolean(file.potential_double))
  const approvedAsIs = Boolean(raw.approved_as_is)
  const overridePoint = raw.override_point ?? null
  const reviewedAt = raw.reviewed_at ?? null
  const splitOutputs = (raw.split_outputs ?? []).map((output) => ({
    id: output.id,
    finalPath: output.final_path,
    fileSize: output.file_size ?? null,
    durationSeconds: output.duration_seconds ?? null,
  }))
  const status = reviewedAt || approvedAsIs || overridePoint !== null || splitOutputs.length > 0
    ? 'reviewed'
    : potentialDouble
      ? 'potential_double'
      : 'ready'

  return {
    id: String(raw.id),
    season,
    number,
    code: episodeCode(season, number),
    title: raw.title || `Episode ${number}`,
    overview: raw.overview ?? '',
    runtime: raw.runtime_minutes ?? 0,
    airDate: raw.air_date ?? null,
    status,
    potentialDouble,
    approvedAsIs,
    overridePoint,
    reviewedAt,
    files,
    splitOutputs,
  }
}

export function adaptShow(raw: BackendShow): Show {
  const title = raw.title || 'Untitled show'
  const seasons = Array.isArray(raw.seasons) ? raw.seasons : []
  const seasonNumbers = seasons.map(seasonNumber).filter((number) => number > 0)
  const seasonIds: Record<number, number> = {}
  seasons.forEach((season) => {
    const number = seasonNumber(season)
    if (number > 0) seasonIds[number] = season.id
  })
  const episodes = seasons.flatMap((season) =>
    (season.episodes ?? []).map((episode) =>
      adaptEpisodeRaw(episode, seasonNumber(season) || 1),
    ),
  )
  const latest = latestFromSeasons(seasons)
  const seasonBaselines: Show['seasonBaselines'] = {}
  seasons.forEach((season) => {
    const number = seasonNumber(season)
    if (number > 0) {
      seasonBaselines[number] = {
        minutes: season.runtime_baseline_minutes ?? null,
        source: season.runtime_baseline_source ?? null,
      }
    }
  })

  return {
    id: String(raw.id),
    title,
    year: yearFromDate(raw.first_air_date),
    // The list endpoint sends no seasons array, only the count.
    seasons: raw.season_count ?? (seasonNumbers.length || seasons.length),
    seasonNumbers,
    seasonIds,
    genre: 'TV series',
    voteAverage: raw.vote_average ?? 0,
    overview: raw.overview ?? '',
    latest,
    posterLabel: initials(title),
    posterPath: raw.poster_url ?? raw.poster_path ?? null,
    backdropPath: raw.backdrop_path ?? null,
    metadataSource:
      raw.metadata_source === 'tmdb' || raw.metadata_source === 'tvmaze'
        ? raw.metadata_source
        : null,
    candidate: raw.candidate_state,
    hidden: Boolean(raw.hidden),
    pendingHide: Boolean(raw.pending_hide),
    approved: Boolean(raw.approved),
    syncedAt: raw.synced_at ?? null,
    episodes,
    seasonBaselines,
  }
}

export function adaptShowDetail(raw: BackendShowDetail): Show {
  const show = adaptShow(raw)
  const seasons = raw.seasons ?? []
  const seasonNumbers = seasons
    .map(seasonNumber)
    .filter((number) => number > 0)
  const episodes = seasons.flatMap((season) =>
    (season.episodes ?? []).map((episode) =>
      adaptEpisodeRaw(episode, seasonNumber(season) || 1),
    ),
  )

  return {
    ...show,
    seasons: seasonNumbers.length || seasons.length,
    seasonNumbers,
    episodes,
    latest: latestFromSeasons(seasons),
  }
}

export function applyShowAction(show: Show, action: BackendShowAction): Show {
  return {
    ...show,
    candidate: action.candidate_state,
    hidden: Boolean(action.hidden),
    pendingHide: Boolean(action.pending_hide),
    approved: Boolean(action.approved),
  }
}

export function applyEpisodeReview(
  show: Show,
  episodeId: string,
  review: EpisodeReviewOut,
): Show {
  const reviewedAt = review.reviewed_at ?? null
  const approvedAsIs = Boolean(review.approved_as_is)
  const overridePoint = review.override_point ?? null
  const potentialDouble = Boolean(review.potential_double)
  const status: EpisodeStatus =
    reviewedAt || approvedAsIs || overridePoint !== null
      ? 'reviewed'
      : potentialDouble
        ? 'potential_double'
        : 'ready'

  return {
    ...show,
    episodes: show.episodes.map((episode) =>
      episode.id === episodeId
        ? {
            ...episode,
            status,
            potentialDouble,
            approvedAsIs,
            overridePoint,
            reviewedAt,
          }
        : episode,
    ),
  }
}

export function findShowEpisode(
  shows: Show[],
  episodeId: string | undefined,
): { show: Show; episode: Episode } | undefined {
  if (!episodeId) return undefined
  for (const show of shows) {
    const episode = show.episodes.find((item) => item.id === episodeId)
    if (episode) return { show, episode }
  }
  return undefined
}
