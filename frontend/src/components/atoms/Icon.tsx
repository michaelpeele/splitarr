import type { ReactNode } from 'react'

export type IconName =
  | 'logo'
  | 'book'
  | 'menu'
  | 'candidate'
  | 'scissors'
  | 'eye'
  | 'eyeOff'
  | 'search'
  | 'scan'
  | 'back'
  | 'chevron'
  | 'down'
  | 'settings'
  | 'updates'
  | 'activity'
  | 'log'
  | 'plex'
  | 'check'
  | 'close'
  | 'play'
  | 'plus'
  | 'trash'
  | 'sync'
  | 'folder'

interface IconProps {
  name: IconName
  size?: number
  color?: string
}

export default function Icon({ name, size = 16, color = 'currentColor' }: IconProps) {
  const paths: Record<IconName, ReactNode> = {
    // Matches public/favicon.svg: a filmstrip cut by scissors.
    logo: (
      <>
        <rect x="0.9" y="4.6" width="5.6" height="10" rx="1.2" />
        <path d="M2.3 6.4h1.3M2.3 12.8h1.3M4.8 6.4h1.3M4.8 12.8h1.3" />
        <rect x="13.5" y="4.6" width="5.6" height="10" rx="1.2" />
        <path d="M13.9 6.4h1.3M13.9 12.8h1.3M16.4 6.4h1.3M16.4 12.8h1.3" />
        <path d="M9.4 7.9L6.1 3.3" />
        <path d="M10.6 7.9L13.9 3.3" />
        <path d="M9.4 9.7L7 13.5" />
        <path d="M10.6 9.7L13 13.5" />
        <circle cx="6.6" cy="15.2" r="1.5" />
        <circle cx="13.4" cy="15.2" r="1.5" />
        <circle cx="10" cy="8.8" r="0.8" fill="currentColor" stroke="none" />
      </>
    ),
    book: (
      <>
        <path d="M2 3c2-.7 4-.5 5.6.7L10 5.2l2.4-1.5C14 2.5 16 2.3 18 3v12c-2-.7-4-.5-5.6.7L10 17l-2.4-1.3C6 15.5 4 15.3 2 16z" />
        <path d="M10 5.2V17" />
      </>
    ),
    menu: (
      <>
        <path d="M3 5h14" />
        <path d="M3 10h14" />
        <path d="M3 15h14" />
      </>
    ),
    candidate: (
      <>
        <rect x="2" y="2" width="10" height="8" rx="1.5" />
        <rect x="7" y="6" width="11" height="8" rx="1.5" />
      </>
    ),
    // Review queue: the split action itself.
    scissors: (
      <>
        <circle cx="5" cy="5" r="2.5" />
        <circle cx="5" cy="15" r="2.5" />
        <path d="M7.2 6.6L17 15" />
        <path d="M7.2 13.4L17 5" />
      </>
    ),
    eye: (
      <>
        <path d="M1.5 10s3-5 8.5-5 8.5 5 8.5 5-3 5-8.5 5-8.5-5-8.5-5z" />
        <circle cx="10" cy="10" r="2.4" />
      </>
    ),
    eyeOff: (
      <>
        <path d="M1.5 10s3-5 8.5-5 8.5 5 8.5 5-3 5-8.5 5-8.5-5-8.5-5z" />
        <path d="M3 3l14 14" />
      </>
    ),
    search: (
      <>
        <circle cx="8.5" cy="8.5" r="5.5" />
        <path d="M12.5 12.5L17 17" />
      </>
    ),
    scan: (
      <>
        <path d="M16 8a6 6 0 1 0 .5 5" />
        <path d="M16 4v4h-4" />
      </>
    ),
    back: <path d="M14 4L7 10l7 6" />,
    chevron: <path d="M8 5l6 5-6 5" />,
    down: <path d="M5 8l5 5 5-5" />,
    settings: (
      <>
        <circle cx="10" cy="10" r="3" />
        <path d="M10 1.5v3M10 15.5v3M1.5 10h3M15.5 10h3M4 4l2.2 2.2M13.8 13.8L16 16M16 4l-2.2 2.2M6.2 13.8L4 16" />
      </>
    ),
    updates: (
      <>
        <path d="M10 3v8l5 3" />
        <circle cx="10" cy="10" r="8" />
      </>
    ),
    activity: <path d="M1.5 10h4l2-5 3 10 2.5-6 2 1h3.5" />,
    log: (
      <>
        <rect x="2.5" y="3" width="15" height="14" rx="2" />
        <path d="M6 7h8M6 10h8M6 13h5" />
      </>
    ),
    plex: <path d="M4 3l12 7-12 7z" fill="currentColor" stroke="none" />,
    check: <path d="M4 10.5l4 4 8-9" />,
    close: <path d="M4 4l12 12M16 4L4 16" />,
    play: <path d="M5 3l11 7-11 7z" />,
    plus: (
      <>
        <path d="M10 3v14" />
        <path d="M3 10h14" />
      </>
    ),
    trash: (
      <>
        <path d="M4 6h12" />
        <path d="M8 6V4h4v2" />
        <path d="M6 6l1 11h6l1-11" />
        <path d="M9 9v5M11 9v5" />
      </>
    ),
    sync: (
      <>
        <path d="M16 7a6 6 0 0 0-10.2-2" />
        <path d="M5 3v3h3" />
        <path d="M4 13a6 6 0 0 0 10.2 2" />
        <path d="M15 17v-3h-3" />
      </>
    ),
    folder: (
      <>
        <path d="M2.5 5.5h5l1.5 2h8.5v8.5h-15z" />
        <path d="M2.5 5.5v10.5" />
      </>
    ),
  }

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      style={{ color, flexShrink: 0 }}
    >
      {paths[name]}
    </svg>
  )
}
