import { ArrowRight } from 'lucide-react'
import { useId } from 'react'
import { Link } from 'react-router'

export function ListingField({ icon: Icon, label, visibleLabel = false, className = '', children }) {
  return (
    <span className={`listing-tile-field ${className}`}>
      <Icon size={14} aria-hidden="true" />
      <span className="listing-tile-value">
        <span className={visibleLabel ? undefined : 'sr-only'}>{label}{' '}</span>{children}
      </span>
    </span>
  )
}

export function ListingCard({
  className, title, to, icon, subtitle, heading: Heading = 'h3', detailLabel = 'View details', status, actions, children,
}) {
  const titleId = useId()
  const detailId = useId()
  const showDetails = to && detailLabel
  return (
    <article className={`listing listing-tile ${className}${to ? ' listing-tile--linked' : ''}`}>
      <div className="listing-tile-heading">
        {icon}
        <div>
          <Heading className="listing-tile-title" id={titleId}>
            <span className="listing-tile-label">{title}</span>
          </Heading>
          <p className="listing-tile-line">{subtitle}</p>
        </div>
      </div>
      {to && <Link className="listing-tile-link" to={to}
        aria-labelledby={showDetails ? `${detailId} ${titleId}` : titleId} />}
      <div className="listing-tile-body">
        {children}
        {status && <div className="listing-tile-status">{status}</div>}
      </div>
      {(showDetails || actions) && (
        <div className="listing-tile-footer">
          {showDetails && (
            <span className="listing-tile-details" id={detailId} aria-hidden="true">
              <span>{detailLabel}</span> <ArrowRight size={15} aria-hidden="true" />
            </span>
          )}
          {actions && <div className="listing-tile-actions">{actions}</div>}
        </div>
      )}
    </article>
  )
}
