import { Link } from 'react-router'

export function NotFoundPage() {
  return (
    <section className="shell interior account-workspace">
      <div className="account-panel">
        <h1>Page not found</h1>
        <p>The address may have changed.</p>
        <Link className="button primary" to="/">Back to home</Link>
      </div>
    </section>
  )
}
