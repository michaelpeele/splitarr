import { useState } from 'react'
import Icon from './Icon'

export interface FilterOption {
  value: string
  label: string
}

/**
 * Toolbar dropdown modeled on Curatarr's SelectFilter: an all-option first,
 * then the fixed options, sharing the existing view-dropdown styling.
 */
export default function FilterSelect({
  allLabel,
  value,
  options,
  onChange,
  ariaLabel,
}: {
  allLabel: string
  value: string | null
  options: FilterOption[]
  onChange: (next: string | null) => void
  ariaLabel: string
}) {
  const [open, setOpen] = useState(false)
  const current = options.find((option) => option.value === value)?.label ?? allLabel

  return (
    <div className="view-dropdown">
      <button
        type="button"
        className="view-dropdown-button"
        onClick={() => setOpen((isOpen) => !isOpen)}
        aria-expanded={open}
        aria-label={ariaLabel}
      >
        <span>{current}</span>
        <Icon name="down" size={12} />
      </button>
      {open && (
        <div className="view-dropdown-menu" role="menu">
          <button
            type="button"
            role="menuitem"
            className={value === null ? 'active' : ''}
            onClick={() => {
              onChange(null)
              setOpen(false)
            }}
          >
            {allLabel}
          </button>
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
