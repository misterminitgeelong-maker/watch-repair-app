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
            style={{
              width: '90mm',
              height: '55mm',
              boxSizing: 'border-box',
              position: 'relative',
              overflow: 'hidden',
              display: 'flex',
              alignItems: 'center',
              gap: '4.5mm',
              padding: '0 5mm',
              background: '#0C0B0A',
              color: '#fff',
              outline: '0.2mm dashed #999',
              fontFamily: 'Arial, Helvetica, sans-serif',
              WebkitPrintColorAdjust: 'exact',
              printColorAdjust: 'exact',
            }}
          >
            <div style={{ position: 'absolute', left: 0, top: 0, right: 0, height: '1.2mm', background: '#D2361B' }} />
            <div style={{ position: 'absolute', left: 0, bottom: 0, right: 0, height: '0.4mm', background: '#C9A24B' }} />
            <div style={{ background: '#fff', borderRadius: '3mm', padding: '2mm', flexShrink: 0, lineHeight: 0 }}>
              {qr ? (
                <img src={qr} alt={`QR code to sign in as shop ${shopNumber}`} style={{ width: '31mm', height: '31mm' }} />
              ) : (
                <div style={{ width: '31mm', height: '31mm' }} />
              )}
            </div>
            <div style={{ minWidth: 0 }}>
              <p style={{ fontSize: '6.5pt', letterSpacing: '0.18em', textTransform: 'uppercase', color: '#C9A24B', margin: 0 }}>
                Scan to book
              </p>
              <p style={{ fontSize: '12.5pt', fontWeight: 700, lineHeight: 1.1, margin: '1mm 0 1.6mm' }}>
                Mobile locksmith bookings
              </p>
              <p style={{ fontSize: '8pt', margin: '0 0 2.2mm', color: '#E9E4DA' }}>
                {shopName ? `${shopName} · ` : ''}Shop #{shopNumber}
              </p>
              <ol style={{ listStyle: 'none', margin: 0, padding: 0, fontSize: '7pt', lineHeight: 1.45, color: '#CFC9BD' }}>
                <li>① Scan with your camera</li>
                <li>② Enter your mobile number</li>
                <li>③ Enter the 6-digit text code</li>
              </ol>
              <p style={{ fontSize: '6pt', margin: '2.2mm 0 0', color: '#8C877C', letterSpacing: '0.05em' }}>
                mainspring.au
              </p>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
