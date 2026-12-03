import { useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { PlanningLink, PlanningPageHeader } from '../components/planning/PlanningPageHeader'
import { Alert } from '../components/ui/Alert'
import { Badge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { FinancialMetric } from '../components/ui/FinancialMetric'
import { useMonthlyClose } from '../hooks/useMonthlyClose'
import { formatCurrency } from '../lib/currency'
import { planningMonthLabel, planningPeriodFromSearch, shiftPlanningPeriod } from '../lib/planningPeriod'
import type { CurrencyCode } from '../lib/currency'
import type {
  MonthlyCloseCurrent,
  MonthlyCloseSnapshot,
  MonthlyCloseStatus,
  MonthlyCloseSummary,
} from '../types'

function formatClosedAt(value: string): string {
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(value))
}

const STATUS_COPY: Record<MonthlyCloseStatus, string> = {
  in_progress: 'In progress',
  ready_to_close: 'Automatic close pending',
  blocked: 'Waiting for complete data',
  closed: 'Closed',
  updating: 'Updating automatically',
}

function statusClasses(status: MonthlyCloseStatus): string {
  if (status === 'closed') return 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-900/70 dark:bg-emerald-950/40 dark:text-emerald-200'
  if (status === 'blocked') return 'border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900/70 dark:bg-amber-950/40 dark:text-amber-200'
  if (status === 'ready_to_close' || status === 'updating') return 'border-violet-200 bg-violet-50 text-violet-800 dark:border-violet-900/70 dark:bg-violet-950/40 dark:text-violet-200'
  return 'border-neutral-200 bg-neutral-50 text-neutral-700 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-200'
}

function money(amount: number | null | undefined, currency: CurrencyCode | null | undefined, hide?: boolean): string {
  if (amount === null || amount === undefined || !currency) return '—'
  return formatCurrency(amount, currency, hide)
}

function Line({ label, amount, currency }: { label: string; amount: number | null | undefined; currency: CurrencyCode | null | undefined }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-1.5 text-sm">
      <span className="text-neutral-500 dark:text-neutral-400">{label}</span>
      <span className="tabular-nums font-medium text-neutral-900 dark:text-neutral-50">{money(amount, currency)}</span>
    </div>
  )
}

export function MonthlyClosePage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const { year, month } = useMemo(() => planningPeriodFromSearch(searchParams), [searchParams])
  const closeState = useMonthlyClose(year, month)
  const label = planningMonthLabel(year, month)
  const summary = closeState.summary

  function navigateMonth(offset: number) {
    const next = shiftPlanningPeriod({ year, month }, offset)
    setSearchParams({ year: String(next.year), month: String(next.month) })
  }

  const error = closeState.error
  const current = summary?.current
  const reporting = current?.reportingCurrency

  return (
    <section>
      <PlanningPageHeader stage="close" eyebrow="Monthly planning" title="Automatic month close" description="Completed months close automatically. Later transaction changes update the snapshot without requiring review or submission." year={year} month={month} monthLabel={label} onNavigateMonth={navigateMonth}>
        <PlanningLink to={`/cashflow?year=${year}&month=${month}`}>Open Cash Flow</PlanningLink>
      </PlanningPageHeader>

      {error && <Alert tone="danger" className="mb-5">{error}</Alert>}

      {closeState.loading || !summary || !current || !reporting ? (
        <p className="rounded-2xl border border-neutral-200 bg-white px-5 py-8 text-sm text-neutral-500 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-400">Loading monthly close…</p>
      ) : (
        <CloseBody
          summary={summary}
          current={current}
          reporting={reporting}
          label={label}
          year={year}
          month={month}
        />
      )}
    </section>
  )
}

