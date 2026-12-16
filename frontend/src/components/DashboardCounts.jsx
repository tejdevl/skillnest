export function DashboardCounts({ data, labels }) {
  return (
    <dl className="dashboard-counts">
      {labels.map(([key, label]) => (
        <div key={key}>
          <dt>{label}</dt>
          <dd>{data[key].toLocaleString()}</dd>
        </div>
      ))}
    </dl>
  )
}
