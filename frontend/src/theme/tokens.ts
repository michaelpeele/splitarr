export const theme = {
  color: {
    bg: '#0d0d0d',
    text: '#e0e0e0',
    textStrong: '#fff',
    muted: '#999',
    panel: '#1a1a1a',
    surface: '#222',
    surfaceHover: '#444',
    border: '#333',
    tableBorder: '#222',
    rowHover: '#141414',
    primary: '#2e7d32',
    primaryHover: '#388e3c',
    danger: '#c62828',
    dangerHover: '#d32f2f',
    hover: '#555',
    warning: '#ff9800',
    overlay: 'rgba(0,0,0,0.8)',
    transparent: 'transparent',
  },
  radius: {
    sm: '4px',
    md: '6px',
  },
} as const

export const statusColors = {
  pending: '#888',
  analyzing: '#2196f3',
  awaiting_review: '#ff9800',
  processing: '#9c27b0',
  completed: '#4caf50',
  failed: '#f44336',
  cancelled: '#757575',
} as const

export const defaultStatusColor = '#888'
