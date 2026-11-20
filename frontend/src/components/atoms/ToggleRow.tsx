import { theme } from '../../theme/tokens'

type ToggleRowProps = {
  label: string
  description: string
  checked: boolean
  onChange: (checked: boolean) => void
}

export default function ToggleRow({ label, description, checked, onChange }: ToggleRowProps) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
      <div>
        <div style={{ fontWeight: 500, marginBottom: '4px' }}>{label}</div>
        <div style={{ color: theme.color.muted, fontSize: '13px' }}>{description}</div>
      </div>
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        style={{ width: '20px', height: '20px' }}
      />
    </div>
  )
}
