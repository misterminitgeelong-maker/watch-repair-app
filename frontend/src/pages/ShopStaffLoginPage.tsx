import { useState } from 'react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Smartphone } from 'lucide-react'
import {
  getApiErrorMessage,
  getShopLoginInfo,
  requestShopLoginCode,
  requestToJoinShop,
  verifyShopLoginCode,
} from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { markJustLoggedIn } from '@/lib/postLoginGate'
import { Button, Card, Input, Spinner } from '@/components/ui'

/**
 * Shop staff sign-in: the till QR opens /shop-login/<shop number>. The person
 * types their mobile, gets a 6-digit code by SMS and is signed in for 30 days.
 * The shop number alone never opens an account.
 */
export default function ShopStaffLoginPage() {
  const { shopNumber: shopFromUrl } = useParams<{ shopNumber?: string }>()
  const navigate = useNavigate()
  const { token, sessionReady, login: setSession } = useAuth()

  const [typedShop, setTypedShop] = useState('')
  const shopNumber = (shopFromUrl ?? typedShop).trim()
  const [mobile, setMobile] = useState('')
  const [code, setCode] = useState('')
  const [codeSent, setCodeSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [joining, setJoining] = useState(false)
  const [joinName, setJoinName] = useState('')
  const [joinSent, setJoinSent] = useState(false)

  const info = useQuery({
    queryKey: ['shop-login-info', shopFromUrl],
    queryFn: () => getShopLoginInfo(shopFromUrl!).then((r) => r.data),
    enabled: !!shopFromUrl,
    retry: false,
  })

  if (token && sessionReady) return <Navigate to="/shop-mobile-bookings" replace />

  async function sendCode(e?: React.FormEvent) {
    e?.preventDefault()
    setError('')
    if (!shopNumber) return setError('Enter your shop number.')
    if (mobile.replace(/\D/g, '').length < 8) return setError('Enter your mobile number.')
    setBusy(true)
    try {
      await requestShopLoginCode(shopNumber, mobile)
      setCodeSent(true)
      setCode('')
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not send a code. Please try again.'))
    } finally {
      setBusy(false)
    }
  }

  async function sendJoin(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    if (!joinName.trim()) return setError('Enter your name so your colleagues know who it is.')
    setBusy(true)
    try {
      await requestToJoinShop(shopNumber, mobile, joinName.trim())
      setJoinSent(true)
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not send the request. Please try again.'))
    } finally {
      setBusy(false)
    }
  }

  async function checkCode(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    if (code.trim().length < 6) return setError('Enter the 6-digit code from the text.')
    setBusy(true)
    try {
      const { data } = await verifyShopLoginCode(shopNumber, mobile, code.trim())
      setSession(data.access_token, data.refresh_token, data.expires_in_seconds)
      markJustLoggedIn()
      navigate('/shop-mobile-bookings', { replace: true })
    } catch (err) {
      if (axios.isAxiosError(err) && (!err.response || err.response.status >= 500)) {
        setError('Server is temporarily unavailable. Please try again in a moment.')
      } else {
        setError(getApiErrorMessage(err, 'That code isn’t right. Check the text and try again.'))
      }
    } finally {
      setBusy(false)
    }
  }

  const shopName = info.data?.shop_name
  // A shop with no registered mobiles yet still gets the form (the code is only
  // ever sent to a registered number), so the page never says whether a shop exists.
  const badLink = false

  return (
    <div
      className="min-h-screen flex items-center justify-center px-4 py-10"
      style={{ backgroundColor: 'var(--ms-bg, #F7F4EF)' }}
    >
      <div className="w-full max-w-md">
        <img src="/mainspring-logo.svg" alt="Mainspring" className="w-40 mx-auto mb-4" />
        <div className="flex items-center gap-2 justify-center mb-6" style={{ color: 'var(--ms-text-muted)' }}>
          <Smartphone size={18} />
          <span className="text-sm font-medium">Shop sign in</span>
        </div>

        {shopFromUrl && info.isLoading && !info.isError && (
          <Card className="p-8">
            <Spinner />
          </Card>
        )}

        {badLink && (
          <Card className="p-8 text-center">
            <h1 className="text-lg font-semibold mb-2" style={{ color: 'var(--ms-text)' }}>
              We can’t find that shop
            </h1>
            <p className="text-sm" style={{ color: 'var(--ms-text-muted)' }}>
              Check the number on the sheet by your till. If it still doesn’t work, ask the Support office to add your
              mobile number.
            </p>
          </Card>
        )}

        {!badLink && !(shopFromUrl && info.isLoading && !info.isError) && (
          <Card className="p-8">
            <h1 className="text-xl font-bold mb-1" style={{ color: 'var(--ms-text)' }}>
              {shopName ? `Sign in to ${shopName}` : 'Sign in'}
            </h1>
            {shopFromUrl && (
              <p className="text-sm mb-5" style={{ color: 'var(--ms-text-muted)' }}>
                Shop #{shopFromUrl}
              </p>
            )}

            {joining ? (
              joinSent ? (
                <div className="mt-4 space-y-4">
                  <p className="text-sm" style={{ color: 'var(--ms-text)' }}>
                    Thanks. We’ve texted the people registered at this shop. Once one of them taps Approve, come back
                    here and tap “Text me a code”.
                  </p>
                  <Button className="w-full" onClick={() => { setJoining(false); setJoinSent(false); setCodeSent(false) }}>
                    Back to sign in
                  </Button>
                </div>
              ) : (
                <form onSubmit={sendJoin} className="space-y-4 mt-4">
                  <p className="text-sm" style={{ color: 'var(--ms-text-muted)' }}>
                    A colleague registered at this shop will get a text to approve <strong>{mobile}</strong>. Nothing
                    opens until they do.
                  </p>
                  <Input label="Your name" value={joinName} onChange={(e) => setJoinName(e.target.value)} autoComplete="name" required />
                  {error && <p className="text-sm" role="alert" style={{ color: 'var(--ms-error)' }}>{error}</p>}
                  <Button type="submit" className="w-full" disabled={busy}>{busy ? 'Sending…' : 'Ask to be added'}</Button>
                  <button type="button" className="text-sm underline" style={{ color: 'var(--ms-text-muted)' }} onClick={() => { setJoining(false); setError('') }}>
                    Cancel
                  </button>
                </form>
              )
            ) : !codeSent ? (
              <form onSubmit={sendCode} className="space-y-4 mt-4">
                {!shopFromUrl && (
                  <Input
                    label="Shop number"
                    value={typedShop}
                    onChange={(e) => setTypedShop(e.target.value)}
                    inputMode="numeric"
                    autoComplete="off"
                    required
                  />
                )}
                <Input
                  label="Your mobile number"
                  type="tel"
                  value={mobile}
                  onChange={(e) => setMobile(e.target.value)}
                  inputMode="tel"
                  autoComplete="tel"
                  placeholder="04xx xxx xxx"
                  required
                />
                <p className="text-sm" style={{ color: 'var(--ms-text-muted)' }}>
                  We’ll text you a 6-digit code. No password needed.
                </p>
                {error && <p className="text-sm" role="alert" style={{ color: 'var(--ms-error)' }}>{error}</p>}
                <Button type="submit" className="w-full" disabled={busy}>
                  {busy ? 'Sending…' : 'Text me a code'}
                </Button>
              </form>
            ) : (
              <form onSubmit={checkCode} className="space-y-4 mt-4">
                <p className="text-sm" style={{ color: 'var(--ms-text-muted)' }}>
                  If <strong>{mobile}</strong> is registered to this shop, a code is on its way. It can take a minute.
                </p>
                <Input
                  label="6-digit code"
                  value={code}
                  onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  autoFocus
                  required
                />
                {error && <p className="text-sm" role="alert" style={{ color: 'var(--ms-error)' }}>{error}</p>}
                <Button type="submit" className="w-full" disabled={busy}>
                  {busy ? 'Checking…' : 'Sign in'}
                </Button>
                <div className="flex justify-between text-sm">
                  <button type="button" className="underline" style={{ color: 'var(--ms-text-muted)' }} onClick={() => { setCodeSent(false); setError('') }}>
                    Use a different number
                  </button>
                  <button type="button" className="underline" style={{ color: 'var(--ms-text-muted)' }} disabled={busy} onClick={() => void sendCode()}>
                    Send a new code
                  </button>
                </div>
                <p className="text-xs" style={{ color: 'var(--ms-text-muted)' }}>
                  No text? Your number may not be registered at this shop yet.
                </p>
                <button type="button" className="text-sm font-semibold underline" style={{ color: 'var(--ms-accent)' }} onClick={() => { setJoining(true); setError('') }}>
                  Add my number to this shop
                </button>
              </form>
            )}
          </Card>
        )}
      </div>
    </div>
  )
}
