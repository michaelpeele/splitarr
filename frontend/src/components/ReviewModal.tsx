import { useEffect, useState } from 'react'
import { api } from '../api/client'
import FrameStrip from './FrameStrip'

interface ReviewModalProps {
  job: any
  onClose: () => void
  onApproved: () => void
}

export default function ReviewModal({ job, onClose, onApproved }: ReviewModalProps) {
  const [splitPoints, setSplitPoints] = useState<number[]>([])
  const [selectedPoint, setSelectedPoint] = useState<number | null>(null)
  const [manualTime, setManualTime] = useState<string>('')
  const [submitting, setSubmitting] = useState(false)
  const [frames, setFrames] = useState<{ timestamp: number; url: string }[]>([])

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

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const f = await api.getJobFrames(job.id)
        if (!cancelled) setFrames(f)
      } catch (e) {
        if (!cancelled) setFrames([])
      }
    })()
    return () => { cancelled = true }
  }, [job.id])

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

  const handleManual = async () => {
    const time = parseFloat(manualTime)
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

  return (
    <div style={{
      position: 'fixed',
      top: 0,
      left: 0,
      right: 0,
      bottom: 0,
      background: 'rgba(0,0,0,0.8)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      zIndex: 1000,
    }}>
      <div style={{
        background: '#1a1a1a',
        borderRadius: '8px',
        maxWidth: '800px',
        width: '90%',
        padding: '24px',
        maxHeight: '90vh',
        overflowY: 'auto',
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
          <h3 style={{ fontSize: '16px' }}>{job.original_filename}</h3>
          <button onClick={onClose} style={{ background: 'transparent', fontSize: '20px', color: '#999' }}>×</button>
        </div>

        {/* Split point info */}
        <div style={{ marginBottom: '20px' }}>
          <div style={{ color: '#999', fontSize: '12px', marginBottom: '8px' }}>
            File: {job.source_path}
          </div>
          <div style={{ color: '#999', fontSize: '12px', marginBottom: '8px' }}>
            Detection method: {job.detection_method || 'none'}
          </div>
          {splitPoints.length > 0 ? (
            <div>
              <div style={{ marginBottom: '8px', fontWeight: 500 }}>Detected split points:</div>
              {splitPoints.map((point) => (
                <div
                  key={point}
                  onClick={() => setSelectedPoint(point)}
                  style={{
                    cursor: 'pointer',
                    padding: '6px 12px',
                    marginBottom: '4px',
                    background: selectedPoint === point ? '#2e7d32' : '#222',
                    borderRadius: '4px',
                    fontSize: '14px',
                  }}
                >
                  {formatTime(point)}
                </div>
              ))}
            </div>
          ) : (
            <div style={{ color: '#ff9800' }}>
              No automatic split points detected. Use manual time selection below.
            </div>
          )}
        </div>

        {/* Frame strip around the candidate split point */}
        <div style={{ marginBottom: '20px' }}>
          {frames.length > 0 ? (
            <FrameStrip
              frames={frames}
              selectedTimestamp={selectedPoint ?? undefined}
              onSelect={(t) => setSelectedPoint(t)}
            />
          ) : (
            <div style={{ color: '#999', fontSize: '14px' }}>
              No frames available for this candidate.
            </div>
          )}
        </div>

        {/* Manual time input */}
        <div style={{ display: 'flex', gap: '8px', marginBottom: '20px', alignItems: 'center' }}>
          <label style={{ color: '#999' }}>Manual time (seconds):</label>
          <input
            type="number"
            value={manualTime}
            onChange={(e) => setManualTime(e.target.value)}
            placeholder="e.g. 690"
            style={{
              background: '#222',
              border: '1px solid #444',
              color: '#fff',
              padding: '8px',
              borderRadius: '4px',
              width: '120px',
            }}
          />
          <button onClick={handleManual} disabled={submitting}>Split at this time</button>
        </div>

        {/* Actions */}
        <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end', borderTop: '1px solid #333', paddingTop: '16px' }}>
          <button onClick={handleReject} className="danger" disabled={submitting}>Reject</button>
          <button onClick={handleApprove} className="primary" disabled={submitting || selectedPoint === null}>
            {submitting ? 'Starting...' : 'Approve Split'}
          </button>
        </div>
      </div>
    </div>
  )
}

function formatTime(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  if (h > 0) {
    return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  }
  return `${m}:${String(s).padStart(2, '0')}`
}
