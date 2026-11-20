import { theme } from '../../theme/tokens'

type FilterTabsProps = {
  options: string[]
  value: string
  onChange: (value: string) => void
}

export default function FilterTabs({ options, value, onChange }: FilterTabsProps) {
  return (
    <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
      {options.map((status) => {
        const active = status === value
        return (
          <button
            key={status}
            onClick={() => onChange(status)}
            style={{
              background: active ? theme.color.primary : theme.color.surface,
              color: active ? theme.color.textStrong : theme.color.muted,
              padding: '6px 12px',
              fontSize: '12px',
            }}
          >
            {status.replace('_', ' ')}
          </button>
        )
      })}
    </div>
  )
}
