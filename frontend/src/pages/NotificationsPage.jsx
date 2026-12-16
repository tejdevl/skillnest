import { useSearchParams } from 'react-router'
import { JobPagination } from '../components/JobDisplay'
import { NotificationFeed } from '../components/NotificationFeed'
import { useAuth } from '../context/AuthContext'

export function NotificationsPage() {
  const { user } = useAuth()
  const [params, setParams] = useSearchParams()
  return (
    <section className="shell interior communication-page notification-page">
      <div className="workspace-heading"><h1>Notifications</h1></div>
      <div className="listing">
        <NotificationFeed key={user.id} userId={user.id} page={params.get('page') || 1}
          pagination={(data) => <JobPagination data={data} params={params} setParams={setParams} />} />
      </div>
    </section>
  )
}
