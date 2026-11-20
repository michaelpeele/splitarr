import type { ReactNode } from 'react'
import { theme } from '../../theme/tokens'

type SectionProps = {
  title: string
  children: ReactNode
}

export default function Section({ title, children }: SectionProps) {
  return (
    <div
      style={{
        background: theme.color.panel,
        borderRadius: theme.radius.md,
        padding: '24px',
        marginBottom: '24px',
      }}
    >
      <h3 style={{ marginBottom: '16px', color: theme.color.textStrong, fontSize: '16px' }}>
        {title}
      </h3>
      {children}
    </div>
  )
}
