import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { api, type BackendShowAction, type EpisodeReviewOut } from '../api/client'
import {
  adaptLibrary,
  adaptRoot,
  adaptScan,
  adaptShow,
  adaptShowDetail,
  adaptSyncResult,
  applyEpisodeReview,
  applyShowAction,
  type CandidateState,
  type Library,
  type LibraryRoot,
  type LibraryScan,
  type LibrarySyncResult,
  type Show,
} from '../data/library'

const STORAGE_KEY = 'splitarr.selectedLibraryId'

// Progress polls once per second; reload the grid every this many polls so a
// long scan fills in posters while it runs without hammering the shows endpoint.
const MID_SCAN_RELOAD_POLLS = 3

interface LibraryValue {
  libraries: Library[]
  selectedLibraryId: number | null
  selectedLibrary: Library | null
  shows: Show[]
  roots: LibraryRoot[]
  scan: LibraryScan | null
  loading: boolean
  error: string
  refresh: () => Promise<void>
  selectLibrary: (libraryId: number) => void
  getShow: (showId: string | undefined) => Show | undefined
  loadShow: (showId: string, force?: boolean) => Promise<Show | null>
  setCandidate: (showId: string, state: CandidateState) => Promise<void>
  hideShow: (showId: string) => Promise<void>
  unhideShow: (showId: string) => Promise<void>
  approveShow: (showId: string) => Promise<void>
  unapproveShow: (showId: string) => Promise<void>
  approveEpisodeAsIs: (episodeId: string) => Promise<EpisodeReviewOut>
  overrideEpisode: (episodeId: string, selectedTime: number) => Promise<EpisodeReviewOut>
  clearEpisodeReview: (episodeId: string) => Promise<EpisodeReviewOut>
  syncLibrary: () => Promise<LibrarySyncResult | null>
  startScan: () => Promise<LibraryScan | null>
  startProbe: () => Promise<LibraryScan | null>
  startScopedProbe: (
    showId: number | string,
    libraryId: number,
  ) => Promise<LibraryScan | null>
  startScopedScan: (
    kind: 'show' | 'season' | 'episode',
    targetId: number | string,
    libraryId: number,
  ) => Promise<LibraryScan | null>
  stopScan: () => Promise<void>
  createLibrary: (name: string) => Promise<Library | null>
  deleteLibrary: (libraryId: number) => Promise<boolean>
  addRoot: (libraryId: number, path: string) => Promise<LibraryRoot | null>
  deleteRoot: (libraryId: number, rootId: number) => Promise<boolean>
}

const LibraryContext = createContext<LibraryValue | null>(null)

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

function storedLibraryId(): number | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const value = Number(raw)
    return Number.isInteger(value) && value > 0 ? value : null
  } catch {
    return null
  }
}

function saveLibraryId(id: number | null): void {
  try {
    if (id === null) window.localStorage.removeItem(STORAGE_KEY)
    else window.localStorage.setItem(STORAGE_KEY, String(id))
  } catch {
    // Storage is optional. Ignore private mode and quota errors.
  }
}

