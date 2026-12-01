import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Printer, Trash2 } from 'lucide-react'
import {
  addShopStaffPhone,
  getApiErrorMessage,
  decideShopStaffJoinRequestHq,
  listShopStaffJoinRequests,
  listShopStaffPhones,
  removeShopStaffPhone,
  type ParentAccountSite,
} from '@/lib/api'
import { Button, Input } from '@/components/ui'

/** Support office: the mobiles (one to three) that can sign in to a shop, plus its till sheet. */
export function ShopStaffPhones({ site }: { site: ParentAccountSite }) {
  const qc = useQueryClient()
  const key = ['shop-staff-phones', site.tenant_id]
  const [name, setName] = useState('')
  const [mobile, setMobile] = useState('')
  const [error, setError] = useState('')

  const { data: phones = [], isLoading } = useQuery({
    queryKey: key,
    queryFn: () => listShopStaffPhones(site.tenant_id).then((r) => r.data),
  })

  const { data: requests = [] } = useQuery({
    queryKey: ['shop-staff-join-requests', site.tenant_id],
    queryFn: () => listShopStaffJoinRequests(site.tenant_id).then((r) => r.data),
  })
  const decide = useMutation({
    mutationFn: (v: { id: string; d: 'approve' | 'deny' }) => decideShopStaffJoinRequestHq(site.tenant_id, v.id, v.d),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: key })
      void qc.invalidateQueries({ queryKey: ['shop-staff-join-requests', site.tenant_id] })
    },
    onError: (err) => setError(getApiErrorMessage(err, 'Could not save that decision.')),
  })
  const add = useMutation({
    mutationFn: () => addShopStaffPhone(site.tenant_id, { full_name: name.trim(), mobile: mobile.trim() }),
    onSuccess: () => {
      setName('')
      setMobile('')
      setError('')
      void qc.invalidateQueries({ queryKey: key })
    },
    onError: (err) => setError(getApiErrorMessage(err, 'Could not add that number.')),
  })
  const remove = useMutation({
    mutationFn: (id: string) => removeShopStaffPhone(site.tenant_id, id),
    onSuccess: () => void qc.invalidateQueries({ queryKey: key }),
    onError: (err) => setError(getApiErrorMessage(err, 'Could not remove that number.')),
  })

  const sheetHref = site.shop_number
    ? `/print/shop-login/${encodeURIComponent(site.shop_number)}?name=${encodeURIComponent(site.tenant_name)}`
    : null

  return (
    <div className="w-full mt-2 pt-2 space-y-2" style={{ borderTop: '1px solid var(--ms-border)' }}>
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-semibold" style={{ color: 'var(--ms-text-muted)' }}>
          Staff mobiles ({phones.length} of 6)
        </p>
        {sheetHref ? (
          <a href={sheetHref} target="_blank" rel="noreferrer" className="text-xs inline-flex items-center gap-1 underline" style={{ color: 'var(--ms-accent)' }}>
            <Printer size={12} /> Print till cards
          </a>
        ) : (
          <span className="text-xs" style={{ color: 'var(--ms-text-muted)' }}>No shop number, so no till cards</span>
        )}
      </div>
      {isLoading ? null : phones.length === 0 ? (
        <p className="text-xs" style={{ color: 'var(--ms-text-muted)' }}>No one can sign in by mobile yet.</p>
      ) : (
        <ul className="space-y-1">
          {phones.map((p) => (
            <li key={p.id} className="flex items-center justify-between gap-2 text-sm">
              <span style={{ color: 'var(--ms-text)' }}>
                {p.full_name} · {p.mobile}
              </span>
              <button
                type="button"
                aria-label={`Remove ${p.full_name}`}
                className="p-1"
                style={{ color: 'var(--ms-text-muted)' }}
                disabled={remove.isPending}
                onClick={() => {
                  if (window.confirm(`Remove ${p.full_name}? They will be signed out.`)) remove.mutate(p.id)
                }}
              >
                <Trash2 size={14} />
              </button>
            </li>
          ))}
        </ul>
      )}
      {requests.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs font-semibold" style={{ color: 'var(--ms-text-muted)' }}>Asking to join</p>
          {requests.map((r) => (
            <div key={r.id} className="flex items-center justify-between gap-2 text-sm">
              <span style={{ color: 'var(--ms-text)' }}>{r.full_name} · {r.mobile}</span>
              <span className="flex gap-2">
                <Button variant="secondary" disabled={decide.isPending} onClick={() => decide.mutate({ id: r.id, d: 'approve' })}>Approve</Button>
                <Button variant="secondary" disabled={decide.isPending} onClick={() => decide.mutate({ id: r.id, d: 'deny' })}>Deny</Button>
              </span>
            </div>
          ))}
        </div>
      )}
      {phones.length < 6 && (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            if (name.trim() && mobile.trim()) add.mutate()
          }}
        >
          <Input label="Name" value={name} onChange={(e) => setName(e.target.value)} className="w-36" />
          <Input label="Mobile" type="tel" value={mobile} onChange={(e) => setMobile(e.target.value)} className="w-40" />
          <Button type="submit" variant="secondary" disabled={add.isPending || !name.trim() || !mobile.trim()}>
            Add
          </Button>
        </form>
      )}
      {error && <p className="text-xs" style={{ color: 'var(--ms-error)' }}>{error}</p>}
    </div>
  )
}
