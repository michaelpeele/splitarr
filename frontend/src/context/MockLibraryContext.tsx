import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import { initialShows, type CandidateState, type Show } from '../data/mockLibrary'

interface MockLibraryValue {
  shows: Show[]
  getShow: (showId: string | undefined) => Show | undefined
  setCandidate: (showId: string, state: CandidateState) => void
  hideShow: (showId: string) => void
  unhideShow: (showId: string) => void
  buildMetadata: (showId: string) => void
}

const MockLibraryContext = createContext<MockLibraryValue | null>(null)

export function MockLibraryProvider({ children }: { children: ReactNode }) {
  const [shows, setShows] = useState<Show[]>(initialShows)

  const value = useMemo<MockLibraryValue>(() => {
    const getShow = (showId: string | undefined) => shows.find((item) => item.id === showId)

    const setCandidate = (showId: string, state: CandidateState) => {
      setShows((current) =>
        current.map((item) =>
          item.id === showId && !item.hidden ? { ...item, candidate: state } : item,
        ),
      )
    }

    const hideShow = (showId: string) => {
      setShows((current) =>
        current.map((item) =>
          item.id === showId ? { ...item, hidden: true, candidate: 'off' } : item,
        ),
      )
    }

    const unhideShow = (showId: string) => {
      setShows((current) =>
        current.map((item) =>
          item.id === showId ? { ...item, hidden: false, candidate: 'off' } : item,
        ),
      )
    }

    const buildMetadata = (showId: string) => {
      setShows((current) =>
        current.map((item) =>
          item.id === showId && !item.hidden && item.candidate !== 'off'
            ? { ...item, candidate: 'ready' }
            : item,
        ),
      )
    }

    return { shows, getShow, setCandidate, hideShow, unhideShow, buildMetadata }
  }, [shows])

  return <MockLibraryContext.Provider value={value}>{children}</MockLibraryContext.Provider>
}

export function useMockLibrary() {
  const value = useContext(MockLibraryContext)
  if (!value) throw new Error('useMockLibrary must be used inside MockLibraryProvider')
  return value
}
