import { Link } from 'react-router'

export function AccountPage({ register = false }) {
  const title = register ? 'Create an account' : 'Log in'

  return (
    <section className="shell interior">
      <div className="account-panel">
        <h1>{title}</h1>
        <p>{register ? 'Public registration is planned for a later release.' : 'The web sign-in screen is planned for a later release.'}</p>
        <Link className="button primary" to="/">Back to home</Link>
      </div>
    </section>
  )
}
