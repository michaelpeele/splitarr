import { NavLink } from 'react-router-dom'
import Icon from '../atoms/Icon'

const items = [
  { to: '/', label: 'TV Library', icon: 'book' as const, end: true },
  { to: '/queue', label: 'Review', icon: 'scissors' as const, end: false },
  { to: '/settings', label: 'Settings', icon: 'settings' as const, end: false },
]

export default function BottomBar() {
  return (
    <footer className="bottom-bar">
      <nav className="bottom-nav" aria-label="Primary">
        {items.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) => `bottom-action${isActive ? ' active' : ''}`}
            aria-label={item.label}
            title={item.label}
          >
            <Icon name={item.icon} size={18} />
            <span className="bottom-label">{item.label}</span>
          </NavLink>
        ))}
      </nav>
      <span className="bottom-status">
        <span className="status-dot" />
        idle
      </span>
    </footer>
  )
}
