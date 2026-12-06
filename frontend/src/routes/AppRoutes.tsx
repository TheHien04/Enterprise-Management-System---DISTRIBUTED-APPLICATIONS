import { lazy, Suspense } from 'react'
import { Navigate, Outlet, Route, Routes } from 'react-router-dom'
import { LoadingState } from '@/components/ui'
import AppLayout from '@/components/layout/AppLayout'
import ProtectedRoute from './ProtectedRoute'
import RoleRoute from './RoleRoute'

const LoginPage = lazy(() => import('@/pages/auth/LoginPage'))
const PublicLandingPage = lazy(() => import('@/pages/public/PublicLandingPage'))
const OidcCallbackPage = lazy(() => import('@/pages/auth/OidcCallbackPage'))
const DashboardPage = lazy(() => import('@/pages/dashboard/DashboardPage'))
const GettingStartedPage = lazy(() => import('@/pages/guide/GettingStartedPage'))
const CustomersPage = lazy(() => import('@/pages/customers/CustomersPage'))
const CustomerDetailPage = lazy(() => import('@/pages/customers/CustomerDetailPage'))
const ContractsPage = lazy(() => import('@/pages/contracts/ContractsPage'))
const ContractDetailPage = lazy(() => import('@/pages/contracts/ContractDetailPage'))
const AppendicesPage = lazy(() => import('@/pages/contracts/AppendicesPage'))
const AppendixDetailPage = lazy(() => import('@/pages/contracts/AppendixDetailPage'))
const PriceListsPage = lazy(() => import('@/pages/pricing/PriceListsPage'))
const PriceListDetailPage = lazy(() => import('@/pages/pricing/PriceListDetailPage'))
const VolumesPage = lazy(() => import('@/pages/operations/VolumesPage'))
const ShipmentsPage = lazy(() => import('@/pages/shipments/ShipmentsPage'))
const QuoteRequestsPage = lazy(() => import('@/pages/quotes/QuoteRequestsPage'))
const BillingPage = lazy(() => import('@/pages/billing/BillingPage'))
const BillingDetailPage = lazy(() => import('@/pages/billing/BillingDetailPage'))
const EsignPage = lazy(() => import('@/pages/esign/EsignPage'))
const ApprovalsPage = lazy(() => import('@/pages/approvals/ApprovalsPage'))
const NotificationsPage = lazy(() => import('@/pages/notifications/NotificationsPage'))
const AuditPage = lazy(() => import('@/pages/audit/AuditPage'))
const AdminPage = lazy(() => import('@/pages/admin/AdminPage'))
const ExceptionsPage = lazy(() => import('@/pages/exceptions/ExceptionsPage'))
const EventObservatoryPage = lazy(() => import('@/pages/observability/EventObservatoryPage'))
const ForbiddenPage = lazy(() => import('@/pages/errors/ForbiddenPage'))

function RouteLoadingBoundary() {
  return (
    <Suspense fallback={<LoadingState label="Loading page…" />}>
      <Outlet />
    </Suspense>
  )
}

export default function AppRoutes() {
  return (
    <Suspense fallback={<LoadingState label="Loading page…" />}>
      <Routes>
        <Route path="/" element={<PublicLandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/auth/callback" element={<OidcCallbackPage />} />
        <Route element={<ProtectedRoute />}>
          <Route element={<AppLayout />}>
            <Route element={<RouteLoadingBoundary />}>
              <Route element={<RoleRoute />}>
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/guide" element={<GettingStartedPage />} />
                <Route path="/exceptions" element={<ExceptionsPage />} />
                <Route path="/customers" element={<CustomersPage />} />
                <Route path="/customers/:id" element={<CustomerDetailPage />} />
                <Route path="/contracts" element={<ContractsPage />} />
                <Route path="/contracts/:id" element={<ContractDetailPage />} />
                <Route path="/appendices" element={<AppendicesPage />} />
                <Route path="/appendices/:id" element={<AppendixDetailPage />} />
                <Route path="/pricing" element={<PriceListsPage />} />
                <Route path="/pricing/:id" element={<PriceListDetailPage />} />
                <Route path="/operations" element={<VolumesPage />} />
                <Route path="/shipments" element={<ShipmentsPage />} />
                <Route path="/quotes" element={<QuoteRequestsPage />} />
                <Route path="/billing" element={<BillingPage />} />
                <Route path="/billing/:id" element={<BillingDetailPage />} />
                <Route path="/esign" element={<EsignPage />} />
                <Route path="/approvals" element={<ApprovalsPage />} />
                <Route path="/notifications" element={<NotificationsPage />} />
                <Route path="/audit" element={<AuditPage />} />
                <Route path="/observability" element={<EventObservatoryPage />} />
                <Route path="/admin" element={<AdminPage />} />
              </Route>
              <Route path="/forbidden" element={<ForbiddenPage />} />
            </Route>
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </Suspense>
  )
}
