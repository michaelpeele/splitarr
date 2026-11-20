import { useEffect, useState } from 'react'
import { api } from '../api/client'

export function useReview(job: any, onApproved: () => void) {
  const [splitPoints, setSplitPoints] = useState<number[]>([])
  const [selectedPoint, setSelectedPoint] = useState<number | null>(null)
  const [manualTime, setManualTime] = useState<string>('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    try {
      const points = JSON.parse(job.split_points_json || '[]')
      setSplitPoints(points)
      if (points.length > 0) {
        setSelectedPoint(points[0])
      }
    } catch (e) {
      setSplitPoints([])
    }
  }, [job])

  const handleApprove = async () => {
    setSubmitting(true)
    try {
      await api.approveJob(job.id, selectedPoint ?? undefined)
      onApproved()
    } catch (err) {
      console.error(err)
      alert('Failed to approve split. Check server logs.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleReject = async () => {
    setSubmitting(true)
    try {
      await api.rejectJob(job.id)
      onApproved()
    } catch (err) {
      console.error(err)
      alert('Failed to reject split. Check server logs.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleManual = async (timeText: string) => {
    const time = parseFloat(timeText)
    if (isNaN(time) || time <= 0) {
      alert('Please enter a valid time in seconds')
      return
    }
    setSubmitting(true)
    try {
      await api.manualSplit(job.id, time)
      onApproved()
    } catch (err) {
      console.error(err)
      alert('Failed to start split. Check server logs.')
    } finally {
      setSubmitting(false)
    }
  }

  return {
    splitPoints,
    selectedPoint,
    setSelectedPoint,
    manualTime,
    setManualTime,
    submitting,
    handleApprove,
    handleReject,
    handleManual,
  }
}
