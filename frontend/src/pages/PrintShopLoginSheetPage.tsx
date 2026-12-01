import { useEffect, useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import QRCode from 'qrcode'
import { Printer } from 'lucide-react'
import { Button } from '@/components/ui'

/**
 * The A4 sheet that goes by the till. The QR opens Mainspring's shop sign-in with
 * the shop number filled in; each person still needs a registered mobile, so the
 * sheet is safe to leave on the counter.
 */
export default function PrintShopLoginSheetPage() {
  const { shopNumber = '' } = useParams<{ shopNumber: string }>()
  const [params] = useSearchParams()
  const shopName = params.get('name') ?? ''
  const [qr, setQr] = useState('')
  const url = `${window.location.origin}/shop-login/${encodeURIComponent(shopNumber)}`

  useEffect(() => {
    let cancelled = false
    QRCode.toDataURL(url, { width: 900, margin: 1, errorCorrectionLevel: 'M' }).then((d) => {
      if (!cancelled) setQr(d)
    })
    return () => {
      cancelled = true
    }
  }, [url])

  return (
    <div className="min-h-screen bg-white text-black">
      <div className="print:hidden p-4 flex justify-end">
        <Button onClick={() => window.print()}>
          <Printer size={16} className="mr-2" /> Print
        </Button>
      </div>
      <div className="mx-auto max-w-[190mm] px-8 py-10 text-center">
        <img src="/mainspring-logo.svg" alt="Mainspring" className="mx-auto w-48 mb-6" />
        <h1 className="text-4xl font-bold mb-2">Book a mobile locksmith</h1>
        <p className="text-xl mb-8">
          {shopName ? `${shopName} · ` : ''}Shop #{shopNumber}
        </p>
        {qr ? (
          <img src={qr} alt={`QR code to sign in as shop ${shopNumber}`} className="mx-auto w-[110mm] h-[110mm]" />
        ) : (
          <div className="mx-auto w-[110mm] h-[110mm]" />
        )}
        <ol className="text-left text-2xl mt-10 mx-auto max-w-[140mm] space-y-4 list-decimal pl-8">
          <li>Scan this code with your phone camera.</li>
          <li>Type your mobile number.</li>
          <li>Type the 6-digit code we text you.</li>
        </ol>
        <p className="mt-10 text-lg">
          Your mobile number must be registered for this shop. If the text doesn’t arrive, ask the Support office.
        </p>
      </div>
    </div>
  )
}
