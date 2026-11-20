import { useState } from 'react'
import { theme } from '../../theme/tokens'
import { formatTime } from '../../utils/format'

type Frame = { timestamp: number; url: string }

type FrameStripProps = {
  frames: Frame[]
  selectedTimestamp?: number
  onSelect: (timestamp: number) => void
}

export default function FrameStrip({ frames, selectedTimestamp, onSelect }: FrameStripProps) {
  const [hovered, setHovered] = useState<number | null>(null)

  if (frames.length === 0) {
    return <div style={{ color: theme.color.muted, padding: '20px' }}>No frames available</div>
  }

  return (
    <div style={{ display: 'flex', gap: '8px', padding: '16px', background: theme.color.panel, borderRadius: theme.radius.md, overflowX: 'auto' }}>
      {frames.map((frame) => {
        const isSelected = frame.timestamp === selectedTimestamp
        const isHovered = frame.timestamp === hovered
        return (
          <div
            key={frame.timestamp}
            onClick={() => onSelect(frame.timestamp)}
            onMouseEnter={() => setHovered(frame.timestamp)}
            onMouseLeave={() => setHovered(null)}
            style={{
              cursor: 'pointer',
              border: `3px solid ${isSelected ? theme.color.primary : isHovered ? theme.color.hover : theme.color.transparent}`,
              borderRadius: theme.radius.sm,
              padding: '4px',
              background: theme.color.surface,
              flexShrink: 0,
              position: 'relative',
            }}
          >
            <img
              src={frame.url}
              alt={`Frame at ${formatTime(frame.timestamp)}`}
              style={{ display: 'block', height: '80px', width: 'auto', borderRadius: '2px' }}
            />
            <div
              style={{
                position: 'absolute',
                bottom: '8px',
                left: '8px',
                right: '8px',
                background: 'rgba(0,0,0,0.7)',
                color: theme.color.textStrong,
                fontSize: '11px',
                textAlign: 'center',
                padding: '2px',
                borderRadius: '2px',
              }}
            >
              {formatTime(frame.timestamp)}
            </div>
          </div>
        )
      })}
    </div>
  )
}
