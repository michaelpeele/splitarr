const API_BASE = '/api/v1'

export type CandidateState = 'off' | 'pending' | 'ready'
export type ThresholdSource = 'global' | 'show' | 'season'

export interface RuntimeThresholdFields {
  runtime_multiplier: number
  runtime_min_delta_minutes: number
  runtime_multiplier_source: ThresholdSource
  runtime_min_delta_minutes_source: ThresholdSource
}

export interface BackendLibrary {
  id: number
  name: string
  created_at?: string | null
}

export interface BackendLibraryRoot {
  id: number
  library_id: number
  path: string
}

export interface BackendLibraryScan {
  id: number
  scope: string
  scope_id?: number | null
  status: string
  total_files: number
  processed_files: number
  skipped_files?: number
  unchanged_files?: number
  current_file?: string | null
  error_message?: string | null
}

export interface BackendSyncResult {
  synced: number
  hidden: number
}

export interface BackendShow extends RuntimeThresholdFields {
  id: number
  season_count?: number
  tmdb_id?: number | null
  tvmaze_id?: number | null
  metadata_source?: 'tmdb' | 'tvmaze' | null
  poster_url?: string | null
  title?: string | null
  overview?: string | null
  poster_path?: string | null
  backdrop_path?: string | null
  first_air_date?: string | null
  vote_average?: number | null
  approved: boolean
  hidden: boolean
  pending_hide: boolean
  candidate_state: CandidateState
  synced_at?: string | null
  seasons?: BackendSeason[]
}

export interface BackendEpisodeFile {
  id: number
  file_path: string
  source_key?: string | null
  source_keys?: string[]
  covered_episodes?: number[]
  file_size?: number | null
  duration_seconds?: number | null
  last_probed_at?: string | null
  potential_double?: boolean
  exists?: boolean
}

export interface BackendSplitOutputFile {
  id: number
  final_path: string
  file_size?: number | null
  duration_seconds?: number | null
}

export interface BackendEpisode {
  id: number
  season_id: number
  episode_number?: number | null
  tmdb_id?: number | null
  title?: string | null
  overview?: string | null
  runtime_minutes?: number | null
  air_date?: string | null
  files?: BackendEpisodeFile[]
  split_outputs?: BackendSplitOutputFile[]
  has_files?: boolean
  is_split?: boolean
  potential_double?: boolean
  approved_as_is?: boolean
  override_point?: number | null
  reviewed_at?: string | null
}

export interface BackendEpisodeContext {
  id: number
  show_id: number
  season_id: number
  season_number?: number | null
  episode_number?: number | null
}

export interface FlaggedEpisode {
  id: number
  show_id: number
  show_title: string
  season_number?: number | null
  episode_number?: number | null
  title?: string | null
  file_path?: string | null
  duration_seconds?: number | null
}

export interface BackendPaths {
  output_folder: string
  output_folder_source: 'setting' | 'env' | 'media'
  output_folder_exists: boolean
  host_output_folder?: string | null
  output_mode?: 'source' | 'folder'
  archive_folder?: string
  archive_folder_source?: 'setting' | 'source'
  archive_retention_days?: number
  archive_original?: boolean
  host_media_folder?: string | null
  plex_linked?: boolean
  plex_account_name?: string | null
  plex_server_name?: string | null
  plex_refresh_on_split?: boolean
}

export interface BackendPlexStatus {
  linked: boolean
  account_name?: string | null
  server_name?: string | null
  server_url?: string | null
  machine_id?: string | null
  media_root?: string | null
  refresh_on_split: boolean
  last_status?: string | null
  last_at?: string | null
}

export interface BackendPlexOAuthStart {
  pin_id: number
  auth_url: string
}

export interface BackendPlexOAuthPoll {
  status: 'pending' | 'linked'
  account_name?: string | null
  server_name?: string | null
  server_url?: string | null
}

export interface BackendArchivedFile {
  id: number
  original_path: string
  archive_path: string
  split_job_id?: number | null
  file_size?: number | null
  archived_at?: string | null
  exists: boolean
}

export interface EpisodeReviewOut {
  id: number
  approved_as_is: boolean
  override_point: number | null
  reviewed_at: string | null
  potential_double: boolean
}

