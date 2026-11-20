import { useState, type ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import Icon from '../atoms/Icon'
import BottomBar from '../molecules/BottomBar'
import { navItems } from '../../navigation'

interface LayoutProps {
  children: ReactNode
}

export default function Layout({ children }: LayoutProps) {
  const [drawerOpen, setDrawerOpen] = useState(false)

  return (
    <div className="app-shell">
      <button
        className="mobile-menu-button"
        type="button"
        aria-label="Open navigation"
        onClick={() => setDrawerOpen(true)}
      >
        <Icon name="menu" size={20} />
      </button>

      {drawerOpen && (
        <button
          className="drawer-scrim"
          type="button"
          aria-label="Close navigation"
          onClick={() => setDrawerOpen(false)}
        />
      )}

      <nav className={`sidebar${drawerOpen ? ' open' : ''}`}>
        <div className="sidebar-logo">
          <Icon name="book" size={20} color="#2e7d32" />
          <strong>Splitarr</strong>
        </div>
        <ul className="sidebar-nav">
          {navItems.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.end}
                className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
                onClick={() => setDrawerOpen(false)}
              >
                <Icon name={item.icon} size={16} />
                <span>{item.label}</span>
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      <main className="app-main">{children}</main>
      <BottomBar />
    </div>
  )
}