function CloseBody({
  summary,
  current,
  reporting,
  label,
  year,
  month,
}: {
  summary: MonthlyCloseSummary
  current: MonthlyCloseCurrent
  reporting: CurrencyCode
  label: string
  year: number
  month: number
}) {
  const snapshot = summary.latestSnapshot
  const lastDay = new Intl.DateTimeFormat('en-US', { month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${summary.lastDay}T00:00:00Z`))
  const budgetCurrency = current.budgetCurrency

  return (
    <div className="space-y-5">
      <Card className={`border px-5 py-4 ${statusClasses(summary.status)}`}>
        <div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-[0.14em]">Automatic close</p><h2 className="mt-1 text-lg font-semibold">{STATUS_COPY[summary.status]}</h2></div><Badge tone={summary.status === 'closed' ? 'success' : summary.status === 'blocked' ? 'warning' : summary.status === 'ready_to_close' || summary.status === 'updating' ? 'primary' : 'neutral'}>{STATUS_COPY[summary.status]}</Badge></div>
        {summary.status === 'in_progress' && <p className="mt-2 text-sm leading-6">{label} is still in progress. It will close automatically after {lastDay}.</p>}
        {summary.status === 'ready_to_close' && <p className="mt-2 text-sm leading-6">This completed month will be closed automatically. No action is needed.</p>}
        {summary.status === 'blocked' && summary.blockers.map((item) => (
          <p key={item} className="mt-2 text-sm leading-6">{item} Automatic close will retry; no action is needed.</p>
        ))}
        {summary.status === 'closed' && snapshot && (
          <p className="mt-2 text-sm leading-6">{label} closed automatically · Revision {snapshot.revisionNumber} · {formatClosedAt(snapshot.closedAt)}.</p>
        )}
        {summary.status === 'updating' && <p className="mt-2 text-sm leading-6">Financial changes are being incorporated into the next automatic snapshot. No action is needed.</p>}
      </Card>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <FinancialMetric label="Income" value={money(current.incomeTotal, reporting, false)} detail="Scheduled and recorded" />
        <FinancialMetric label="Expenses" value={money(-current.expenseTotal, reporting, false)} detail="Fixed and variable" />
        <FinancialMetric label="Net cash flow" value={money(current.netCashFlow, reporting, false)} tone={current.netCashFlow < 0 ? 'negative' : 'positive'} detail={current.netCashFlow < 0 ? 'Deficit for this month' : 'Available after expenses'} />
        <FinancialMetric label="Budget result"
          value={
            current.hasBudget && current.safeToSpend !== null && budgetCurrency
              ? `${money(Math.abs(current.safeToSpend), budgetCurrency, false)} ${current.safeToSpend < 0 ? 'over' : 'under'}`
              : current.hasBudget ? 'Incomplete' : 'No budget'
          }
          detail={current.hasBudget ? 'Existing budget comparison' : 'No monthly plan'}
        />
      </div>

      {summary.status === 'in_progress' && (
        <div className="flex flex-wrap gap-3">
          <Link to={`/cashflow?year=${year}&month=${month}`} className="rounded-full border border-neutral-200 bg-white px-4 py-2 text-sm font-medium dark:border-neutral-700 dark:bg-neutral-900">View Cash Flow</Link>
          <Link to={`/budget?year=${year}&month=${month}`} className="rounded-full border border-neutral-200 bg-white px-4 py-2 text-sm font-medium dark:border-neutral-700 dark:bg-neutral-900">View Budget</Link>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
      <ReviewCard title="Month result">
        <Line label="Income" amount={current.incomeTotal} currency={reporting} />
        <Line label="Expenses" amount={-current.expenseTotal} currency={reporting} />
        <div className="mt-2 border-t border-neutral-200 pt-2 dark:border-neutral-800">
          <Line label={current.netCashFlow < 0 ? 'Deficit' : 'Net cash flow'} amount={current.netCashFlow < 0 ? Math.abs(current.netCashFlow) : current.netCashFlow} currency={reporting} />
        </div>
      </ReviewCard>

      <ReviewCard title="Income">
        <Line label="Scheduled income" amount={current.scheduledIncomeTotal} currency={reporting} />
        <Line label="Manual / additional income" amount={current.manualIncomeTotal} currency={reporting} />
        <div className="mt-2 border-t border-neutral-200 pt-2 dark:border-neutral-800">
          <Line label="Total" amount={current.incomeTotal} currency={reporting} />
        </div>
      </ReviewCard>

      <ReviewCard title="Expenses">
        <Line label="Fixed commitments" amount={current.fixedExpenseTotal} currency={reporting} />
        <Line label="Variable spending" amount={current.variableExpenseTotal} currency={reporting} />
        <div className="mt-2 border-t border-neutral-200 pt-2 dark:border-neutral-800">
          <Line label="Total" amount={current.expenseTotal} currency={reporting} />
        </div>
        <p className="mt-3 text-xs text-neutral-500 dark:text-neutral-400">Completed loan repayments are imported from Bank activity as Loan expenses, never generated from the loan schedule.</p>
      </ReviewCard>

      <ReviewCard title="Budget">
        {!current.hasBudget ? (
          <p className="text-sm text-neutral-500 dark:text-neutral-400">No monthly budget was configured.</p>
        ) : (
          <>
            <Line label="Planned variable budget" amount={current.plannedVariableBudgetTotal} currency={budgetCurrency} />
            <Line label="Actual variable spending" amount={current.budgetActualVariableExpenseTotal} currency={budgetCurrency} />
            <div className="mt-2 border-t border-neutral-200 pt-2 dark:border-neutral-800">
              <Line
                label={current.safeToSpend !== null && current.safeToSpend < 0 ? 'Over budget' : 'Under budget'}
                amount={current.safeToSpend === null ? null : Math.abs(current.safeToSpend)}
                currency={budgetCurrency}
              />
            </div>
            <Line label="Unbudgeted spending" amount={current.unbudgetedSpendTotal} currency={budgetCurrency} />
            {current.plannedSavingsAmount !== null && (
              <div className="mt-4 border-t border-neutral-200 pt-3 dark:border-neutral-800">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-neutral-500">Savings target</p>
                <Line label="Planned" amount={current.plannedSavingsAmount} currency={budgetCurrency} />
                <Line label="Net cash flow" amount={current.netCashFlow} currency={reporting} />
                {current.savingsTargetVariance !== null && (
                  <Line
                    label={current.savingsTargetVariance < 0 ? 'Below target' : 'Above target'}
                    amount={Math.abs(current.savingsTargetVariance)}
                    currency={reporting}
                  />
                )}
              </div>
            )}
          </>
        )}
      </ReviewCard>

      <ReviewCard title="Saving Pot">
        {current.savingPotStatus === 'not_configured' && <p className="text-sm text-neutral-500 dark:text-neutral-400">No Saving Pot configured.</p>}
        {current.savingPotStatus === 'independent' && <p className="text-sm text-neutral-500 dark:text-neutral-400">Monthly close does not transfer or reconcile cash flow into the pot. Only expense transactions categorized as Saving update it automatically.</p>}
        {current.savingPotStatus !== 'not_configured' && current.savingPotStatus !== 'independent' && <p className="text-sm text-neutral-500 dark:text-neutral-400">Legacy month-end cash-flow application; no new applications are created.</p>}
      </ReviewCard></div>

      {summary.history.length > 0 && (
        <section>
          <h3 className="text-sm font-semibold text-neutral-900 dark:text-neutral-50">Automatic snapshot history</h3>
          <div className="mt-3 grid gap-3">
            {summary.history.map((item) => (
              <HistoryCard key={item.id} snapshot={item} reporting={item.reportingCurrency} />
            ))}
          </div>
        </section>
      )}

      <p className="text-xs text-neutral-500 dark:text-neutral-400">
        Month-end snapshots are automatic. Historical transactions stay editable, and changes are reflected in an automatic snapshot revision.
      </p>
    </div>
  )
}

function ReviewCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-neutral-200 bg-white p-5 dark:border-neutral-800 dark:bg-neutral-900">
      <h3 className="text-sm font-semibold text-neutral-900 dark:text-neutral-50">{title}</h3>
      <div className="mt-3">{children}</div>
    </section>
  )
}

function HistoryCard({ snapshot, reporting }: { snapshot: MonthlyCloseSnapshot; reporting: CurrencyCode }) {
  return (
    <article className="rounded-2xl border border-neutral-200 bg-white px-4 py-4 dark:border-neutral-800 dark:bg-neutral-900">
      <p className="text-sm font-semibold text-neutral-900 dark:text-neutral-50">Revision {snapshot.revisionNumber}</p>
      <p className="mt-1 text-sm text-neutral-500 dark:text-neutral-400">{formatClosedAt(snapshot.closedAt)}</p>
      <p className="mt-2 break-all text-sm tabular-nums text-neutral-800 dark:text-neutral-200">Net cash flow {formatCurrency(snapshot.netCashFlow, reporting)}</p>
      {snapshot.note && <p className="mt-2 text-sm text-neutral-600 dark:text-neutral-300">{snapshot.note}</p>}
    </article>
  )
}
