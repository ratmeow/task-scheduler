import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, ApiError, message, SessionChangedError } from './api'
import type { Task } from './api'
import { TaskDialog } from './TaskDialog'
import type { TaskDialogMode } from './TaskDialog'

const pageSizes = [20, 40, 60] as const
const filters = ['All', 'Open', 'Completed'] as const
const viewLabels = { All: 'All Tasks', Open: 'Open', Completed: 'Completed' }
const sorts = {
  updated_ts: { label: 'Recently updated', descending: true },
  due_ts: { label: 'Due soonest', descending: false },
  created_ts: { label: 'Newest', descending: true },
  name: { label: 'Name', descending: false },
}
const dueDate = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const compactDueDate = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })
const otherYearDueDate = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
const dueTime = new Intl.DateTimeFormat(undefined, { timeStyle: 'short' })
const groups = [{ title: 'To Do', complete: false }, { title: 'Completed', complete: true }]
const narrowScreen = '(max-width: 1000px)'

type Query = {
  search: string
  filter: typeof filters[number]
  sort: keyof typeof sorts
  page: number
  pageSize: typeof pageSizes[number]
}

type TaskPage =
  | { query: Query; tasks: Task[] }
  | { query: Query; error: string }

function taskParams({ page, pageSize, search, filter, sort }: Query) {
  const params = new URLSearchParams({
    limit: String(pageSize + 1),
    offset: String((page - 1) * pageSize),
    sort_by: sort,
    sort_desc: String(sorts[sort].descending),
  })
  if (search.trim()) params.set('name', search.trim())
  if (filter !== 'All') params.set('is_complete', String(filter === 'Completed'))
  return params
}

