import { useEffect, useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import QRCode from 'qrcode'
import { Printer } from 'lucide-react'
import { Button } from '@/components/ui'

const CARDS_PER_PAGE = 10

/**
 * Business-card-sized till cards (90 x 55 mm), ten to an A4 page with cut lines.
 * The QR opens Mainspring's shop sign-in with the shop number filled in; each
 * person still needs a registered mobile, so a card left on the counter is safe.
 */
export default function PrintShopLoginSheetPage() {
  const { shopNumber = '' } = useParams<{ shopNumber: string }>()
  const [params] = useSearchParams()
  const shopName = params.get('name') ?? ''
  const [qr, setQr] = useState('')
  const url = `${window.location.origin}/shop-login/${encodeURIComponent(shopNumber)}`

  useEffect(() => {
    let cancelled = false
    QRCode.toDataURL(url, { width: 400, margin: 1, errorCorrectionLevel: 'M' }).then((d) => {
      if (!cancelled) setQr(d)
    })
    return () => {
      cancelled = true
    }
  }, [url])

  return (
    <div className="min-h-screen bg-white text-black">
      <style>{`@media print { @page { size: A4; margin: 10mm; } }`}</style>
      <div className="print:hidden p-4 flex items-center justify-between gap-3">
        <p className="text-sm text-gray-600">Business-card size, {CARDS_PER_PAGE} to a page. Print at 100% and cut along the lines.</p>
        <Button onClick={() => window.print()}>
          <Printer size={16} className="mr-2" /> Print
        </Button>
      </div>
      <div className="mx-auto grid grid-cols-2" style={{ width: '180mm' }}>
        {Array.from({ length: CARDS_PER_PAGE }).map((_, i) => (
          <div
            key={i}
            className="flex items-center gap-[3mm] overflow-hidden"
            style={{ width: '90mm', height: '55mm', padding: '4mm', border: '0.2mm dashed #999', boxSizing: 'border-box' }}
          >
            {qr ? (
              <img src={qr} alt={`QR code to sign in as shop ${shopNumber}`} style={{ width: '32mm', height: '32mm', flexShrink: 0 }} />
            ) : (
              <div style={{ width: '32mm', height: '32mm', flexShrink: 0 }} />
            )}
            <div style={{ fontSize: '8pt', lineHeight: 1.25 }}>
              <img src="/mainspring-logo.svg" alt="Mainspring" style={{ width: '24mm', marginBottom: '1.5mm' }} />
              <p style={{ fontSize: '10pt', fontWeight: 700 }}>Book a mobile locksmith</p>
              <p style={{ marginBottom: '1.5mm' }}>
                {shopName ? `${shopName} · ` : ''}Shop #{shopNumber}
              </p>
              <p>1. Scan with your phone camera</p>
              <p>2. Enter your mobile number</p>
              <p>3. Enter the 6-digit text code</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
