import DashboardHero from './DashboardHero'
import DashboardOrientation from './DashboardOrientation'
import ShipmentPulse from './ShipmentPulse'
import DashboardWorkspace from './DashboardWorkspace'
import { useDashboardData } from './useDashboardData'
import './DashboardPage.css'

export default function DashboardPage() {
  const data = useDashboardData()

  return (
    <div className="page-enter page-dashboard">
      <DashboardHero
        role={data.role}
        name={data.user?.fullName ?? data.user?.username ?? data.t('brand.defaultUser')}
        priorityCount={data.exceptionCounts.total}
        approvalCount={data.inboxCount}
        unreadCount={data.unreadCount}
        showApprovals={data.canViewApprovals}
      />
      <DashboardOrientation role={data.role} />
      <ShipmentPulse data={data} />
      <DashboardWorkspace data={data} />
    </div>
  )
}
