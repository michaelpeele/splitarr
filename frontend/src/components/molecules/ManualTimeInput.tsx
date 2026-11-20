import { theme } from '../../theme/tokens'

type ManualTimeInputProps = {
  value: string
  onChange: (value: string) => void
  onSplit: () => void
}

export default function ManualTimeInput({ value, onChange, onSplit }: ManualTimeInputProps) {
  return (
    <div style={{ display: 'flex', gap: '8px', alignItems: 'center', marginBottom: '20px' }}>
      <label style={{ color: theme.color.muted, fontSize: '13px' }}>Manual time (seconds):</label>
      <input
        type="number"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder="e.g. 690"
        style={{
          background: theme.color.surface,
          border: `1px solid ${theme.color.border}`,
          color: theme.color.textStrong,
          padding: '8px',
          borderRadius: theme.radius.sm,
          width: '120px',
        }}
      />
      <button onClick={onSplit}>Split at this time</button>
    </div>
  )
}
