import { SearchX, SlidersHorizontal, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useModalFocus } from '../hooks/useModalFocus'
import { FormField } from './FormFields'
import { MarketplaceSearch } from './MarketplaceSearch'
import { EmptyState } from './PageStatus'

function FilterForm({ fields, params, submit, clear, error, prefix }) {
  return (
    <form className="market-filters" onSubmit={(event) => {
      event.preventDefault()
      submit(new FormData(event.currentTarget))
    }}>
      {fields.map(({ name, label, choices, emptyLabel = 'Any', help, ...props }) => {
        const id = `${prefix}-${name}`
        const value = params.get(name) || ''
        return (
          <FormField key={name} name={id} label={label}>
            {choices ? (
              <select key={props.disabled ? 'loading' : 'ready'} id={id} name={name} defaultValue={value}
                aria-describedby={help ? `${id}-help` : undefined} {...props}>
                <option value="">{emptyLabel}</option>
                {Object.entries(choices).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
              </select>
            ) : <input id={id} name={name} defaultValue={value} {...props} />}
            {help && <small id={`${id}-help`}>{help}</small>}
          </FormField>
        )
      })}
      {error && <p className="form-error" role="alert">{error}</p>}
      <div className="filter-actions">
        <button type="submit" className="button primary">Apply filters</button>
        <button type="button" className="button secondary" onClick={(event) => {
          // Reset unsaved input even when the URL already has no active filters.
          event.currentTarget.form.reset()
          clear()
        }}>Clear</button>
      </div>
    </form>
  )
}

function FilterDrawer({ close, children }) {
  const ref = useRef(null)
  useModalFocus(ref)
  useEffect(() => {
    const desktop = window.matchMedia('(min-width: 851px)')
    const dismissOnDesktop = () => { if (desktop.matches) close() }
    desktop.addEventListener('change', dismissOnDesktop)
    return () => desktop.removeEventListener('change', dismissOnDesktop)
  }, [close])

  return (
    <dialog className="market-drawer" ref={ref} aria-labelledby="filter-drawer-title" onCancel={(event) => {
      event.preventDefault()
      close()
    }}>
      <header>
        <h2 id="filter-drawer-title">Filters</h2>
        <button type="button" className="icon-button" aria-label="Close filters" onClick={close} autoFocus>
          <X size={20} aria-hidden="true" />
        </button>
      </header>
      {children}
    </dialog>
  )
}

export function MarketplaceDirectory({
  title, description, action, searchLabel, placeholder, fields, params, setParams,
  prepareFilters, status, count, resultLabel, empty, pagination, children,
}) {
  const [showFilters, setShowFilters] = useState(false)
  const [filterError, setFilterError] = useState('')
  const active = fields.filter(({ name }) => params.get(name))
  const filterKey = JSON.stringify(fields.map(({ name }) => params.get(name)))
  const search = params.get('search') || ''

  function navigate(next) {
    next.delete('page')
    setFilterError('')
    setParams(next)
  }

  function updateSearch(value) {
    const next = new URLSearchParams(params)
    if (value) next.set('search', value)
    else next.delete('search')
    navigate(next)
  }

  function apply(formData) {
    const next = new URLSearchParams(params)
    for (const { name } of fields) {
      if (!formData.has(name)) continue
      const value = formData.get(name).trim()
      if (value) next.set(name, value)
      else next.delete(name)
    }
    const error = prepareFilters?.(next)
    if (error) {
      setFilterError(error)
      return
    }
    setShowFilters(false)
    navigate(next)
  }

  function clear() {
    const next = new URLSearchParams(params)
    for (const { name } of fields) next.delete(name)
    setShowFilters(false)
    navigate(next)
  }

  const filterProps = { fields, params, submit: apply, clear, error: filterError }
  return (
    <section className="shell interior marketplace">
      <div className="workspace-heading marketplace-heading">
        <div><h1>{title}</h1><p>{description}</p></div>
        {action}
      </div>
      <div className="market-toolbar">
        <MarketplaceSearch key={search} label={searchLabel} placeholder={placeholder}
          defaultValue={search} onSubmit={updateSearch} />
        <button type="button" className="button secondary filter-trigger" aria-haspopup="dialog" aria-expanded={showFilters}
          onClick={(event) => {
            event.currentTarget.focus()
            setFilterError('')
            setShowFilters(true)
          }}>
          <SlidersHorizontal size={17} aria-hidden="true" /> Filters{active.length > 0 && ` (${active.length})`}
        </button>
      </div>
      <div className="market-layout">
        <aside className="market-sidebar listing" aria-labelledby="market-sidebar-title">
          <h2 id="market-sidebar-title"><SlidersHorizontal size={16} aria-hidden="true" /> Filters</h2>
          <FilterForm key={filterKey} prefix="filter" {...filterProps} />
        </aside>
        <div className="market-results">
          <div className="market-results-heading">
            <h2>Results</h2>
            {count !== undefined && <span role="status">{resultLabel(count)}</span>}
          </div>
          {status}
          {count === 0 && <EmptyState icon={SearchX} title={empty}>Update your search or filters and try again.</EmptyState>}
          {count > 0 && <div className="market-list">{children}</div>}
          {pagination}
        </div>
      </div>
      {showFilters && <FilterDrawer close={() => { setFilterError(''); setShowFilters(false) }}>
        <FilterForm key={filterKey} prefix="drawer-filter" {...filterProps} />
      </FilterDrawer>}
    </section>
  )
}
