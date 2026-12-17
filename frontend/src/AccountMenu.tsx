import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { api, message, SessionChangedError } from './api'
import type { UserProfile } from './api'

export function AccountMenu({ loggingOut, logout }: { loggingOut: boolean; logout: () => Promise<void> }) {
  const [profile, setProfile] = useState<UserProfile>()
  const [loadFailed, setLoadFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [savingValue, setSavingValue] = useState<boolean>()
  const [saveError, setSaveError] = useState('')
  const trigger = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    if (loggingOut) return
    let active = true
    void api.user().then(user => {
      if (active) setProfile(user)
    }).catch((error: unknown) => {
      if (active && !(error instanceof SessionChangedError)) setLoadFailed(true)
    })
    return () => { active = false }
  }, [attempt, loggingOut])

  useEffect(() => {
    function reposition() {
      if (menu.current?.matches(':popover-open')) positionMenu()
    }
    window.addEventListener('resize', reposition)
    window.addEventListener('scroll', reposition, true)
    return () => {
      window.removeEventListener('resize', reposition)
      window.removeEventListener('scroll', reposition, true)
    }
  }, [])

  useLayoutEffect(() => {
    const element = dialog.current
    const opener = trigger.current
    if (!settingsOpen || !element) return
    element.showModal()
    return () => {
      element.close()
      opener?.focus()
    }
  }, [settingsOpen])

  function positionMenu() {
    const anchor = trigger.current?.getBoundingClientRect()
    if (!anchor || !menu.current) return
    menu.current.style.setProperty('--account-left', `${anchor.left}px`)
    menu.current.style.setProperty('--account-right', `${window.innerWidth - anchor.right}px`)
    menu.current.style.setProperty('--account-above', `${window.innerHeight - anchor.top + 6}px`)
    menu.current.style.setProperty('--account-below', `${anchor.bottom + 6}px`)
  }

  async function save(generateReport: boolean) {
    if (savingValue !== undefined) return
    setSavingValue(generateReport)
    setSaveError('')
    try {
      const settings = await api.updateDailyReports(generateReport)
      setProfile(user => user && { ...user, settings })
    } catch (error) {
      if (!(error instanceof SessionChangedError)) setSaveError(`Couldn’t save settings. ${message(error)}`)
    } finally {
      setSavingValue(undefined)
    }
  }

  return <div className="sidebar-footer">
    <button ref={trigger} className="quiet account-trigger" type="button" popoverTarget="workspace-account"
      disabled={loggingOut}>
      <span className="icon icon-profile" aria-hidden="true" />
      <span>{loggingOut ? 'Logging out…' : profile?.login ?? 'Account'}</span>
    </button>
    <div ref={menu} className="account-menu" id="workspace-account" popover="auto"
      onBeforeToggle={event => { if (event.newState === 'open') positionMenu() }}>
      <div className="account-menu-header">
        {profile ? <>
          <p className="account-login">{profile.login}</p>
          <p className="muted">{profile.email}</p>
        </> : loadFailed ? <p role="alert">Couldn’t load your account.</p> :
          <p className="muted" role="status">Loading account…</p>}
      </div>
      {loadFailed && <button type="button" onClick={() => {
        trigger.current?.focus()
        setLoadFailed(false)
        setAttempt(value => value + 1)
      }}>Try again</button>}
      {profile && <button type="button" aria-haspopup="dialog" onClick={() => {
        menu.current?.hidePopover()
        setSettingsOpen(true)
      }}>Settings</button>}
      <button type="button" onClick={() => { menu.current?.hidePopover(); void logout() }}>
        <span className="icon icon-logout" aria-hidden="true" />Log out
      </button>
    </div>
    {settingsOpen && profile && <dialog ref={dialog} className="task-dialog account-settings"
      aria-labelledby="account-settings-title" onCancel={event => {
        event.preventDefault()
        setSettingsOpen(false)
      }}>
      <h2 id="account-settings-title">Settings</h2>
      <label className="report-setting">
        <input type="checkbox" checked={savingValue ?? profile.settings.generate_report}
          disabled={savingValue !== undefined} aria-describedby={saveError ? 'report-save-error' : undefined}
          onChange={event => void save(event.target.checked)} />
        Generate daily reports
      </label>
      {saveError && <p className="notice" id="report-save-error" role="alert">{saveError}</p>}
      <div className="dialog-actions">
        <button type="button" onClick={() => setSettingsOpen(false)}>Close</button>
      </div>
    </dialog>}
  </div>
}