export interface BackendSeason extends RuntimeThresholdFields {
  id: number
  series_id: number
  season_number?: number | null
  tmdb_id?: number | null
  runtime_baseline_minutes?: number | null
  runtime_baseline_source?: 'measured' | 'tmdb' | null
  episodes?: BackendEpisode[]
}

export interface BackendShowDetail extends BackendShow {
  seasons: BackendSeason[]
}

export interface BackendMetadataCandidate {
  provider: 'tmdb' | 'tvmaze'
  id: number
  title: string
  year?: number | null
  poster_url?: string | null
  overview?: string | null
}

export interface BackendMetadataSearch {
  query: string
  results: BackendMetadataCandidate[]
}

export interface BackendShowAction {
  id: number
  candidate_state: CandidateState
  approved: boolean
  hidden: boolean
  pending_hide: boolean
}

export interface BackendJob {
  id: number
  episode_file_id?: number | null
  source_path?: string | null
  original_filename?: string | null
  status: string
  expected_episodes: number
  detection_method?: string | null
  split_points_json: string
  selected_point?: number | null
  parent_job_id?: number | null
  kind?: string
  publish_status?: string | null
  archived_path?: string | null
  error_message?: string | null
  created_at?: string | null
}

export interface SplitOutput {
  id: number
  final_path: string
  file_size?: number | null
  duration_seconds?: number | null
}

export interface QueueReviewOut {
  queued: number
  skipped: number
  job_ids: number[]
}

export interface BatchOut {
  updated: number
  skipped: number
  job_ids: number[]
}

export interface BackendSplitPointHistory {
  id: number
  split_job_id?: number | null
  selected_time?: number | null
  total_duration?: number | null
  fraction?: number | null
  method?: string | null
  was_correct: boolean
  created_at?: string | null
}

export interface BackendShowProfile {
  id: number
  series_id: number
  auto_split_enabled: number
  preference: 'split_always' | 'split_never' | 'review_first'
  median_fraction?: number | null
  fraction_count: number
  history: BackendSplitPointHistory[]
}

export interface ReviewFrame {
  timestamp: number
  url: string
}

export interface ResplitOut {
  status: string
  job_id: number
  parent_job_id: number
  selected_point: number
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const text = await res.text()
    let detail = text
    try {
      const body = JSON.parse(text)
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      // Keep the raw response when it is not JSON.
    }
    throw new Error(detail ? `${res.status}: ${detail}` : `API error: ${res.status}`)
  }
  return res.json()
}

