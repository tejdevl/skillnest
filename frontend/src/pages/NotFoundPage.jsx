import { Link } from 'react-router'

export function NotFoundPage() {
  return <section className="shell interior"><h1>Page not found</h1><Link to="/">Back to home</Link></section>
}
