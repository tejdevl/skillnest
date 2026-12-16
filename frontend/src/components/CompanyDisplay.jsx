import { BadgeCheck, Building2, MapPin, UsersRound } from 'lucide-react'
import { companySizes } from '../utils/companyFields'
import { ListingCard, ListingField } from './ListingCard'
import { ErrorState, LoadingState } from './PageStatus'

export function CompanyLogo({ logo }) {
  return (
    <span className="company-logo" aria-hidden="true">
      {logo ? <img src={logo} alt="" /> : <Building2 size={26} />}
    </span>
  )
}

export function VerificationBadge({ verified }) {
  return verified && <span className="company-badge"><BadgeCheck size={15} aria-hidden="true" />Verified</span>
}

export function CompanyCard({ company, heading = 'h2', children }) {
  const to = company.is_active && !company.is_moderated ? `/companies/${company.slug}` : undefined
  const status = (!company.is_active || company.is_moderated) && (
    <p>
      {!company.is_active && 'Archived'}
      {!company.is_active && company.is_moderated && ' · '}
      {company.is_moderated && 'Hidden by moderation'}
    </p>
  )
  return (
    <ListingCard className="company-card" heading={heading} title={company.name} to={to}
      icon={<CompanyLogo logo={company.logo} />} subtitle={company.industry} detailLabel={children ? null : undefined}
      status={status} actions={children}>
      <div className="listing-tile-meta">
        <ListingField icon={MapPin} label="Location">{company.location}</ListingField>
        {company.company_size && (
          <ListingField icon={UsersRound} label="Company size" className="listing-field--company-size">
            {companySizes[company.company_size]}
          </ListingField>
        )}
        <VerificationBadge verified={company.is_verified} />
      </div>
      {company.description && <p className="listing-tile-description">{company.description}</p>}
    </ListingCard>
  )
}

export function CompanyRequestStatus({ request }) {
  if (request.loading) return <LoadingState subject="companies" />
  if (request.error?.response?.status === 404) {
    return <ErrorState>This company or page is unavailable.</ErrorState>
  }
  if (request.error) {
    return <ErrorState retry={request.retry}>We couldn’t load the company information.</ErrorState>
  }
  return null
}
