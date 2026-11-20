import { useState } from 'react'

interface FrameStripProps {
  frames: { timestamp: number; url: string }[]
  selectedTimestamp?: number
  onSelect: (timestamp: number) => void
}

export default function FrameStrip({ frames, selectedTimestamp, onSelect }: FrameStripProps) {
  const [hovered, setHovered] = useState<number | null>(null)

  if (frames.length === 0) {
    return <div style={{ color: '#999', padding: '20px' }}>No frames available</div>
  }

  return (
    <div style={{
      display: 'flex',
      gap: '8px',
      padding: '16px',
      background: '#1a1a1a',
      borderRadius: '6px',
      overflowX: 'auto',
    }}>
      {frames.map((frame) => {
        const isSelected = selectedTimestamp === frame.timestamp
        const isHovered = hovered === frame.timestamp
        return (
          <div
            key={frame.timestamp}
            onClick={() => onSelect(frame.timestamp)}
            onMouseEnter={() => setHovered(frame.timestamp)}
            onMouseLeave={() => setHovered(null)}
            style={{
              cursor: 'pointer',
              border: `3px solid ${isSelected ? '#2e7d32' : isHovered ? '#555' : 'transparent'}`,
              borderRadius: '4px',
              padding: '4px',
              background: '#222',
              flexShrink: 0,
              position: 'relative',
            }}
          >
            <img
              src={frame.url}
              alt={`Frame at ${frame.timestamp}s`}
              style={{
                display: 'block',
                height: '80px',
                width: 'auto',
                borderRadius: '2px',
              }}
            />
            <div style={{
              position: 'absolute',
              bottom: '8px',
              left: '8px',
              right: '8px',
              background: 'rgba(0,0,0,0.7)',
              color: '#fff',
              fontSize: '11px',
              textAlign: 'center',
              padding: '2px',
              borderRadius: '2px',
            }}>
              {formatTime(frame.timestamp)}
            </div>
          </div>
        )
      })}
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
