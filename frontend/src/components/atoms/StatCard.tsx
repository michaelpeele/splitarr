import { theme } from '../../theme/tokens'

type StatCardProps = {
  label: string
  value: number
  color: string
}

export default function StatCard({ label, value, color }: StatCardProps) {
  return (
    <div
      style={{
        background: theme.color.panel,
        borderLeft: `4px solid ${color}`,
        padding: '20px',
        borderRadius: theme.radius.md,
      }}
    >
      <div style={{ fontSize: '2rem', fontWeight: 'bold', color: theme.color.textStrong }}>
        {value}
      </div>
      <div
        style={{
          color: theme.color.muted,
          fontSize: '12px',
          textTransform: 'uppercase',
          letterSpacing: '0.05em',
        }}
      >
        {label}
      </div>
    </div>
  )
}
