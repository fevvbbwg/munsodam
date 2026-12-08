import { useEffect, useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowUpRight, Bookmark, Check, ChevronDown, Copy, History, KeyRound, LogOut, LockKeyhole, MessageSquareText, ShieldCheck, Star, Trash2, UserRound } from 'lucide-react'

type FeedbackItem = {
  id: string
  question: string
  rating: 'helpful' | 'needs_work'
  issue: 'wrong_source' | 'incomplete' | 'off_topic' | 'other' | null
  created_at: string
}

const issueLabels: Record<NonNullable<FeedbackItem['issue']>, string> = {
  wrong_source: '근거가 맞지 않음', incomplete: '답이 부족함', off_topic: '질문과 다름', other: '그 밖의 문제',
}

export default function AccountPage({
  name, email, method, sharedLibrary, canManageDocuments, recentSearchCount, savedEvidenceCount, favoriteCount,
  onBack, onLogout, onOpenActivity, onOpenSaved, onOpenFavorites,
}: {
  name: string
  email: string | null
  method: 'email' | 'kakao'
  sharedLibrary: boolean
  canManageDocuments: boolean
  recentSearchCount: number
  savedEvidenceCount: number
  favoriteCount: number
  onBack: () => void
  onLogout: () => Promise<void>
  onOpenActivity: () => void
  onOpenSaved: () => void
  onOpenFavorites: () => void
}) {
  const [passwordFormOpen, setPasswordFormOpen] = useState(false)
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [passwordConfirmation, setPasswordConfirmation] = useState('')
  const [passwordBusy, setPasswordBusy] = useState(false)
  const [passwordError, setPasswordError] = useState('')
  const [passwordMessage, setPasswordMessage] = useState('')
  const [recoveryCode, setRecoveryCode] = useState('')
  const [recoveryConfigured, setRecoveryConfigured] = useState(false)
  const [recoveryBusy, setRecoveryBusy] = useState(false)
  const [recoveryMessage, setRecoveryMessage] = useState('')
  const [recoveryError, setRecoveryError] = useState('')
  const [feedbackItems, setFeedbackItems] = useState<FeedbackItem[]>([])
  const [feedbackLoading, setFeedbackLoading] = useState(true)
  const [feedbackLoadingMore, setFeedbackLoadingMore] = useState(false)
  const [feedbackHasMore, setFeedbackHasMore] = useState(false)
  const [feedbackError, setFeedbackError] = useState('')
  const [feedbackReloadVersion, setFeedbackReloadVersion] = useState(0)
  const [deletingFeedbackId, setDeletingFeedbackId] = useState<string | null>(null)
  const [logoutBusy, setLogoutBusy] = useState(false)
  const [logoutError, setLogoutError] = useState('')

  async function handleLogout() {
    if (logoutBusy) return
    setLogoutBusy(true)
    setLogoutError('')
    try {
      await onLogout()
    } catch (error) {
      setLogoutError(error instanceof Error ? error.message : '로그아웃을 완료하지 못했어요. 다시 시도해 주세요.')
    } finally {
      setLogoutBusy(false)
    }
  }

  useEffect(() => {
    let active = true
    fetch('/api/answer-feedback')
      .then(async response => {
        if (!response.ok) throw new Error('평가 기록을 불러오지 못했어요.')
        return response.json() as Promise<{ items: FeedbackItem[]; has_more: boolean }>
      })
      .then(payload => { if (active) { setFeedbackItems(payload.items); setFeedbackHasMore(payload.has_more) } })
      .catch(() => { if (active) setFeedbackError('평가 기록을 불러오지 못했어요.') })
      .finally(() => { if (active) setFeedbackLoading(false) })
    return () => { active = false }
  }, [feedbackReloadVersion])

  async function loadMoreFeedback() {
    if (feedbackLoadingMore || !feedbackHasMore) return
    setFeedbackError('')
    setFeedbackLoadingMore(true)
    try {
      const response = await fetch(`/api/answer-feedback?offset=${feedbackItems.length}`)
      if (!response.ok) throw new Error('평가 기록을 더 불러오지 못했어요.')
      const payload = await response.json() as { items: FeedbackItem[]; has_more: boolean }
      setFeedbackItems(items => [...items, ...payload.items])
      setFeedbackHasMore(payload.has_more)
    } catch {
      setFeedbackError('평가 기록을 더 불러오지 못했어요.')
    } finally {
      setFeedbackLoadingMore(false)
    }
  }

  async function removeFeedback(id: string) {
    if (!window.confirm('이 평가 기록을 삭제할까요?')) return
    setFeedbackError('')
    setDeletingFeedbackId(id)
    try {
      const response = await fetch(`/api/answer-feedback/${encodeURIComponent(id)}`, { method: 'DELETE' })
      if (!response.ok) throw new Error('평가 기록을 삭제하지 못했어요.')
      setFeedbackItems(items => items.filter(item => item.id !== id))
    } catch {
      setFeedbackError('평가 기록을 삭제하지 못했어요.')
    } finally {
      setDeletingFeedbackId(null)
    }
  }

  useEffect(() => {
    if (method !== 'email') return
    let active = true
    fetch('/api/auth/recovery-code/status').then(response => response.ok ? response.json() : null)
      .then(payload => { if (active && payload) setRecoveryConfigured(Boolean(payload.configured)) })
      .catch(() => undefined)
    return () => { active = false }
  }, [method])

  async function changePassword(event: FormEvent) {
    event.preventDefault()
    setPasswordError('')
    setPasswordMessage('')
    if (newPassword !== passwordConfirmation) {
      setPasswordError('새 비밀번호가 서로 일치하지 않습니다.')
      return
    }
    setPasswordBusy(true)
    try {
      const response = await fetch('/api/auth/password/change', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      })
      const payload = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(typeof payload.detail === 'string' ? payload.detail : '비밀번호를 변경하지 못했습니다.')
      setCurrentPassword('')
      setNewPassword('')
      setPasswordConfirmation('')
      setPasswordMessage('비밀번호를 변경했습니다. 현재 로그인은 유지됩니다.')
    } catch (cause) {
      setPasswordError(cause instanceof TypeError ? '요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.' : cause instanceof Error ? cause.message : '비밀번호를 변경하지 못했습니다.')
    } finally {
      setPasswordBusy(false)
    }
  }

  async function createRecoveryCode() {
    if ((recoveryConfigured || recoveryCode) && !window.confirm('새 코드를 만들면 이전 복구 코드는 더 이상 사용할 수 없습니다. 새 코드를 발급할까요?')) return
    setRecoveryError('')
    setRecoveryMessage('')
    setRecoveryBusy(true)
    try {
      const response = await fetch('/api/auth/recovery-code', { method: 'POST' })
      const payload = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(typeof payload.detail === 'string' ? payload.detail : '복구 코드를 만들지 못했습니다.')
      setRecoveryCode(payload.recovery_code)
      setRecoveryConfigured(true)
      setRecoveryMessage(payload.message)
    } catch (cause) {
      setRecoveryError(cause instanceof TypeError ? '요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.' : cause instanceof Error ? cause.message : '복구 코드를 만들지 못했습니다.')
    } finally {
      setRecoveryBusy(false)
    }
  }

  async function copyRecoveryCode() {
    try {
      await navigator.clipboard.writeText(recoveryCode)
      setRecoveryMessage('복구 코드를 복사했습니다. 안전한 곳에 보관해 주세요.')
    } catch {
      setRecoveryError('복사할 수 없어요. 코드를 직접 선택해 복사해 주세요.')
    }
  }

  return <section className="secondary-page account-page">
    <button className="back-link" type="button" onClick={onBack}><ArrowLeft size={15}/> 문서 검색으로</button>
    <div className="secondary-page-heading"><div><span className="page-kicker">내 계정</span><h1>계정 관리</h1><p>문서담에 로그인한 계정과 자료 보관 방식을 확인합니다.</p></div></div>
    <div className="account-profile-card">
      <div className="account-profile-avatar">{name.slice(0, 1)}</div><div><span>문서담 계정</span><h2>{name}</h2><p>{email || '카카오 계정으로 로그인'}</p></div>
    </div>
    <div className="account-settings-list">
      <article><span className="account-setting-icon"><UserRound size={17}/></span><div><strong>로그인 방식</strong><small>{method === 'kakao' ? '카카오 계정으로 로그인' : '이메일과 비밀번호로 로그인'}</small></div><span className="account-setting-status">사용 중</span></article>
      <article><span className="account-setting-icon"><LockKeyhole size={17}/></span><div><strong>로그인 상태</strong><small>안전한 쿠키로 이 브라우저에서 로그인 상태를 유지합니다.</small></div><span className="account-setting-status">보호 중</span></article>
      <article><span className="account-setting-icon"><ShieldCheck size={17}/></span><div><strong>문서 접근</strong><small>게시 문서는 공개 범위에 맞는 직원이 함께 읽습니다. 개인 검색 기록과 저장한 근거는 이 브라우저에 보관하며, 원문은 외부 AI 서비스로 보내지 않습니다.</small></div><span className="account-setting-status">{sharedLibrary ? canManageDocuments ? '관리자' : '일반 사용자' : '자료실'}</span></article>
    </div>
    {method === 'email' && <section className="account-password-section">
      <button className="account-password-toggle" type="button" aria-expanded={passwordFormOpen} onClick={() => { setPasswordFormOpen(value => !value); setPasswordError(''); setPasswordMessage('') }}><span><LockKeyhole size={16}/> 비밀번호 변경</span><ChevronDown size={16}/></button>
      {passwordFormOpen && <form className="account-password-form" onSubmit={changePassword}>
        <label><span>현재 비밀번호</span><input type="password" autoComplete="current-password" value={currentPassword} onChange={event => setCurrentPassword(event.target.value)} required maxLength={128}/></label>
        <label><span>새 비밀번호</span><input type="password" autoComplete="new-password" value={newPassword} onChange={event => setNewPassword(event.target.value)} required minLength={8} maxLength={128} placeholder="8자 이상 입력해 주세요"/></label>
        <label><span>새 비밀번호 확인</span><input type="password" autoComplete="new-password" value={passwordConfirmation} onChange={event => setPasswordConfirmation(event.target.value)} required minLength={8} maxLength={128}/></label>
        {passwordError && <p className="auth-error" role="alert">{passwordError}</p>}
        {passwordMessage && <p className="auth-success" role="status"><Check size={14}/> {passwordMessage}</p>}
        <button className="button-primary" type="submit" disabled={passwordBusy}>{passwordBusy ? '변경 중…' : '비밀번호 저장'}</button>
      </form>}
    </section>}
    {method === 'email' && <section className="account-recovery-card">
      <div className="account-recovery-heading"><span><KeyRound size={16}/></span><div><strong>계정 복구 코드</strong><small>메일을 받을 수 없을 때 아이디 확인과 비밀번호 복구에 사용할 코드를 미리 저장해 두세요.</small></div></div>
      {recoveryCode ? <div className="account-recovery-code"><code>{recoveryCode}</code><div><button type="button" onClick={() => void copyRecoveryCode()} aria-label="복구 코드 복사"><Copy size={15}/> 복사</button><button type="button" disabled={recoveryBusy} onClick={() => void createRecoveryCode()}>{recoveryBusy ? '발급 중…' : '새 코드'}</button></div></div> : <button className="account-recovery-issue" type="button" disabled={recoveryBusy} onClick={() => void createRecoveryCode()}>{recoveryBusy ? '코드 만드는 중…' : recoveryConfigured ? '새 복구 코드 발급' : '복구 코드 만들기'}</button>}
      {recoveryMessage && <p className="recovery-code-message" role="status">{recoveryMessage}</p>}
      {recoveryError && <p className="auth-error" role="alert">{recoveryError}</p>}
      <div className="account-recovery-foot"><span>코드는 한 번만 표시됩니다. 비밀번호를 재설정하면 폐기되고, 다시 발급하면 이전 코드는 무효가 됩니다.</span><a href="/forgot-password">비밀번호 재설정</a></div>
    </section>}
    <section className="account-feedback-section" aria-labelledby="account-feedback-heading">
      <div className="account-feedback-heading"><MessageSquareText size={17}/><div><h2 id="account-feedback-heading">내 답변 평가</h2><p>답변에 남긴 최근 평가를 확인하고 삭제할 수 있어요.</p></div></div>
      {feedbackLoading ? <p className="account-feedback-note">평가 기록을 불러오는 중…</p>
        : feedbackItems.length === 0 ? <p className="account-feedback-note">아직 남긴 평가가 없어요.</p>
          : <ul className="account-feedback-list">{feedbackItems.map(item => <li key={item.id}>
            <div><strong>{item.question}</strong><span>{item.rating === 'helpful' ? '도움 됐어요' : issueLabels[item.issue ?? 'other']} · {new Date(item.created_at).toLocaleDateString('ko-KR')}</span></div>
            <button type="button" disabled={feedbackLoadingMore || deletingFeedbackId !== null} aria-label={`${item.question} 평가 기록 삭제`} onClick={() => void removeFeedback(item.id)}><Trash2 size={14}/> 삭제</button>
          </li>)}</ul>}
      {feedbackHasMore && <button className="account-feedback-more" type="button" disabled={feedbackLoadingMore || deletingFeedbackId !== null} onClick={() => void loadMoreFeedback()}>{feedbackLoadingMore ? '불러오는 중…' : '이전 평가 더 보기'}</button>}
      {feedbackError && <p className="auth-error" role="alert">{feedbackError}</p>}
      {feedbackError && feedbackItems.length === 0 && <button className="account-feedback-more" type="button" onClick={() => {
        setFeedbackError('')
        setFeedbackLoading(true)
        setFeedbackReloadVersion(version => version + 1)
      }}>다시 불러오기</button>}
    </section>
    <section className="account-local-section" aria-labelledby="account-local-heading">
      <div className="account-feedback-heading"><Bookmark size={17}/><div><h2 id="account-local-heading">이 브라우저의 개인 기록</h2><p>검색 기록과 저장한 근거는 다른 기기로 동기화되지 않으며, 로그아웃해도 이 브라우저에 남습니다.</p></div></div>
      <div className="account-local-links">
        <button type="button" onClick={onOpenActivity}><History size={16}/><span>검색 기록 <strong>{recentSearchCount}</strong></span><ArrowUpRight size={13}/></button>
        <button type="button" onClick={onOpenSaved}><Bookmark size={16}/><span>저장한 근거 <strong>{savedEvidenceCount}</strong></span><ArrowUpRight size={13}/></button>
        <button type="button" onClick={onOpenFavorites}><Star size={16}/><span>즐겨찾기 <strong>{favoriteCount}</strong></span><ArrowUpRight size={13}/></button>
      </div>
    </section>
    {logoutError && <p className="auth-error" role="alert">{logoutError}</p>}
    <button className="account-logout" type="button" disabled={logoutBusy} onClick={() => void handleLogout()}><LogOut size={15}/> {logoutBusy ? '로그아웃 중…' : '로그아웃'}</button>
  </section>
}
