import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'

export function useQueue(initialFilter = 'awaiting_review') {
  const [jobs, setJobs] = useState<any[]>([])
  const [filter, setFilter] = useState(initialFilter)

  const loadJobs = useCallback(async () => {
    try {
      const data = await api.getQueue(filter)
      setJobs(data)
    } catch (err) {
      console.error(err)
    }
  }, [filter])

  useEffect(() => {
    loadJobs()
  }, [loadJobs])

  // Keep the queue fresh while analysis or splitting is running.
  useEffect(() => {
    const hasLiveJob = jobs.some((job) =>
      ['pending', 'analyzing', 'processing'].includes(job.status)
    )
    if (!hasLiveJob) return

    const poll = setInterval(loadJobs, 2000)
    return () => clearInterval(poll)
  }, [jobs, loadJobs])

  return { jobs, filter, setFilter, loadJobs }
}
