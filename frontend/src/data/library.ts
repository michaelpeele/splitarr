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
}

export interface Show {
  id: string
  title: string
  year: number
  seasons: number
  seasonNumbers: number[]
  seasonIds: Record<number, number>
  genre: string
  overview: string
  latest: string
  posterLabel: string
  posterPath: string | null
  candidate: CandidateState
  hidden: boolean
  pendingHide: boolean
  approved: boolean
  syncedAt: string | null
  episodes: Episode[]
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
  return {
    id: raw.id,
    scope: raw.scope,
    libraryId: raw.scope_id ?? null,
    status: raw.status,
    totalFiles: total,
    processedFiles: processed,
    currentFile: raw.current_file ?? null,
    errorMessage: raw.error_message ?? null,
    active: isActiveScanStatus(raw.status),
    progress: total > 0 ? Math.min(100, Math.round((processed / total) * 100)) : 0,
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
  }))
  const potentialDouble =
    Boolean(raw.potential_double) ||
    (raw.files ?? []).some((file) => Boolean(file.potential_double))
  const approvedAsIs = Boolean(raw.approved_as_is)
  const overridePoint = raw.override_point ?? null
  const reviewedAt = raw.reviewed_at ?? null
  const status = reviewedAt || approvedAsIs || overridePoint !== null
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

  return {
    id: String(raw.id),
    title,
    year: yearFromDate(raw.first_air_date),
    seasons: seasonNumbers.length || seasons.length,
    seasonNumbers,
    seasonIds,
    genre: 'TV series',
    overview: raw.overview ?? '',
    latest,
    posterLabel: initials(title),
    posterPath: raw.poster_path ?? null,
    candidate: raw.candidate_state,
    hidden: Boolean(raw.hidden),
    pendingHide: Boolean(raw.pending_hide),
    approved: Boolean(raw.approved),
    syncedAt: raw.synced_at ?? null,
    episodes,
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
