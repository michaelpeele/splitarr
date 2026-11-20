import type { ReviewFrame } from '../../api/client'
import { formatTime } from '../../utils/format'

const offsets = ['-6s', '-4s', '-2s', '0s', '+2s', '+4s', '+6s']

export default function ReviewFrameStrip({
  selected,
  onSelect,
  frames = [],
}: {
  selected: number
  onSelect: (index: number) => void
  frames?: ReviewFrame[]
}) {
  const items = frames.length
    ? frames.map((frame) => ({ label: formatTime(frame.timestamp), url: frame.url }))
    : offsets.map((offset) => ({ label: offset, url: '' }))

  return (
    <div className={`frame-strip${frames.length ? ' api-frames' : ''}`}>
      {items.map((frame, index) => (
        <button
          key={`${frame.label}-${index}`}
          type="button"
          className={`frame-thumb${index === selected ? ' selected' : ''}`}
          onClick={() => onSelect(index)}
          aria-label={`Select frame ${frame.label}`}
        >
          <span className="frame-media">
            {frame.url ? (
              <img className="frame-image" src={frame.url} alt="" loading="lazy" />
            ) : (
              <span className="frame-placeholder">F{index + 1}</span>
            )}
          </span>
          <span className="frame-time">{frame.label}</span>
        </button>
      ))}
    </div>
  )
}
