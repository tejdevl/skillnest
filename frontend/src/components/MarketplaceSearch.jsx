import { Search } from 'lucide-react'
import { useId } from 'react'

export function MarketplaceSearch({ defaultValue, label, placeholder, onSubmit, action = 'Search' }) {
  const id = useId()
  return (
    <form className="market-search" role="search" aria-label={label} onSubmit={(event) => {
      event.preventDefault()
      onSubmit(new FormData(event.currentTarget).get('search').trim())
    }}>
      <label className="sr-only" htmlFor={id}>{label}</label>
      <Search size={20} aria-hidden="true" />
      <input id={id} name="search" type="search" maxLength={150} placeholder={placeholder} defaultValue={defaultValue} />
      <button type="submit" className="button primary">{action}</button>
    </form>
  )
}
