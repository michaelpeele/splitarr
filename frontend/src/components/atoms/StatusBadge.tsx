import { defaultStatusColor, statusColors } from '../../theme/tokens'

type Status = 'pending' | 'analyzing' | 'awaiting_review' | 'processing' | 'completed' | 'failed' | 'cancelled'

const STATUS_COLORS: Record<Status, string> = statusColors

export default function StatusBadge({ status }: { status: string }) {
  const color = STATUS_COLORS[status as Status] || defaultStatusColor
  return (
    <span
      style={{
        background: `${color}22`,
        color,
        padding: '3px 10px',
        borderRadius: '4px',
        fontSize: '12px',
        fontWeight: 500,
        textTransform: 'uppercase',
        letterSpacing: '0.03em',
      }}
    >
      {status.replace('_', ' ')}
    </span>
  )
}
