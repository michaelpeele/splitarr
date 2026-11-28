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
  current_file?: string | null
  error_message?: string | null
}

export interface BackendSyncResult {
  synced: number
  hidden: number
}

export interface BackendShow extends RuntimeThresholdFields {
  id: number
  tmdb_id?: number | null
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
  file_size?: number | null
  duration_seconds?: number | null
  last_probed_at?: string | null
  potential_double?: boolean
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
  has_files?: boolean
  is_split?: boolean
  potential_double?: boolean
  approved_as_is?: boolean
  override_point?: number | null
  reviewed_at?: string | null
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
  episodes?: BackendEpisode[]
}

export interface BackendShowDetail extends BackendShow {
  seasons: BackendSeason[]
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
  source_path?: string | null
  original_filename?: string | null
  status: string
  expected_episodes: number
  detection_method?: string | null
  split_points_json: string
  selected_point?: number | null
  parent_job_id?: number | null
  error_message?: string | null
  created_at?: string | null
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
    const qs = status ? `?status=${status}` : ''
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
  cancelJob: (id: number) =>
    request<any>(`/queue/${id}/cancel`, { method: 'POST' }),
  startScan: () => request<any>(`/queue/scan`, { method: 'POST' }),
  getScan: (id: number) => request<any>(`/queue/scans/${id}`),
  getJobFrames: (id: number) => request<ReviewFrame[]>(`/queue/${id}/frames`),

  // Settings
  getSettings: () => request<Record<string, any>>('/settings'),
  updateSetting: (key: string, value: any) =>
    request(`/settings/${key}`, {
      method: 'PUT',
      body: JSON.stringify(value),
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

  // Shows
  getShows: (libraryId?: number) => {
    const qs = libraryId === undefined ? '' : `?library_id=${libraryId}`
    return request<BackendShow[]>(`/shows${qs}`)
  },
  getShow: (showId: number) => request<BackendShowDetail>(`/shows/${showId}`),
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
