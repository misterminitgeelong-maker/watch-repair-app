import { useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { getApiErrorMessage, importShopStaffPhones, type ShopStaffImportResult } from '@/lib/api'
import { Button, Modal } from '@/components/ui'

/** Bulk-load shop staff mobiles from a CSV (shop_number, name, mobile; one row per person). */
export function MinitStaffImport() {
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [open, setOpen] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<ShopStaffImportResult | null>(null)
  const [error, setError] = useState('')

  const mut = useMutation({
    mutationFn: () => {
      if (!file) throw new Error('Choose a file first')
      return importShopStaffPhones(file).then((r) => r.data)
    },
    onSuccess: (data) => {
      setResult(data)
      setError('')
      void qc.invalidateQueries({ queryKey: ['shop-staff-phones'] })
    },
    onError: (err) => {
      setResult(null)
      setError(getApiErrorMessage(err, 'Import failed.'))
    },
  })

  function close() {
    setOpen(false)
    setFile(null)
    setResult(null)
    setError('')
  }

  return (
    <>
      <Button variant="secondary" onClick={() => setOpen(true)}>Import staff mobiles</Button>
      {open && (
        <Modal title="Import shop staff mobiles" onClose={close}>
          <p className="text-sm mb-3" style={{ color: 'var(--ms-text-muted)' }}>
            Upload a CSV with the columns <strong>shop_number, name, mobile</strong>, one row per person (up to six
            per shop). Numbers already registered are skipped.
          </p>
          <input
            ref={fileRef}
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null)
              setResult(null)
            }}
          />
          {error && <p className="text-sm mt-3" style={{ color: 'var(--ms-error)' }}>{error}</p>}
          {result && (
            <div className="text-sm mt-3">
              <p>
                {result.added} added, {result.skipped} skipped.
              </p>
              {result.errors.length > 0 && (
                <ul className="mt-2 max-h-40 overflow-y-auto text-xs list-disc pl-5" style={{ color: 'var(--ms-text-muted)' }}>
                  {result.errors.map((m) => (
                    <li key={m}>{m}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="secondary" onClick={close}>Close</Button>
            <Button onClick={() => mut.mutate()} disabled={!file || mut.isPending}>
              {mut.isPending ? 'Importing…' : 'Import'}
            </Button>
          </div>
        </Modal>
      )}
    </>
  )
}
