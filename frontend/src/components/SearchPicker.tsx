import React, { useEffect, useId, useMemo, useRef, useState } from 'react'
import { Search, X } from 'lucide-react'
import { searchItems } from '../utils/search'

// Accessible search-as-you-type picker (combobox + listbox): type to filter, arrow keys to
// move, Enter to choose, Escape to close. With an empty query it shows the recent items first.

export interface PickerItem {
  id: string
  name: string
  // Short second line: muscle and equipment, serving size, cuisine and calories...
  detail?: string
  // Extra words the search should match (category, cuisine, muscle...)
  keywords?: Array<string | null | undefined>
}

interface SearchPickerProps {
  label: string
  items: PickerItem[]
  onSelect: (item: PickerItem) => void
  placeholder?: string
  // Ids to list first under "Recent" when nothing is typed
  recentIds?: string[]
  // Show the chosen item's name in the box after selecting (single choice); otherwise clear it
  selectedId?: string
  keepSelection?: boolean
  maxResults?: number
  autoFocus?: boolean
}

export const SearchPicker: React.FC<SearchPickerProps> = ({
  label,
  items,
  onSelect,
  placeholder = 'Type to search…',
  recentIds = [],
  selectedId,
  keepSelection = false,
  maxResults = 40,
  autoFocus = false,
}) => {
  const uid = useId()
  const inputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const selected = items.find((i) => i.id === selectedId)
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [typing, setTyping] = useState(false)

  const results = useMemo(() => {
    if (!query.trim()) {
      const byId = new Map(items.map((i) => [i.id, i]))
      const recent = recentIds.map((id) => byId.get(id)).filter((i): i is PickerItem => !!i)
      const seen = new Set(recent.map((i) => i.id))
      return { recentCount: recent.length, list: [...recent, ...items.filter((i) => !seen.has(i.id))].slice(0, maxResults) }
    }
    const found = searchItems(items, query, (i) => i.name, (i) => [i.detail, ...(i.keywords ?? [])])
    return { recentCount: 0, list: found.slice(0, maxResults), total: found.length }
  }, [items, query, recentIds, maxResults])

  useEffect(() => {
    const el = listRef.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)
    el?.scrollIntoView({ block: 'nearest' })
  }, [active])

  const choose = (item: PickerItem) => {
    onSelect(item)
    setTyping(false)
    setQuery('')
    setOpen(false)
    if (!keepSelection) inputRef.current?.focus()
  }

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setOpen(true)
      setActive((a) => Math.min(a + 1, results.list.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => Math.max(a - 1, 0))
    } else if (e.key === 'Enter') {
      if (open && results.list[active]) {
        e.preventDefault()
        choose(results.list[active])
      }
    } else if (e.key === 'Escape') {
      setOpen(false)
      setTyping(false)
      setQuery('')
    }
  }

  const shown = keepSelection && selected && !typing ? selected.name : query
  const listId = `${uid}-list`

  return (
    <div style={{ position: 'relative' }}>
      <label htmlFor={`${uid}-input`} className="form-label" style={{ display: 'block', marginBottom: '0.375rem' }}>
        {label}
      </label>
      <div style={{ position: 'relative' }}>
        <Search size={16} aria-hidden="true" style={{ position: 'absolute', left: '0.85rem', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-dim)' }} />
        <input
          ref={inputRef}
          id={`${uid}-input`}
          className="form-input"
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={open && results.list[active] ? `${uid}-opt-${active}` : undefined}
          autoComplete="off"
          autoFocus={autoFocus}
          placeholder={placeholder}
          value={shown}
          style={{ paddingLeft: '2.4rem', paddingRight: '2.4rem' }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onChange={(e) => {
            setTyping(true)
            setQuery(e.target.value)
            setActive(0)
            setOpen(true)
          }}
          onKeyDown={onKeyDown}
        />
        {shown && (
          <button
            type="button"
            aria-label="Clear search"
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => {
              setTyping(true)
              setQuery('')
              setActive(0)
              setOpen(true)
              inputRef.current?.focus()
            }}
            style={{ position: 'absolute', right: '0.5rem', top: '50%', transform: 'translateY(-50%)', width: '32px', height: '32px', border: 'none', background: 'none', color: 'var(--text-dim)', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
          >
            <X size={16} />
          </button>
        )}
      </div>

      {open && (
        <ul
          ref={listRef}
          id={listId}
          role="listbox"
          aria-label={label}
          style={{
            position: 'absolute', zIndex: 60, left: 0, right: 0, top: 'calc(100% + 6px)', maxHeight: '300px', overflowY: 'auto',
            listStyle: 'none', margin: 0, padding: '6px', borderRadius: 'var(--radius-lg)',
            background: 'rgba(255, 246, 240, 0.97)', border: '1px solid var(--glass-border)', boxShadow: 'var(--shadow-lg)',
          }}
        >
          {results.list.length === 0 && (
            <li style={{ padding: '0.75rem', fontSize: '0.875rem', color: 'var(--text-muted)' }}>No matches for “{query}”</li>
          )}
          {results.list.map((item, i) => (
            <React.Fragment key={item.id}>
              {i === 0 && results.recentCount > 0 && <li aria-hidden="true" style={groupStyle}>Recent</li>}
              {i === results.recentCount && results.recentCount > 0 && <li aria-hidden="true" style={groupStyle}>All</li>}
              <li
                id={`${uid}-opt-${i}`}
                data-index={i}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(item)}
                onMouseEnter={() => setActive(i)}
                style={{
                  padding: '0.55rem 0.75rem', borderRadius: 'var(--radius-md)', cursor: 'pointer',
                  background: i === active ? 'rgba(255, 255, 255, 0.9)' : 'transparent',
                  boxShadow: i === active ? 'var(--shadow-sm)' : 'none',
                }}
              >
                <div style={{ fontWeight: 600, color: 'var(--text-main)', fontSize: '0.9rem' }}>{item.name}</div>
                {item.detail && <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{item.detail}</div>}
              </li>
            </React.Fragment>
          ))}
          {'total' in results && (results.total ?? 0) > results.list.length && (
            <li aria-hidden="true" style={{ ...groupStyle, textTransform: 'none' }}>
              Showing {results.list.length} of {results.total}; keep typing to narrow
            </li>
          )}
        </ul>
      )}
    </div>
  )
}

const groupStyle: React.CSSProperties = {
  padding: '0.4rem 0.75rem 0.2rem', fontSize: '0.7rem', fontWeight: 700, letterSpacing: '0.06em',
  textTransform: 'uppercase', color: 'var(--text-dim)',
}
