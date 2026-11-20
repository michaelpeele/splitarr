import { useEffect, useState } from 'react'
import { api } from '../api/client'

export function useFrames(jobId: number) {
  const [frames, setFrames] = useState<{ timestamp: number; url: string }[]>([])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const f = await api.getJobFrames(jobId)
        if (!cancelled) setFrames(f)
      } catch (e) {
        if (!cancelled) setFrames([])
      }
    })()
    return () => { cancelled = true }
  }, [jobId])

  return frames
}
