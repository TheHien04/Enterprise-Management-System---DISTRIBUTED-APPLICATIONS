import { useCallback, useMemo } from 'react'
import {
  billingApi,
  contractsApi,
  notificationsApi,
  operationsApi,
  pricingApi,
  workflowsApi,
} from '@/api/modules'
import { canAccessPath } from '@/config/rbac'
import { useAuth } from '@/context/AuthContext'
import { useLocale } from '@/context/LocaleContext'
import { useAsync } from '@/hooks/useAsync'
import { buildExceptions, countBySeverity, daysUntil } from '@/lib/exceptions'
import type { MessageKey } from '@/i18n/messages'
import type { UserRole } from '@/types/auth'
import type { Contract, PriceList } from '@/types/domain'

type FlowStepKeys = readonly [title: MessageKey, description: MessageKey]

const DEFAULT_FLOW: FlowStepKeys[] = [
  ['dash.flowStep1Title', 'dash.flowStep1Desc'],
  ['dash.flowStep2Title', 'dash.flowStep2Desc'],
  ['dash.flowStep3Title', 'dash.flowStep3Desc'],
  ['dash.flowStep4Title', 'dash.flowStep4Desc'],
  ['dash.flowStep5Title', 'dash.flowStep5Desc'],
]

const FLOW_BY_ROLE: Record<UserRole, FlowStepKeys[]> = {
  SALES_STAFF: DEFAULT_FLOW,
  SALES_MANAGER: DEFAULT_FLOW,
  LEGAL: [
    ['dash.legalStep1Title', 'dash.legalStep1Desc'],
    ['dash.legalStep2Title', 'dash.legalStep2Desc'],
  ],
  ACCOUNTING: [
    ['dash.accStep1Title', 'dash.accStep1Desc'],
    ['dash.accStep2Title', 'dash.accStep2Desc'],
    ['dash.accStep3Title', 'dash.accStep3Desc'],
  ],
  OPERATIONS: [
    ['dash.opsStep1Title', 'dash.opsStep1Desc'],
    ['dash.opsStep2Title', 'dash.opsStep2Desc'],
    ['dash.opsStep3Title', 'dash.opsStep3Desc'],
  ],
  DIRECTOR: DEFAULT_FLOW,
  ADMIN: DEFAULT_FLOW,
  CUSTOMER: [
    ['dash.customerStep1Title', 'dash.customerStep1Desc'],
    ['dash.customerStep2Title', 'dash.customerStep2Desc'],
    ['dash.customerStep3Title', 'dash.customerStep3Desc'],
  ],
}

function isExpiringWithin30Days(date: string): boolean {
  const days = daysUntil(date)
  return days >= 0 && days <= 30
}

