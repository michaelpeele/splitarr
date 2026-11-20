const offsets = ['-6s', '-4s', '-2s', '0s', '+2s', '+4s', '+6s']

export default function ReviewFrameStrip({
  selected,
  onSelect,
}: {
  selected: number
  onSelect: (index: number) => void
}) {
  return (
    <div className="frame-strip">
      {offsets.map((offset, index) => (
        <button
          key={offset}
          type="button"
          className={`frame-thumb${index === selected ? ' selected' : ''}`}
          onClick={() => onSelect(index)}
          aria-label={`Select frame ${offset}`}
        >
          <span className="frame-placeholder">F{index + 1}</span>
          <span className="frame-time">{offset}</span>
        </button>
      ))}
    </div>
  )
}