export function LibraryProvider({ children }: { children: ReactNode }) {
  const [libraries, setLibraries] = useState<Library[]>([])
  const [selectedLibraryId, setSelectedLibraryId] = useState<number | null>(null)
  const [shows, setShows] = useState<Show[]>([])
  const [roots, setRoots] = useState<LibraryRoot[]>([])
  const [details, setDetails] = useState<Record<string, Show>>({})
  const [scan, setScan] = useState<LibraryScan | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const selectedRef = useRef<number | null>(null)
  const detailsRef = useRef<Record<string, Show>>({})

  useEffect(() => {
    selectedRef.current = selectedLibraryId
  }, [selectedLibraryId])

  useEffect(() => {
    detailsRef.current = details
  }, [details])

  const chooseLibraryId = useCallback((items: Library[]): number | null => {
    const current = selectedRef.current
    if (current && items.some((item) => item.id === current)) return current
    const saved = storedLibraryId()
    if (saved && items.some((item) => item.id === saved)) return saved
    return items[0]?.id ?? null
  }, [])

  const loadLibrariesOnly = useCallback(async (): Promise<number | null> => {
    const raw = await api.getLibraries()
    const items = raw.map(adaptLibrary)
    const target = chooseLibraryId(items)
    setLibraries(items)
    selectedRef.current = target
    setSelectedLibraryId(target)
    saveLibraryId(target)
    return target
  }, [chooseLibraryId])

  const loadLibraryData = useCallback(async (libraryId: number | null) => {
    if (libraryId === null) {
      setShows([])
      setRoots([])
      setScan(null)
      return
    }
    const [showRows, rootRows, activeScan] = await Promise.all([
      api.getShows(libraryId),
      api.getRoots(libraryId),
      // A scan started before this page loaded must still be visible; without
      // it the toolbar looks idle and clicking Scan returns a 409.
      api.getActiveLibraryScan().catch(() => null),
    ])
    setShows(showRows.map(adaptShow))
    setRoots(rootRows.map(adaptRoot))
    setScan(activeScan ? adaptScan(activeScan) : null)
  }, [])

  const reloadShows = useCallback(async (libraryId: number | null) => {
    if (libraryId === null) {
      setShows([])
      return
    }
    const rows = await api.getShows(libraryId)
    setShows(rows.map(adaptShow))
  }, [])

  const clearDetailCache = useCallback(() => {
    detailsRef.current = {}
    setDetails({})
  }, [])

  const reloadAfterScan = useCallback(
    async (libraryId: number | null) => {
      await reloadShows(libraryId)
      clearDetailCache()
    },
    [reloadShows, clearDetailCache],
  )

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoading(true)
      setError('')
      try {
        const raw = await api.getLibraries()
        if (cancelled) return
        const items = raw.map(adaptLibrary)
        const target = chooseLibraryId(items)
        setLibraries(items)
        selectedRef.current = target
        setSelectedLibraryId(target)
        saveLibraryId(target)
      } catch (err) {
        if (!cancelled) setError(errorMessage(err))
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [chooseLibraryId])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    ;(async () => {
      try {
        await loadLibraryData(selectedLibraryId)
      } catch (err) {
        if (!cancelled) setError(errorMessage(err))
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [selectedLibraryId, loadLibraryData])

  const refresh = useCallback(async () => {
    setError('')
    setLoading(true)
    try {
      const target = await loadLibrariesOnly()
      await loadLibraryData(target)
      clearDetailCache()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [loadLibrariesOnly, loadLibraryData, clearDetailCache])

  const selectLibrary = useCallback((libraryId: number) => {
    selectedRef.current = libraryId
    setSelectedLibraryId(libraryId)
    saveLibraryId(libraryId)
    setError('')
  }, [])

  const getShow = useCallback(
    (showId: string | undefined) => {
      if (!showId) return undefined
      return details[showId] ?? shows.find((item) => item.id === showId)
    },
    [details, shows],
  )

  const loadShow = useCallback(async (showId: string, force = false): Promise<Show | null> => {
    const cached = detailsRef.current[showId]
    // A show detail can go stale after a split, so callers that need the
    // current season state (split outputs included) ask for a fresh read.
    if (cached && !force) return cached
    const numericId = Number(showId)
    if (!Number.isInteger(numericId) || numericId <= 0) {
      setError(`Invalid show id: ${showId}`)
      return null
    }
    try {
      const raw = await api.getShow(numericId)
      const detail = adaptShowDetail(raw)
      const next = { ...detailsRef.current, [detail.id]: detail }
      detailsRef.current = next
      setDetails(next)
      setError('')
      return detail
    } catch (err) {
      setError(errorMessage(err))
      return null
    }
  }, [])

  const patchShow = useCallback((showId: string, action: BackendShowAction) => {
    setShows((current) =>
      current.map((item) =>
        item.id === showId ? applyShowAction(item, action) : item,
      ),
    )
    const cached = detailsRef.current[showId]
    if (!cached) return
    const next = { ...detailsRef.current, [showId]: applyShowAction(cached, action) }
    detailsRef.current = next
    setDetails(next)
  }, [])

  const setCandidate = useCallback(
    async (showId: string, state: CandidateState) => {
      try {
        const action = await api.setShowState(Number(showId), state)
        patchShow(showId, action)
        setError('')
      } catch (err) {
        setError(errorMessage(err))
      }
    },
    [patchShow],
  )

  const hideShow = useCallback(
    async (showId: string) => {
      try {
        const action = await api.hideShow(Number(showId))
        patchShow(showId, action)
        setError('')
      } catch (err) {
        setError(errorMessage(err))
      }
    },
    [patchShow],
  )

  const unhideShow = useCallback(
    async (showId: string) => {
      try {
        const action = await api.unhideShow(Number(showId))
        patchShow(showId, action)
        setError('')
      } catch (err) {
        setError(errorMessage(err))
      }
    },
    [patchShow],
  )

  const approveShow = useCallback(
    async (showId: string) => {
      try {
        const action = await api.approveShow(Number(showId))
        patchShow(showId, action)
        setError('')
      } catch (err) {
        setError(errorMessage(err))
      }
    },
    [patchShow],
  )

  const unapproveShow = useCallback(
    async (showId: string) => {
      try {
        const action = await api.unapproveShow(Number(showId))
        patchShow(showId, action)
        setError('')
      } catch (err) {
        setError(errorMessage(err))
      }
    },
    [patchShow],
  )

  const patchEpisodeReview = useCallback((review: EpisodeReviewOut) => {
    const episodeId = String(review.id)
    const containsEpisode = (show: Show) =>
      show.episodes.some((episode) => episode.id === episodeId)

    setShows((current) =>
      current.map((show) =>
        containsEpisode(show) ? applyEpisodeReview(show, episodeId, review) : show,
      ),
    )

    let changed = false
    const nextDetails: Record<string, Show> = {}
    Object.entries(detailsRef.current).forEach(([showId, show]) => {
      if (containsEpisode(show)) {
        nextDetails[showId] = applyEpisodeReview(show, episodeId, review)
        changed = true
      } else {
        nextDetails[showId] = show
      }
    })
    if (changed) {
      detailsRef.current = nextDetails
      setDetails(nextDetails)
    }
  }, [])

  const runEpisodeReview = useCallback(
    async (action: () => Promise<EpisodeReviewOut>): Promise<EpisodeReviewOut> => {
      try {
        const review = await action()
        patchEpisodeReview(review)
        setError('')
        return review
      } catch (err) {
        setError(errorMessage(err))
        throw err
      }
    },
    [patchEpisodeReview],
  )

  const approveEpisodeAsIs = useCallback(
    (episodeId: string) => runEpisodeReview(() => api.approveAsIs(Number(episodeId))),
    [runEpisodeReview],
  )

  const overrideEpisode = useCallback(
    (episodeId: string, selectedTime: number) =>
      runEpisodeReview(() => api.overrideEpisode(Number(episodeId), selectedTime)),
    [runEpisodeReview],
  )

  const clearEpisodeReview = useCallback(
    (episodeId: string) => runEpisodeReview(() => api.clearReview(Number(episodeId))),
    [runEpisodeReview],
  )

  const syncLibrary = useCallback(async (): Promise<LibrarySyncResult | null> => {
    const libraryId = selectedRef.current
    if (libraryId === null) return null
    try {
      const result = await api.syncLibrary(libraryId)
      await refresh()
      return adaptSyncResult(result)
    } catch (err) {
      setError(errorMessage(err))
      return null
    }
  }, [refresh])

  const startScan = useCallback(async (): Promise<LibraryScan | null> => {
    const libraryId = selectedRef.current
    if (libraryId === null) return null
    try {
      const result = await api.startLibraryScan(libraryId)
      const next = adaptScan(result)
      setScan(next)
      setError('')
      return next
    } catch (err) {
      setError(errorMessage(err))
      return null
    }
  }, [])

  const startProbe = useCallback(async (): Promise<LibraryScan | null> => {
    const libraryId = selectedRef.current
    if (libraryId === null) return null
    try {
      const result = await api.probeLibrary(libraryId)
      const next = adaptScan(result)
      setScan(next)
      setError('')
      return next
    } catch (err) {
      setError(errorMessage(err))
      return null
    }
  }, [])

  const startScopedProbe = useCallback(
    async (
      showId: number | string,
      libraryId: number,
    ): Promise<LibraryScan | null> => {
      if (!Number.isInteger(libraryId) || libraryId <= 0) {
        setError('No library selected')
        return null
      }
      const id = Number(showId)
      if (!Number.isInteger(id) || id <= 0) {
        setError('Invalid probe target')
        return null
      }
      try {
        const result = await api.probeShow(id, libraryId)
        const next = adaptScan(result)
        setScan(next)
        setError('')
        return next
      } catch (err) {
        const message = errorMessage(err)
        setError(message)
        throw new Error(message)
      }
    },
    [],
  )

  const startScopedScan = useCallback(
    async (
      kind: 'show' | 'season' | 'episode',
      targetId: number | string,
      libraryId: number,
    ): Promise<LibraryScan | null> => {
      if (!Number.isInteger(libraryId) || libraryId <= 0) {
        setError('No library selected')
        return null
      }
      const id = Number(targetId)
      if (!Number.isInteger(id) || id <= 0) {
        setError('Invalid scan target')
        return null
      }
      try {
        const result =
          kind === 'show'
            ? await api.scanShow(id, libraryId)
            : kind === 'season'
              ? await api.scanSeason(id, libraryId)
              : await api.scanEpisode(id, libraryId)
        const next = adaptScan(result)
        setScan(next)
        setError('')
        return next
      } catch (err) {
        const message = errorMessage(err)
        setError(message)
        throw new Error(message)
      }
    },
    [],
  )

  const stopScan = useCallback(async () => {
    if (!scan?.active) return
    try {
      const result = await api.stopLibraryScan(scan.id)
      setScan(adaptScan(result))
      setError('')
      await reloadAfterScan(selectedRef.current)
    } catch (err) {
      setError(errorMessage(err))
    }
  }, [scan, reloadAfterScan])

  const activeScanId = scan?.active ? scan.id : null
  useEffect(() => {
    if (activeScanId === null) return
    let cancelled = false
    let polls = 0
    const timer = window.setInterval(async () => {
      try {
        const raw = await api.getLibraryScan(activeScanId)
        if (cancelled) return
        const next = adaptScan(raw)
        setScan(next)
        polls += 1
        if (next.active) {
          // Refresh the grid while scanning so shows and their posters appear
          // as they are found, not only when the whole walk finishes.
          if (polls % MID_SCAN_RELOAD_POLLS === 0) {
            try {
              await reloadShows(selectedRef.current)
            } catch {
              // A failed grid refresh must not stop progress polling.
            }
          }
          return
        }
        try {
          await reloadAfterScan(selectedRef.current)
        } catch (err) {
          if (!cancelled) setError(errorMessage(err))
        }
      } catch (err) {
        if (cancelled) return
        const message = errorMessage(err)
        setError(message)
        setScan((current) =>
          current && current.id === activeScanId
            ? { ...current, active: false, status: 'failed', errorMessage: message }
            : current,
        )
      }
    }, 1000)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [activeScanId, reloadAfterScan, reloadShows])

  const createLibrary = useCallback(
    async (name: string): Promise<Library | null> => {
      try {
        const raw = await api.createLibrary(name)
        const created = adaptLibrary(raw)
        await loadLibrariesOnly()
        selectLibrary(created.id)
        setError('')
        return created
      } catch (err) {
        setError(errorMessage(err))
        return null
      }
    },
    [loadLibrariesOnly, selectLibrary],
  )

  const deleteLibrary = useCallback(
    async (libraryId: number): Promise<boolean> => {
      try {
        await api.deleteLibrary(libraryId)
        if (selectedRef.current === libraryId) {
          selectedRef.current = null
          setSelectedLibraryId(null)
          saveLibraryId(null)
        }
        setError('')
        await loadLibrariesOnly()
        return true
      } catch (err) {
        setError(errorMessage(err))
        return false
      }
    },
    [loadLibrariesOnly],
  )

  const addRoot = useCallback(
    async (libraryId: number, path: string): Promise<LibraryRoot | null> => {
      try {
        const raw = await api.addRoot(libraryId, path)
        const root = adaptRoot(raw)
        if (selectedRef.current === libraryId) {
          setRoots((current) =>
            [...current.filter((item) => item.id !== root.id), root].sort(
              (a, b) => a.id - b.id,
            ),
          )
        }
        setError('')
        return root
      } catch (err) {
        setError(errorMessage(err))
        return null
      }
    },
    [],
  )

  const deleteRoot = useCallback(
    async (libraryId: number, rootId: number): Promise<boolean> => {
      try {
        await api.deleteRoot(libraryId, rootId)
        if (selectedRef.current === libraryId) {
          setRoots((current) => current.filter((item) => item.id !== rootId))
        }
        setError('')
        return true
      } catch (err) {
        setError(errorMessage(err))
        return false
      }
    },
    [],
  )

  const value = useMemo<LibraryValue>(() => {
    const selectedLibrary =
      libraries.find((item) => item.id === selectedLibraryId) ?? null
    return {
      libraries,
      selectedLibraryId,
      selectedLibrary,
      shows,
      roots,
      scan,
      loading,
      error,
      refresh,
      selectLibrary,
      getShow,
      loadShow,
      setCandidate,
      hideShow,
      unhideShow,
      approveShow,
      unapproveShow,
      approveEpisodeAsIs,
      overrideEpisode,
      clearEpisodeReview,
      syncLibrary,
      startScan,
      startProbe,
      startScopedProbe,
      startScopedScan,
      stopScan,
      createLibrary,
      deleteLibrary,
      addRoot,
      deleteRoot,
    }
  }, [
    libraries,
    selectedLibraryId,
    shows,
    roots,
    scan,
    loading,
    error,
    refresh,
    selectLibrary,
    getShow,
    loadShow,
    setCandidate,
    hideShow,
    unhideShow,
    approveShow,
    unapproveShow,
    approveEpisodeAsIs,
    overrideEpisode,
    clearEpisodeReview,
    syncLibrary,
    startScan,
    startProbe,
    startScopedProbe,
    startScopedScan,
    stopScan,
    createLibrary,
    deleteLibrary,
    addRoot,
    deleteRoot,
  ])

  return <LibraryContext.Provider value={value}>{children}</LibraryContext.Provider>
}

export function useLibrary(): LibraryValue {
  const value = useContext(LibraryContext)
  if (!value) throw new Error('useLibrary must be used inside LibraryProvider')
  return value
}