export function useDashboardData() {
  const { user, hasRole } = useAuth()
  const { t } = useLocale()
  const role = user?.roles[0] ?? 'SALES_STAFF'
  const userId = user?.subject ?? ''
  const canAccess = (path: string) => canAccessPath(path, hasRole)

  const canViewApprovals = canAccess('/approvals')
  const canViewContracts = canAccess('/contracts')
  const canViewPricing = canAccess('/pricing')
  const canViewOperations = canAccess('/operations')
  const canViewBilling = canAccess('/billing')
  const canViewAudit = canAccess('/audit')

  const inbox = useAsync(
    async () => (canViewApprovals ? (await workflowsApi.inbox(role)).data : []),
    [role, canViewApprovals],
  )
  const contracts = useAsync(
    async () => (canViewContracts ? (await contractsApi.list()).data : []),
    [canViewContracts],
  )
  const priceLists = useAsync(
    async () => (canViewPricing ? (await pricingApi.listPriceLists()).data : []),
    [canViewPricing],
  )
  const billing = useAsync(
    async () => (canViewBilling ? (await billingApi.list()).data : []),
    [canViewBilling],
  )
  const volumes = useAsync(
    async () => (canViewOperations ? (await operationsApi.listVolumes()).data : []),
    [canViewOperations],
  )
  const periods = useAsync(
    async () => (canViewOperations ? (await operationsApi.listPeriods()).data : []),
    [canViewOperations],
  )
  const shipmentSnapshot = useAsync(
    async () => (canViewOperations ? (await operationsApi.listShipments({ limit: 200 })).data : []),
    [canViewOperations],
  )
  const notifications = useAsync(
    async () => (userId ? (await notificationsApi.list(userId)).data : []),
    [userId],
  )

  const loading = [
    inbox.loading, contracts.loading, priceLists.loading, billing.loading,
    volumes.loading, periods.loading, notifications.loading,
  ].some(Boolean)
  const hasDataErrors = [inbox, contracts, priceLists, billing, volumes, periods, notifications]
    .some((source) => Boolean(source.error))
  const hasPriorityDataErrors = [inbox.error, contracts.error, priceLists.error, billing.error]
    .some(Boolean)

  const exceptions = useMemo(
    () => buildExceptions({
      inbox: inbox.data,
      contracts: contracts.data,
      priceLists: priceLists.data,
      billing: billing.data,
    }),
    [inbox.data, contracts.data, priceLists.data, billing.data],
  )
  const exceptionCounts = useMemo(() => countBySeverity(exceptions), [exceptions])
  const activeContracts = useMemo(
    () => (contracts.data ?? []).filter((contract) => contract.status === 'ACTIVE').length,
    [contracts.data],
  )
  const pendingReview = useMemo(
    () => (contracts.data ?? []).filter((contract) => contract.status === 'UNDER_REVIEW').length,
    [contracts.data],
  )
  const openPeriods = useMemo(
    () => (periods.data ?? []).filter((period) => period.status === 'OPEN').length,
    [periods.data],
  )
  const unreadCount = useMemo(
    () => (notifications.data ?? []).filter((notification) => !notification.read).length,
    [notifications.data],
  )

  const expiringContracts = useMemo(() => (contracts.data ?? []).filter(
    (contract: Contract) => contract.status === 'ACTIVE' && isExpiringWithin30Days(contract.effective_to),
  ), [contracts.data])
  const expiringPriceLists = useMemo(() => (priceLists.data ?? []).filter(
    (priceList: PriceList) => ['EFFECTIVE', 'APPROVED'].includes(priceList.status)
      && isExpiringWithin30Days(priceList.effective_to),
  ), [priceLists.data])

  const flowSteps = FLOW_BY_ROLE[role].map(([titleKey, descriptionKey]) => ({
    title: t(titleKey),
    desc: t(descriptionKey),
  }))

  const retryAll = useCallback(async () => {
    await Promise.allSettled([
      inbox.reload(), contracts.reload(), priceLists.reload(), billing.reload(),
      volumes.reload(), periods.reload(), notifications.reload(),
      shipmentSnapshot.reload(),
    ])
  }, [inbox.reload, contracts.reload, priceLists.reload, billing.reload, volumes.reload, periods.reload, notifications.reload, shipmentSnapshot.reload])

  return {
    user,
    role,
    t,
    loading,
    hasDataErrors,
    hasPriorityDataErrors,
    canViewApprovals,
    canViewContracts,
    canViewPricing,
    canViewOperations,
    canViewBilling,
    canViewAudit,
    inboxCount: inbox.data?.length ?? 0,
    contractsCount: contracts.data?.length ?? 0,
    activeContracts,
    pendingReview,
    priceListCount: priceLists.data?.length ?? 0,
    volumeCount: volumes.data?.length ?? 0,
    openPeriods,
    shipmentSnapshot: {
      records: shipmentSnapshot.data ?? [],
      loading: shipmentSnapshot.loading,
      error: shipmentSnapshot.error,
      reload: shipmentSnapshot.reload,
    },
    billingCount: billing.data?.length ?? 0,
    unreadCount,
    exceptions,
    exceptionCounts,
    expiringContracts,
    expiringPriceLists,
    flowSteps,
    retryAll,
  }
}

export type DashboardData = ReturnType<typeof useDashboardData>
