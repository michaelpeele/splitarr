import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'

export function useScan() {
  const [queue, setQueue] = useState<any[]>([])
  const [scanId, setScanId] = useState<number | null>(null)
  const [scanProgress, setScanProgress] = useState<any>(null)

  const loadQueue = useCallback(() => {
    api.getQueue().then(setQueue).catch(console.error)
  }, [])

  useEffect(() => {
    loadQueue()
  }, [loadQueue])

  useEffect(() => {
    if (!scanId) return
    const poll = setInterval(async () => {
      try {
        const progress = await api.getScan(scanId)
        setScanProgress(progress)
        if (progress.status === 'completed' || progress.status === 'failed') {
          clearInterval(poll)
          // Refresh queue after scan
          loadQueue()
        }
      } catch (err) {
        console.error(err)
        clearInterval(poll)
      }
    }, 1000)
    return () => clearInterval(poll)
  }, [scanId, loadQueue])

  const startScan = useCallback(async () => {
    try {
      const result = await api.startScan()
      setScanId(result.scan_id)
      setScanProgress({ status: 'started', processed_files: 0, total_files: 0 })
    } catch (err) {
      console.error(err)
    }
  }, [])

  return { queue, scanProgress, startScan }
}