export const api = {
  // Queue
  getQueue: (status?: string) => {
    // "all" is a UI filter, not a job status; omitting the query keeps every row.
    const qs = status && status !== 'all' ? `?status=${status}` : ''
    return request<any[]>(`/queue${qs}`)
  },
  getJob: (id: number) => request<any>(`/queue/${id}`),
  approveJob: (id: number, selectedTime?: number) =>
    request<any>(`/queue/${id}/approve`, {
      method: 'POST',
      body: JSON.stringify({ selected_time: selectedTime }),
    }),
  rejectJob: (id: number) =>
    request<any>(`/queue/${id}/reject`, { method: 'POST' }),
  manualSplit: (id: number, time: number) =>
    request<any>(`/queue/${id}/manual`, {
      method: 'POST',
      body: JSON.stringify({ selected_time: time }),
    }),
  resplitJob: (id: number, selectedPoint: number) =>
    request<ResplitOut>(`/queue/${id}/resplit`, {
      method: 'POST',
      body: JSON.stringify({ selected_point: selectedPoint }),
    }),
  mergeJob: (id: number) =>
    request<{ status: string; job_id: number; parent_job_id: number }>(
      `/queue/${id}/merge`,
      { method: 'POST' },
    ),
  cancelJob: (id: number) =>
    request<any>(`/queue/${id}/cancel`, { method: 'POST' }),
  queueReviewJobs: (scope: 'episode' | 'season' | 'show', id: number) =>
    request<QueueReviewOut>('/queue/review', {
      method: 'POST',
      body: JSON.stringify({ scope, id }),
    }),
  queueReviewJobsBatch: (episodeIds: number[]) =>
    request<QueueReviewOut>('/queue/review-batch', {
      method: 'POST',
      body: JSON.stringify({ episode_ids: episodeIds }),
    }),
  batchApproveJobs: (jobIds: number[]) =>
    request<BatchOut>('/queue/batch/approve', {
      method: 'POST',
      body: JSON.stringify({ job_ids: jobIds }),
    }),
  batchCancelJobs: (jobIds: number[]) =>
    request<BatchOut>('/queue/batch/cancel', {
      method: 'POST',
      body: JSON.stringify({ job_ids: jobIds }),
    }),
  startScan: () => request<any>(`/queue/scan`, { method: 'POST' }),
  getScan: (id: number) => request<any>(`/queue/scans/${id}`),
  getJobFrames: (id: number) => request<ReviewFrame[]>(`/queue/${id}/frames`),
  getJobOutputs: (id: number) =>
    request<SplitOutput[]>(`/queue/${id}/outputs`),

  // Settings
  getSettings: () => request<Record<string, any>>('/settings'),
  getPaths: () => request<BackendPaths>('/settings/paths'),
  updateSetting: (key: string, value: any) =>
    request(`/settings/${key}`, {
      method: 'PUT',
      body: JSON.stringify(value),
    }),

  // Plex (optional link: post-split library scans)
  getPlexStatus: () => request<BackendPlexStatus>('/plex/status'),
  startPlexOAuth: () =>
    request<BackendPlexOAuthStart>('/plex/oauth/start', { method: 'POST' }),
  pollPlexOAuth: (pinId: number) =>
    request<BackendPlexOAuthPoll>(`/plex/oauth/poll/${pinId}`),
  updatePlexSettings: (body: {
    server_url?: string
    media_root?: string
    refresh_on_split?: boolean
  }) =>
    request<BackendPlexStatus>('/plex/settings', {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  refreshPlex: () =>
    request<BackendPlexStatus>('/plex/refresh', { method: 'POST' }),
  unlinkPlex: () =>
    request<BackendPlexStatus>('/plex/link', { method: 'DELETE' }),

  // Archive of pre-split originals
  getArchive: () => request<BackendArchivedFile[]>('/archive'),
  purgeArchive: () =>
    request<{ deleted: number; remaining: number }>('/archive/purge', {
      method: 'POST',
    }),

  // Folders
  getFolders: () => request<any[]>('/folders'),
  addFolder: (folder: { path: string; recursive?: boolean; enabled?: boolean }) =>
    request<any>('/folders', {
      method: 'POST',
      body: JSON.stringify(folder),
    }),
  deleteFolder: (id: number) =>
    request<any>(`/folders/${id}`, { method: 'DELETE' }),

  // Libraries
  getLibraries: () => request<BackendLibrary[]>('/libraries'),
  createLibrary: (name: string) =>
    request<BackendLibrary>('/libraries', {
      method: 'POST',
      body: JSON.stringify({ name }),
    }),
  deleteLibrary: (id: number) =>
    request<{ status: string; id: number }>(`/libraries/${id}`, {
      method: 'DELETE',
    }),
  getRoots: (libraryId: number) =>
    request<BackendLibraryRoot[]>(`/libraries/${libraryId}/roots`),
  addRoot: (libraryId: number, path: string) =>
    request<BackendLibraryRoot>(`/libraries/${libraryId}/roots`, {
      method: 'POST',
      body: JSON.stringify({ path }),
    }),
  deleteRoot: (libraryId: number, rootId: number) =>
    request<{ status: string; id: number }>(
      `/libraries/${libraryId}/roots/${rootId}`,
      { method: 'DELETE' },
    ),
  startLibraryScan: (libraryId: number) =>
    request<BackendLibraryScan>(`/libraries/${libraryId}/scan`, {
      method: 'POST',
    }),
  probeLibrary: (libraryId: number) =>
    request<BackendLibraryScan>(`/libraries/${libraryId}/probe`, {
      method: 'POST',
    }),
  syncLibrary: (libraryId: number) =>
    request<BackendSyncResult>(`/libraries/${libraryId}/sync`, {
      method: 'POST',
    }),

  // Scoped metadata scans (explicit library_id; one active scan at a time)
  scanShow: (showId: number, libraryId: number) =>
    request<BackendLibraryScan>(`/shows/${showId}/scan`, {
      method: 'POST',
      body: JSON.stringify({ library_id: libraryId }),
    }),
  probeShow: (showId: number, libraryId: number) =>
    request<BackendLibraryScan>(`/shows/${showId}/probe`, {
      method: 'POST',
      body: JSON.stringify({ library_id: libraryId }),
    }),
  scanSeason: (seasonId: number, libraryId: number) =>
    request<BackendLibraryScan>(`/seasons/${seasonId}/scan`, {
      method: 'POST',
      body: JSON.stringify({ library_id: libraryId }),
    }),
  scanEpisode: (episodeId: number, libraryId: number) =>
    request<BackendLibraryScan>(`/episodes/${episodeId}/scan`, {
      method: 'POST',
      body: JSON.stringify({ library_id: libraryId }),
    }),

  // Library scans
  getActiveLibraryScan: () =>
    request<BackendLibraryScan | null>('/library-scans/active'),
  getLibraryScan: (scanId: number) =>
    request<BackendLibraryScan>(`/library-scans/${scanId}`),
  stopLibraryScan: (scanId: number) =>
    request<BackendLibraryScan>(`/library-scans/${scanId}/stop`, {
      method: 'POST',
    }),

  // Episodes
  approveAsIs: (episodeId: number) =>
    request<EpisodeReviewOut>(`/episodes/${episodeId}/approve-as-is`, {
      method: 'POST',
    }),
  batchApproveEpisodesAsIs: (episodeIds: number[]) =>
    request<BatchOut>('/episodes/batch/approve-as-is', {
      method: 'POST',
      body: JSON.stringify({ episode_ids: episodeIds }),
    }),
  overrideEpisode: (episodeId: number, selectedTime: number) =>
    request<EpisodeReviewOut>(`/episodes/${episodeId}/override`, {
      method: 'POST',
      body: JSON.stringify({ selected_time: selectedTime }),
    }),
  clearReview: (episodeId: number) =>
    request<EpisodeReviewOut>(`/episodes/${episodeId}/clear-review`, {
      method: 'POST',
    }),
  getEpisodeHistory: (episodeId: number) =>
    request<BackendJob[]>(`/episodes/${episodeId}/history`),
  getEpisodeContext: (episodeId: number) =>
    request<BackendEpisodeContext>(`/episodes/${episodeId}/context`),
  getFlaggedEpisodes: () => request<FlaggedEpisode[]>('/episodes/flagged'),

  // Shows
  getShows: (libraryId?: number) => {
    const qs = libraryId === undefined ? '' : `?library_id=${libraryId}`
    return request<BackendShow[]>(`/shows${qs}`)
  },
  getShow: (showId: number) => request<BackendShowDetail>(`/shows/${showId}`),
  searchShowMetadata: (showId: number, query: string) =>
    request<BackendMetadataSearch>(
      `/shows/${showId}/metadata/search?query=${encodeURIComponent(query)}`,
    ),
  setShowMetadata: (
    showId: number,
    body: { provider: 'tmdb' | 'tvmaze' | null; id?: number | null },
  ) =>
    request<BackendShowDetail>(`/shows/${showId}/metadata`, {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  getShowProfile: (showId: number) =>
    request<BackendShowProfile>(`/shows/${showId}/profile`),
  updateShowProfile: (
    showId: number,
    body: {
      auto_split_enabled: number
      preference: 'split_always' | 'split_never' | 'review_first'
    },
  ) =>
    request<BackendShowProfile>(`/shows/${showId}/profile`, {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  setShowState: (showId: number, candidateState: CandidateState) =>
    request<BackendShowAction>(`/shows/${showId}/state`, {
      method: 'PUT',
      body: JSON.stringify({ candidate_state: candidateState }),
    }),
  approveShow: (showId: number) =>
    request<BackendShowAction>(`/shows/${showId}/approve`, { method: 'POST' }),
  unapproveShow: (showId: number) =>
    request<BackendShowAction>(`/shows/${showId}/unapprove`, { method: 'POST' }),
  hideShow: (showId: number) =>
    request<BackendShowAction>(`/shows/${showId}/hide`, { method: 'POST' }),
  unhideShow: (showId: number) =>
    request<BackendShowAction>(`/shows/${showId}/unhide`, { method: 'POST' }),
}
