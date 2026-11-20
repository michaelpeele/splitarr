import { useState } from 'react'
import Icon from '../atoms/Icon'

export type LibraryView = 'candidates' | 'all' | 'hidden'

const options: Array<{ value: LibraryView; label: string }> = [
  { value: 'candidates', label: 'Candidates' },
  { value: 'all', label: 'All' },
  { value: 'hidden', label: 'Hidden' },
]

export default function ViewDropdown({
  value,
  onChange,
}: {
  value: LibraryView
  onChange: (next: LibraryView) => void
}) {
  const [open, setOpen] = useState(false)
  const current = options.find((option) => option.value === value)?.label ?? 'Candidates'

  return (
    <div className="view-dropdown">
      <button
        type="button"
        className="view-dropdown-button"
        onClick={() => setOpen((isOpen) => !isOpen)}
        aria-expanded={open}
      >
        <span>{current}</span>
        <Icon name="down" size={12} />
      </button>
      {open && (
        <div className="view-dropdown-menu" role="menu">
          {options.map((option) => (
            <button
              key={option.value}
              type="button"
              role="menuitem"
              className={option.value === value ? 'active' : ''}
              onClick={() => {
                onChange(option.value)
                setOpen(false)
              }}
            >
              {option.label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
