import type { IconName } from './components/atoms/Icon'

export interface NavItem {
  to: string
  label: string
  icon: IconName
  end?: boolean
}

export const navItems: NavItem[] = [
  { to: '/', label: 'Library', icon: 'book', end: true },
  { to: '/queue', label: 'Review', icon: 'candidate' },
  { to: '/settings', label: 'Settings', icon: 'settings' },
  { to: '/updates', label: 'Updates', icon: 'updates' },
  { to: '/activity', label: 'Activity', icon: 'activity' },
  { to: '/log', label: 'Log', icon: 'log' },
]
