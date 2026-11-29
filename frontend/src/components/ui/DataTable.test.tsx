import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import DataTable, { type DataTableColumn } from './DataTable'

vi.mock('@/context/LocaleContext', () => ({
  useLocale: () => ({ t: (key: string) => key }),
}))

vi.mock('@/components/ui', () => ({
  EmptyState: () => <div>No data</div>,
  LoadingState: () => <div>Loading</div>,
}))

interface Row {
  name: string
  amount: number
}

const columns: DataTableColumn<Row>[] = [
  { key: 'name', header: 'Name', sortable: true, sortValue: (row) => row.name, render: (row) => row.name },
  { key: 'amount', header: 'Amount', sortable: true, sortValue: (row) => row.amount, render: (row) => row.amount },
]

function renderTable() {
  return render(
    <DataTable
      columns={columns}
      data={[{ name: 'Alpha', amount: 20 }, { name: 'Beta', amount: 10 }]}
      rowKey={(row) => row.name}
      searchKeys={(row) => `${row.name} ${row.amount}`}
      searchPlaceholder="Search records"
    />,
  )
}

describe('DataTable interactions', () => {
  it('labels search and filters rows from the query', () => {
    renderTable()

    fireEvent.change(screen.getByRole('textbox', { name: 'Search records' }), {
      target: { value: 'beta' },
    })

    expect(screen.getByText('Beta')).toBeInTheDocument()
    expect(screen.queryByText('Alpha')).not.toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('1 pagination.records')
  })

  it('announces the active sort direction on only the sorted heading', () => {
    renderTable()

    const sortButton = screen.getByRole('button', { name: 'Sort by Name' })
    const sortedHeading = screen.getByRole('columnheader', { name: 'Name' })
    const otherHeading = screen.getByRole('columnheader', { name: 'Amount' })

    expect(sortedHeading).not.toHaveAttribute('aria-sort')
    fireEvent.click(sortButton)
    expect(sortedHeading).toHaveAttribute('aria-sort', 'ascending')
    expect(otherHeading).not.toHaveAttribute('aria-sort')

    fireEvent.click(sortButton)
    expect(sortedHeading).toHaveAttribute('aria-sort', 'descending')
  })
})
