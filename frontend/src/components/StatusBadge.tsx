type Status = 'pending' | 'analyzing' | 'awaiting_review' | 'processing' | 'completed' | 'failed' | 'cancelled'

const STATUS_COLORS: Record<Status, string> = {
  pending: '#888',
  analyzing: '#2196f3',
  awaiting_review: '#ff9800',
  processing: '#9c27b0',
  completed: '#4caf50',
  failed: '#f44336',
  cancelled: '#757575',
}

export default function StatusBadge({ status }: { status: string }) {
  const color = STATUS_COLORS[status as Status] || '#888'
  return (
    <span style={{
      background: `${color}22`,
      color: color,
      padding: '3px 10px',
      borderRadius: '4px',
      fontSize: '12px',
      fontWeight: 500,
      textTransform: 'uppercase',
      letterSpacing: '0.03em',
    }}>
      {status.replace('_', ' ')}
    </span>
  )
}
