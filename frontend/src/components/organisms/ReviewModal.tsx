import { useFrames } from '../../hooks/useFrames'
import { useReview } from '../../hooks/useReview'
import { theme } from '../../theme/tokens'
import FrameStrip from '../molecules/FrameStrip'
import ManualTimeInput from '../molecules/ManualTimeInput'
import SplitPointList from '../molecules/SplitPointList'

type ReviewModalProps = {
  job: any
  onClose: () => void
  onApproved: () => void
  // Inline renders the same controls as a panel inside the Review page
  // instead of a modal over it.
  inline?: boolean
}

export default function ReviewModal({ job, onClose, onApproved, inline = false }: ReviewModalProps) {
  const frames = useFrames(job.id)
  const {
    splitPoints,
    selectedPoint,
    setSelectedPoint,
    manualTime,
    setManualTime,
    submitting,
    handleApprove,
    handleReject,
    handleManual,
  } = useReview(job, onApproved)

  const panel = (
      <div
        style={
          inline
            ? {
                background: theme.color.panel,
                border: `1px solid ${theme.color.border}`,
                borderRadius: '8px',
                padding: '20px',
              }
            : {
                background: theme.color.panel,
                borderRadius: '8px',
                maxWidth: '800px',
                width: '90%',
                padding: '24px',
                maxHeight: '90vh',
                overflowY: 'auto',
              }
        }
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
          <h3 style={{ fontSize: '16px' }}>{job.original_filename}</h3>
          <button
            onClick={onClose}
            style={{ background: 'transparent', fontSize: '20px', color: theme.color.muted }}
          >
            ×
          </button>
        </div>

        {/* Split point info */}
        <div style={{ marginBottom: '20px', color: theme.color.muted, fontSize: '13px' }}>
          <div>File: {job.source_path}</div>
          <div>Detection method: {job.detection_method || 'none'}</div>
        </div>

        <SplitPointList points={splitPoints} selectedPoint={selectedPoint} onSelect={setSelectedPoint} />

        {/* Frame strip around the candidate split point */}
        <div style={{ marginBottom: '20px' }}>
          {frames.length > 0 ? (
            <FrameStrip
              frames={frames}
              selectedTimestamp={selectedPoint ?? undefined}
              onSelect={(timestamp) => setSelectedPoint(timestamp)}
            />
          ) : (
            <div style={{ color: theme.color.muted }}>No frames available for this candidate.</div>
          )}
        </div>

        {/* Manual time input */}
        <ManualTimeInput value={manualTime} onChange={setManualTime} onSplit={() => handleManual(manualTime)} />

        {/* Actions */}
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', borderTop: `1px solid ${theme.color.border}`, paddingTop: '16px' }}>
          <button className="danger" onClick={handleReject}>
            Reject
          </button>
          <button className="primary" onClick={handleApprove} disabled={submitting || selectedPoint === null}>
            {submitting ? 'Starting...' : 'Approve Split'}
          </button>
        </div>
      </div>
  )

  if (inline) return panel

  return (
    <div
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        background: theme.color.overlay,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 1000,
      }}
    >
      {panel}
    </div>
  )
}
