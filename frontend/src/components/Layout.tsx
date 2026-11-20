import { NavLink } from 'react-router-dom'

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <div style={{ display: 'flex', minHeight: '100vh' }}>
      <nav style={{
        width: '220px',
        background: '#1a1a1a',
        borderRight: '1px solid #333',
        padding: '20px 0',
        flexShrink: 0,
      }}>
        <div style={{ padding: '0 20px 30px', fontSize: '1.4rem', fontWeight: 'bold', color: '#fff' }}>
          Splitarr
        </div>
        <ul style={{ listStyle: 'none', padding: 0 }}>
          <li>
            <NavLink
              to="/"
              end
              style={({ isActive }) => navStyle(isActive)}
            >
              Dashboard
            </NavLink>
          </li>
          <li>
            <NavLink
              to="/queue"
              style={({ isActive }) => navStyle(isActive)}
            >
              Queue
            </NavLink>
          </li>
          <li>
            <NavLink
              to="/settings"
              style={({ isActive }) => navStyle(isActive)}
            >
              Settings
            </NavLink>
          </li>
        </ul>
      </nav>
      <main style={{ flex: 1, padding: '24px', overflowY: 'auto' }}>
        {children}
      </main>
    </div>
  )
}

const navStyle = (isActive: boolean): React.CSSProperties => ({
  display: 'block',
  padding: '10px 20px',
  color: isActive ? '#fff' : '#999',
  textDecoration: 'none',
  borderLeft: `3px solid ${isActive ? '#2e7d32' : 'transparent'}`,
  background: isActive ? '#222' : 'transparent',
})
