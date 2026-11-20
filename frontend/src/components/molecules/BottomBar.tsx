import { NavLink } from 'react-router-dom'
import Icon from '../atoms/Icon'

export default function BottomBar() {
  return (
    <footer className="bottom-bar">
      <NavLink to="/" className="bottom-action" end>
        <Icon name="book" size={15} />
        <span>TV Library</span>
      </NavLink>
      <span className="bottom-action bottom-muted">
        <Icon name="scan" size={15} />
        <span>Scan</span>
      </span>
      <span className="bottom-status">
        <span className="status-dot" />
        idle
      </span>
    </footer>
  )
}
