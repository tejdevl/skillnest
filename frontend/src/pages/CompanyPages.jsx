import { useState } from 'react'
import { ArrowLeft, ArrowRight, Building2, MapPin, Plus } from 'lucide-react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router'
import { CompanyActionDialog } from '../components/CompanyActionDialog'
import { CompanyCard, CompanyLogo, CompanyRequestStatus, VerificationBadge } from '../components/CompanyDisplay'
import { ActionMenu } from '../components/ActionMenu'
import { ReportButton } from '../components/ReportButton'
import { MarketplaceDirectory } from '../components/MarketplaceDirectory'
import { EmptyState } from '../components/PageStatus'
import { PublishedJobs } from '../components/JobDisplay'
import { useCompanyRequest } from '../hooks/useCompanyRequest'
import { companySizes, isCompanyWebsite } from '../utils/companyFields'

function CompanyPagination({ data, page, params, setParams }) {
  function changePage(value) {
    const next = new URLSearchParams(params)
    if (value > 1) next.set('page', value)
    else next.delete('page')
    setParams(next)
  }

  if (!data.previous && !data.next) return null
  return (
    <nav className="company-pagination" aria-label="Company pages">
      <button className="button secondary" type="button" disabled={!data.previous}
        onClick={() => changePage(page - 1)}><ArrowLeft size={16} aria-hidden="true" /> Previous</button>
      <span>Page {page}</span>
      <button className="button secondary" type="button" disabled={!data.next}
        onClick={() => changePage(page + 1)}>Next <ArrowRight size={16} aria-hidden="true" /></button>
    </nav>
  )
}

const companyFilters = [
  { name: 'industry', label: 'Industry', maxLength: 150 },
  { name: 'location', label: 'Location', maxLength: 150 },
]

export function CompanyDirectoryPage() {
  const [params, setParams] = useSearchParams()
  const request = useCompanyRequest(`?${params}`)
  const data = request.data

  return (
    <MarketplaceDirectory title="Companies" description="Get to know the teams behind the opportunities."
      searchLabel="Search companies" placeholder="Company name or keyword"
      fields={companyFilters} params={params} setParams={setParams}
      status={<CompanyRequestStatus request={request} />}
      count={data?.count} resultLabel={(count) => count === 1 ? '1 company' : `${count} companies`}
      empty="No companies match your search"
      pagination={data && <CompanyPagination data={data} page={Number(params.get('page') || 1)} params={params} setParams={setParams} />}>
      {data?.results.map((company) => <CompanyCard key={company.slug} company={company} />)}
    </MarketplaceDirectory>
  )
}

export function CompanyProfilePage() {
  const { slug } = useParams()
  const request = useCompanyRequest(`${encodeURIComponent(slug)}/`)
  const company = request.data
  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/companies"><ArrowLeft size={16} aria-hidden="true" /> Companies</Link>
      <CompanyRequestStatus request={request} />
      {company && (
        <article className="company-profile">
          <div className="company-cover">{company.cover_image && <img src={company.cover_image} alt="" />}</div>
          <div className="company-profile-body">
            <CompanyLogo logo={company.logo} />
            <div className="company-profile-title">
              <h1>{company.name}</h1><VerificationBadge verified={company.is_verified} />
            </div>
            <p className="company-profile-meta">
              <span><Building2 size={16} aria-hidden="true" />{company.industry}</span>
              <span><MapPin size={16} aria-hidden="true" />{company.location}</span>
            </p>
            {company.description && <section className="company-about"><h2>About</h2><p>{company.description}</p></section>}
            <dl className="profile-details company-details">
              {company.company_size && <div><dt>Company size</dt><dd>{companySizes[company.company_size]}</dd></div>}
              {company.founded_year && <div><dt>Founded</dt><dd>{company.founded_year}</dd></div>}
              {company.website && <div><dt>Website</dt><dd>{isCompanyWebsite(company.website)
                ? <a href={company.website}>{company.website}</a> : company.website}</dd></div>}
            </dl>
            <ReportButton key={company.id} type="company" id={company.id} />
          </div>
        </article>
      )}
      {company && <div className="company-open-jobs"><PublishedJobs company={company.slug} /></div>}
    </section>
  )
}

const companyTabs = [
  ['all', 'All Companies', 'total', 'You haven’t registered a company yet.'],
  ['active', 'Active', 'active', 'You have no active companies.'],
  ['archived', 'Archived', 'archived', 'You have no archived companies.'],
]

export function MyCompaniesPage() {
  const [params, setParams] = useSearchParams()
  const { state } = useLocation()
  const request = useCompanyRequest(`mine/?${params}`)
  const [selection, setSelection] = useState(null)
  const [notice, setNotice] = useState(state?.notice || '')
  const status = params.get('status') ?? 'all'
  const page = Number(params.get('page') || 1)

  function completeAction(message) {
    const leavesList = selection.action === 'delete' || status !== 'all'
    if (leavesList && page > 1 && request.data?.results.length === 1) {
      const previous = new URLSearchParams(params)
      if (page === 2) previous.delete('page')
      else previous.set('page', page - 1)
      setParams(previous, { replace: true })
    }
    setNotice(message)
    setSelection(null)
    request.retry()
  }

  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard"><ArrowLeft size={16} aria-hidden="true" /> Dashboard</Link>
      <div className="workspace-heading">
        <h1 className="listing-section-title">Your companies</h1>
        <Link className="button primary" to="/dashboard/companies/new"><Plus size={18} aria-hidden="true" /> Register company</Link>
      </div>
      {notice && <p className="form-notice" role="status">{notice}</p>}
      <nav className="company-tabs" aria-label="Company status">
        {companyTabs.map(([value, label, count]) => (
          <Link key={value} to={value === 'all' ? '.' : `?status=${value}`}
            aria-current={status === value ? 'page' : undefined}>
            {label}{request.data && <span className="company-tab-count">{request.data.counts[count]}</span>}
          </Link>
        ))}
      </nav>
      <CompanyRequestStatus request={request} />
      {request.data && (
        <>
          {request.data.count === 0 && <EmptyState title={companyTabs.find(([value]) => value === status)?.[3] || 'No companies in this view'} />}
          <div className="listing-grid">
            {request.data.results.map((company) => (
              <CompanyCard key={company.slug} company={company}>
                {company.is_active ? (
                  <>
                    <Link className="button secondary" to={`/dashboard/companies/${company.slug}/edit`}>Edit</Link>
                    <Link className="button secondary" to={`/dashboard/jobs?company=${encodeURIComponent(company.slug)}`}>Manage jobs</Link>
                  </>
                ) : (
                  <button type="button" className="button secondary"
                    onClick={() => setSelection({ action: 'restore', company })}>Restore</button>
                )}
                <ActionMenu label={company.name}>
                  {company.is_active ? (
                    <button type="button" onClick={() => setSelection({ action: 'archive', company })}>Archive</button>
                  ) : (
                    <button type="button" className="action-menu-danger"
                      onClick={() => setSelection({ action: 'delete', company })}>Delete permanently</button>
                  )}
                </ActionMenu>
              </CompanyCard>
            ))}
          </div>
          <CompanyPagination data={request.data} page={page} params={params} setParams={setParams} />
        </>
      )}
      {selection && <CompanyActionDialog {...selection} onCancel={() => setSelection(null)} onSuccess={completeAction} />}
    </section>
  )
}
