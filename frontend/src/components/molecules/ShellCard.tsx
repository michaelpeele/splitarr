import { Link } from 'react-router-dom'
import Icon, { type IconName } from '../atoms/Icon'

export default function ShellCard({
  to,
  icon,
  title,
  description,
}: {
  to: string
  icon: IconName
  title: string
  description: string
}) {
  return (
    <Link className="shell-card" to={to}>
      <span className="shell-icon">
        <Icon name={icon} size={18} />
      </span>
      <span className="shell-copy">
        <strong>{title}</strong>
        <span className="tiny muted">{description}</span>
      </span>
      <Icon name="chevron" size={14} />
    </Link>
  )
}
