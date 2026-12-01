import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { decideShopJoinRequest, getApiErrorMessage, getShopJoinRequest } from '@/lib/api'
import { Button, Card, Spinner } from '@/components/ui'

/** One tap for a registered colleague to let a new number sign in to their shop. */
export default function ShopStaffApprovePage() {
  const { token = '' } = useParams<{ token: string }>()
  const [error, setError] = useState('')
  const [done, setDone] = useState<string | null>(null)
  const { data, isLoading, isError } = useQuery({
    queryKey: ['shop-join-request', token],
    queryFn: () => getShopJoinRequest(token).then((r) => r.data),
    retry: false,
  })
  const decide = useMutation({
    mutationFn: (d: 'approve' | 'deny') => decideShopJoinRequest(token, d).then((r) => r.data),
    onSuccess: (r) => setDone(r.status),
    onError: (err) => setError(getApiErrorMessage(err, 'Could not save your answer.')),
  })
  const status = done ?? data?.status
  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-10" style={{ backgroundColor: 'var(--ms-bg, #F7F4EF)' }}>
      <div className="w-full max-w-md">
        <img src="/mainspring-logo.svg" alt="Mainspring" className="w-40 mx-auto mb-6" />
        <Card className="p-8">
          {isLoading && <Spinner />}
          {isError && <p className="text-sm">This link isn’t valid. Ask the person to request again.</p>}
          {data && status === 'pending' && (
            <>
              <h1 className="text-xl font-bold mb-2" style={{ color: 'var(--ms-text)' }}>Let {data.full_name} sign in?</h1>
              <p className="text-sm mb-6" style={{ color: 'var(--ms-text-muted)' }}>
                {data.full_name} ({data.mobile}) wants to sign in to {data.shop_name}. They’ll be able to book jobs and
                see your bookings. Only approve someone you know.
              </p>
              {error && <p className="text-sm mb-3" role="alert" style={{ color: 'var(--ms-error)' }}>{error}</p>}
              <div className="flex gap-3">
                <Button className="flex-1" disabled={decide.isPending} onClick={() => decide.mutate('approve')}>Approve</Button>
                <Button variant="secondary" className="flex-1" disabled={decide.isPending} onClick={() => decide.mutate('deny')}>Don’t allow</Button>
              </div>
            </>
          )}
          {data && status && status !== 'pending' && (
            <p className="text-sm" style={{ color: 'var(--ms-text)' }}>
              {status === 'approved' ? `${data.full_name} can now sign in.` : status === 'denied' ? `${data.full_name} was not added.` : 'This request has expired.'}
            </p>
          )}
        </Card>
      </div>
    </div>
  )
}