export function TaskWorkspace() {
  const navigate = useNavigate()
  const [query, setQuery] = useState<Query>({
    search: '', filter: 'All', sort: 'updated_ts', page: 1, pageSize: pageSizes[0],
  })
  const [result, setResult] = useState<TaskPage>()
  const [selectedId, setSelectedId] = useState<string>()
  const [dialog, setDialog] = useState<TaskDialogMode>()
  const [pending, setPending] = useState(false)
  const [pendingCompletion, setPendingCompletion] = useState<Pick<Task, 'task_id' | 'is_complete'>>()
  const [loggingOut, setLoggingOut] = useState(false)
  const [listRevision, setListRevision] = useState(0)
  const [success, setSuccess] = useState('')
  const [actionError, setActionError] = useState('')
  const [now, setNow] = useState(Date.now)
  const active = useRef(false)
  const searchInput = useRef<HTMLInputElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const detailHeading = useRef<HTMLHeadingElement>(null)
  const rowButtons = useRef(new Map<string, HTMLButtonElement>())
  const previousDetail = useRef<string>(undefined)
  const previousSelection = useRef<string>(undefined)
  const current = result?.query === query ? result : undefined
  const tasks = current && 'tasks' in current ? current.tasks : undefined
  const visibleTasks = tasks?.slice(0, query.pageSize).filter(task =>
    query.filter === 'All' || task.is_complete === (query.filter === 'Completed'))
  const explicitTask = visibleTasks?.find(task => task.task_id === selectedId)
  const selectedTask = explicitTask ?? visibleTasks?.[0]
  const selectedTaskId = selectedTask?.task_id
  const detailId = explicitTask?.task_id
  const taskCount = visibleTasks?.length
  const hasNextPage = (tasks?.length ?? 0) > query.pageSize
  const listError = current && 'error' in current ? current.error : ''
  const today = new Date(now)

  useLayoutEffect(() => {
    const previousId = previousDetail.current
    const previousTaskId = previousSelection.current
    previousDetail.current = detailId
    previousSelection.current = selectedTaskId
    if (window.matchMedia(narrowScreen).matches && detailId !== previousId) {
      if (detailId) detailHeading.current?.focus()
      else if (previousId) (rowButtons.current.get(previousId) ?? heading.current)?.focus()
    } else if (previousTaskId && previousTaskId !== selectedTaskId && document.activeElement === document.body) {
      heading.current?.focus()
    }
  }, [detailId, selectedTaskId])

  useEffect(() => {
    active.current = true
    return () => { active.current = false }
  }, [])

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    if (!success) return
    const timer = window.setTimeout(() => setSuccess(''), 5000)
    return () => window.clearTimeout(timer)
  }, [success])

  useEffect(() => {
    if (dialog || loggingOut) return
    function focusSearch(event: KeyboardEvent) {
      if (event.key.toLowerCase() !== 'k' || !(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey) return
      event.preventDefault()
      if (window.matchMedia(narrowScreen).matches && detailId) {
        setSelectedId(undefined)
        window.requestAnimationFrame(() => {
          searchInput.current?.focus()
          searchInput.current?.select()
        })
        return
      }
      searchInput.current?.focus()
      searchInput.current?.select()
    }
    window.addEventListener('keydown', focusSearch)
    return () => window.removeEventListener('keydown', focusSearch)
  }, [detailId, dialog, loggingOut])

  useEffect(() => {
    if (loggingOut) return
    let currentRequest = true
    void api.tasks(taskParams(query)).then(tasks => {
      if (!currentRequest || !active.current) return
      setSelectedId(id => tasks.slice(0, query.pageSize).some(task => task.task_id === id) ? id : undefined)
      if (!tasks.length && query.page > 1) {
        setQuery(value => value === query ? { ...query, page: query.page - 1 } : value)
        return
      }
      setResult({ query, tasks })
    }).catch((error: unknown) => {
      if (!currentRequest || !active.current || error instanceof SessionChangedError) return
      if (error instanceof ApiError && error.status === 401) {
        navigate('/login', { replace: true, state: { error: 'Please log in to continue.' } })
      } else {
        setResult({ query, error: message(error) })
      }
    })
    return () => { currentRequest = false }
  }, [query, listRevision, loggingOut, navigate])

  function changeQuery(changes: Partial<Query>) {
    setSuccess('')
    setActionError('')
    setSelectedId(undefined)
    setQuery(value => ({ ...value, page: 1, ...changes }))
  }

  async function mutate(
    operation: () => Promise<unknown>,
    notice: string,
    onError: (message: string) => void = setActionError,
    onSuccess?: () => void,
  ) {
    if (pending || loggingOut) return
    setPending(true)
    setActionError('')
    setSuccess('')
    try {
      await operation()
      if (!active.current) return
      onSuccess?.()
      setDialog(undefined)
      setSuccess(notice)
      setListRevision(value => value + 1)
    } catch (error) {
      if (!active.current || error instanceof SessionChangedError) return
      if (error instanceof ApiError && error.status === 401) {
        navigate('/login', { replace: true, state: { error: 'Please log in to continue.' } })
      } else {
        onError(message(error))
      }
    } finally {
      if (active.current) setPending(false)
    }
  }

  async function toggleCompletion(task: Task) {
    if (pending || loggingOut) return
    const completion = { task_id: task.task_id, is_complete: !task.is_complete }
    setPendingCompletion(completion)
    try {
      await mutate(
        () => api.updateTask(task.task_id, { is_complete: completion.is_complete }),
        completion.is_complete ? 'Task completed.' : 'Task reopened.',
        setActionError,
        () => setResult(page => {
          if (!page || !('tasks' in page)) return page
          return {
            ...page,
            tasks: page.tasks.map(item => item.task_id === completion.task_id ? { ...item, ...completion } : item),
          }
        }),
      )
    } finally {
      if (active.current) setPendingCompletion(undefined)
    }
  }

  async function logout() {
    active.current = false
    setLoggingOut(true)
    setDialog(undefined)
    let error: string | undefined
    try { await api.logout() } catch (cause) {
      error = `Sign-out could not be confirmed. ${message(cause)} Retry sign-out to clear your server session.`
    }
    navigate('/login', { replace: true, state: error ? { error, logoutFailed: true } : { success: 'You have been logged out.' } })
  }

  const feedback = !loggingOut && <div className="task-feedback">
    <div role="status">{success && <p className="notice success">{success}</p>}</div>
    {actionError && <p className="notice" role="alert">{actionError}</p>}
  </div>

  return <div className="workspace-shell">
    <aside className="workspace-sidebar">
      <div className="window-lights" aria-hidden="true"><span /><span /><span /></div>
      <div className="brand"><span className="brand-mark" aria-hidden="true" />Task Scheduler</div>
      <nav className="task-views" aria-label="Task views">
        {filters.map(filter => <button key={filter} aria-pressed={query.filter === filter} disabled={loggingOut}
          onClick={() => { if (query.filter !== filter) changeQuery({ filter }) }}>
          <span className={`icon view-icon view-${filter.toLowerCase()}`} aria-hidden="true" />
          {viewLabels[filter]}
        </button>)}
      </nav>
      <div className="sidebar-footer">
        <button className="quiet logout" disabled={loggingOut} onClick={() => void logout()}>
          <span className="icon icon-logout" aria-hidden="true" />
          <span>{loggingOut ? 'Logging out…' : 'Log out'}</span>
        </button>
      </div>
    </aside>
    <main className={detailId ? 'workspace detail-open' : 'workspace'} id="content">
      <div className="workspace-list">
        <header className="workspace-heading">
          <h1 ref={heading} tabIndex={-1}>{viewLabels[query.filter]}</h1>
          <button className="primary" disabled={!result || loggingOut || pending} onClick={() => setDialog({ kind: 'create' })}>
            <span className="icon icon-plus" aria-hidden="true" />New Task
          </button>
        </header>
        {!loggingOut && <div className="task-toolbar">
          <div className="task-search">
            <span className="icon icon-search" aria-hidden="true" />
            <input ref={searchInput} type="search" aria-label="Search tasks by name" placeholder="Search tasks"
              aria-keyshortcuts="Control+K Meta+K"
              value={query.search} onChange={event => changeQuery({ search: event.target.value })} />
            {!query.search && <kbd aria-hidden="true">Ctrl K</kbd>}
          </div>
          <label className="select-control">
            <span>Sort by</span>
            <select value={query.sort} onChange={event => changeQuery({ sort: event.target.value as Query['sort'] })}>
              {Object.entries(sorts).map(([value, { label }]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
        </div>}
        <div className="list-feedback">{feedback}</div>
        <section className="task-panel" aria-label="Task list">
          {loggingOut ? <p className="list-state muted" role="status">Closing your session…</p> : <>
            {!current && <p className="list-state muted" role="status">Loading tasks…</p>}
            {listError && <div className="list-state">
              <h2>Couldn’t load tasks</h2>
              <p className="muted" role="alert">{listError}</p>
              <button onClick={() => setQuery(value => ({ ...value }))}>Try again</button>
            </div>}
            {taskCount === 0 && <div className="list-state" role="status">
              <span className="icon view-icon view-all" aria-hidden="true" />
              <h2>{query.search.trim() ? 'No matching tasks' : query.filter === 'All' ? 'No tasks yet' : `No ${query.filter.toLowerCase()} tasks`}</h2>
              {query.search.trim() && <p className="muted">Try a different name.</p>}
              {!query.search.trim() && query.filter === 'All' && <p className="muted">Create a task to start planning.</p>}
            </div>}
            {groups.map(group => {
              const items = visibleTasks?.filter(task => task.is_complete === group.complete)
              if (!items?.length) return null
              return <section className="task-group" key={group.title} aria-label={group.title}>
                <h2>{group.title} <span>({items.length})</span></h2>
                <ul className="task-list">
                  {items.map(task => {
                    const due = new Date(task.due_ts)
                    const checked = pendingCompletion?.task_id === task.task_id ? pendingCompletion.is_complete : task.is_complete
                    const overdue = !checked && due.getTime() < now
                    const rowDate = due.getFullYear() === today.getFullYear() ? compactDueDate : otherYearDueDate
                    const isSelected = selectedTask?.task_id === task.task_id
                    return <li key={task.task_id} className={`task-row${checked ? ' completed' : ''}`}
                      data-selected={isSelected} data-explicit={explicitTask?.task_id === task.task_id}>
                      <CompletionControl task={task} checked={checked} pending={pending}
                        onChange={() => void toggleCompletion(task)} />
                      <button className="task-row-open" aria-label={`Show details for ${task.name}`}
                        aria-current={isSelected ? 'true' : undefined}
                        ref={node => {
                          if (node) rowButtons.current.set(task.task_id, node)
                          else rowButtons.current.delete(task.task_id)
                        }}
                        onClick={() => setSelectedId(task.task_id)}>
                        <span className="task-summary">
                          <span className="task-name" title={task.name}>{task.name}</span>
                          {task.description && <span className="task-description">{task.description}</span>}
                        </span>
                        <span className={overdue ? 'task-due overdue' : 'task-due'}>
                          <time title={dueDate.format(due)} dateTime={task.due_ts}>
                            {due.toDateString() === today.toDateString() ? dueTime.format(due) : rowDate.format(due)}
                          </time>
                          {overdue && <span>Overdue</span>}
                        </span>
                      </button>
                    </li>
                  })}
                </ul>
              </section>
            })}
          </>}
        </section>
        {!loggingOut && <footer className="task-pagination">
          <div className="page-summary">
            <p className="muted" role="status">
              {taskCount !== undefined && `${taskCount} ${taskCount === 1 ? 'task' : 'tasks'} on this page`}
            </p>
            <label className="select-control page-size">
              <span>Per page</span>
              <select value={query.pageSize} onChange={event => {
                const pageSize = pageSizes.find(size => String(size) === event.target.value)
                if (pageSize !== undefined) changeQuery({ pageSize })
              }}>
                {pageSizes.map(size => <option key={size} value={size}>{size}</option>)}
              </select>
            </label>
          </div>
          <nav className="task-page-controls" aria-label="Task pages">
            <button aria-label="Previous page" title="Previous page" disabled={query.page === 1 || !current || pending}
              onClick={() => changeQuery({ page: query.page - 1 })}><span className="chevron previous" aria-hidden="true" /></button>
            <span aria-live="polite">Page {query.page}</span>
            <button aria-label="Next page" title="Next page" disabled={!hasNextPage || pending}
              onClick={() => changeQuery({ page: query.page + 1 })}><span className="chevron" aria-hidden="true" /></button>
          </nav>
        </footer>}
      </div>
      <aside className="task-inspector" aria-label="Task details">
        {!loggingOut && selectedTask ? <div className="inspector-content" key={selectedTask.task_id}>
          <div className="inspector-toolbar">
            <button type="button" className="quiet inspector-back" onClick={() => setSelectedId(undefined)}>
              <span className="chevron previous" aria-hidden="true" />Back
            </button>
            <TaskActions pending={pending} onAction={kind => setDialog({ kind, task: selectedTask })} />
          </div>
          <div className="inspector-heading">
            <CompletionControl task={selectedTask}
              checked={pendingCompletion?.task_id === selectedTask.task_id ? pendingCompletion.is_complete : selectedTask.is_complete}
              pending={pending} onChange={() => void toggleCompletion(selectedTask)} />
            <h2 ref={detailHeading} tabIndex={-1}>{selectedTask.name}</h2>
          </div>
          <dl className="inspector-properties">
            <div><dt><span className="icon view-open" aria-hidden="true" />Status</dt>
              <dd><span className={selectedTask.is_complete ? 'inspector-status done' : 'inspector-status'}>
                {selectedTask.is_complete ? 'Completed' : 'Open'}
              </span></dd></div>
            <div><dt><span className="icon icon-calendar" aria-hidden="true" />Due date</dt>
              <dd><time dateTime={selectedTask.due_ts}>{dueDate.format(new Date(selectedTask.due_ts))}</time></dd></div>
          </dl>
          <section className="inspector-notes">
            <h3><span className="icon view-all" aria-hidden="true" />Notes</h3>
            {selectedTask.description ? <p>{selectedTask.description}</p> : <p className="muted">No notes</p>}
          </section>
          <div className="inspector-footer">
            <div className="inspector-feedback">{feedback}</div>
            <button type="button" disabled={pending} onClick={() => void toggleCompletion(selectedTask)}>
              <span className={selectedTask.is_complete ? 'icon view-open' : 'icon icon-check'} aria-hidden="true" />
              {selectedTask.is_complete ? 'Reopen Task' : 'Mark as Done'}
            </button>
          </div>
        </div> : !loggingOut && !listError && current && <p className="inspector-empty muted">No task selected</p>}
      </aside>
      {dialog && <TaskDialog mode={dialog} pending={pending} close={() => setDialog(undefined)} mutate={mutate} />}
    </main>
  </div>
}

function CompletionControl({ task, checked, pending, onChange }: {
  task: Task; checked: boolean; pending: boolean; onChange: () => void
}) {
  return <label className="task-checkbox" title={checked ? 'Reopen task' : 'Complete task'}>
    <input type="checkbox" aria-label={`Mark ${task.name} ${checked ? 'open' : 'complete'}`}
      checked={checked} aria-disabled={pending} onChange={onChange} />
  </label>
}

function TaskActions({ pending, onAction }: {
  pending: boolean; onAction: (kind: 'edit' | 'delete') => void
}) {
  const menu = useRef<HTMLDetailsElement>(null)
  const trigger = useRef<HTMLElement>(null)

  function close() {
    if (menu.current) menu.current.open = false
    trigger.current?.focus()
  }

  return <details ref={menu} className="task-actions"
    onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false
    }}
    onKeyDown={event => {
      if (event.key === 'Escape' && event.currentTarget.open) {
        event.preventDefault()
        close()
      }
    }}>
    <summary ref={trigger} aria-label="Task actions"><span aria-hidden="true">•••</span></summary>
    <div className="task-action-options">
      <button type="button" disabled={pending} onClick={() => { close(); onAction('edit') }}>Edit task</button>
      <button type="button" disabled={pending} onClick={() => { close(); onAction('delete') }}>Delete task</button>
    </div>
  </details>
}
