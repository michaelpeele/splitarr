import { theme } from '../../theme/tokens'
import { formatTime } from '../../utils/format'

type SplitPointListProps = {
  points: number[]
  selectedPoint: number | null
  onSelect: (point: number) => void
}

export default function SplitPointList({ points, selectedPoint, onSelect }: SplitPointListProps) {
  return (
    <div style={{ marginBottom: '20px' }}>
      {points.length > 0 ? (
        <>
          <div style={{ color: theme.color.muted, fontSize: '13px', marginBottom: '8px' }}>
            Detected split points:
          </div>
          {points.map((point) => (
            <div
              key={point}
              onClick={() => onSelect(point)}
              style={{
                cursor: 'pointer',
                padding: '6px 12px',
                marginBottom: '4px',
                background: point === selectedPoint ? theme.color.primary : theme.color.surface,
                borderRadius: theme.radius.sm,
                fontSize: '14px',
              }}
            >
              {formatTime(point)}
            </div>
          ))}
        </>
      ) : (
        <div style={{ color: theme.color.warning, fontSize: '13px' }}>
          No automatic split points detected. Use manual time selection below.
        </div>
      )}
    </div>
  )
}
