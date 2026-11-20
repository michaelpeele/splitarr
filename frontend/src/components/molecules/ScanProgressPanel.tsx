import StatusBadge from '../atoms/StatusBadge'
import { theme } from '../../theme/tokens'

export default function ScanProgressPanel({ progress }: { progress: any }) {
  const total = progress.total_files || 0
  const processed = progress.processed_files || 0
  const percent = total > 0 ? (processed / total) * 100 : 0

  return (
    <div style={{ marginTop: '12px', background: theme.color.panel, padding: '16px', borderRadius: theme.radius.md }}>
      <div style={{ marginBottom: '8px' }}>
        Status: <StatusBadge status={progress.status} />
      </div>
      {total > 0 && (
        <div>
          <div style={{ color: theme.color.muted, fontSize: '13px', marginBottom: '6px' }}>
            {processed} / {total} files
          </div>
          <div style={{ background: theme.color.border, borderRadius: theme.radius.sm, height: '8px', overflow: 'hidden' }}>
            <div
              style={{
                background: theme.color.primary,
                height: '100%',
                width: `${percent}%`,
                transition: 'width 0.3s',
              }}
            />
          </div>
        </div>
      )}
    </div>
  )
}
