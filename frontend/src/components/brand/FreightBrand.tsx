import './freight-brand.css'

export function FreightBrandMark() {
  return (
    <svg className="freight-brand-mark" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
      <g className="freight-brand-bob">
        <path d="M12 11a4 4 0 0 1 4-4h16a4 4 0 0 1 4 4v5H12z" fill="#e4a62c" />
        <circle className="freight-brand-stud" cx="18" cy="9" r="3.4" fill="#f4c45a" />
        <circle className="freight-brand-stud freight-brand-stud-late" cx="30" cy="9" r="3.4" fill="#f4c45a" />
        <rect x="5" y="15" width="38" height="29" rx="7" fill="#20a0a5" />
        <path d="M9 21v17M13 20v20M35 20v20M39 21v17" stroke="#d8ffff" strokeOpacity=".22" strokeWidth="1.5" />
        <path d="M5 23h38M5 36h38" stroke="#076a74" strokeOpacity=".28" strokeWidth="1.4" />
        <g className="freight-brand-eyes">
          <ellipse cx="20" cy="29" rx="2.1" ry="2.7" fill="#fff" />
          <ellipse cx="29" cy="29" rx="2.1" ry="2.7" fill="#fff" />
          <circle cx="20.7" cy="29.7" r=".9" fill="#102d43" />
          <circle cx="29.7" cy="29.7" r=".9" fill="#102d43" />
        </g>
        <circle cx="15.5" cy="33.5" r="1.3" fill="#f4c45a" opacity=".9" />
        <circle cx="33" cy="33.5" r="1.3" fill="#f4c45a" opacity=".9" />
        <path d="M20 35.5c1.1 1.5 2.4 2.2 4.1 2.2 1.6 0 2.9-.7 4-2.2" fill="none" stroke="#102d43" strokeLinecap="round" strokeWidth="1.8" />
      </g>
    </svg>
  )
}

export function FreightRouteIllustration({ className = '' }: { className?: string }) {
  return (
    <svg className={`freight-route-illustration ${className}`} viewBox="0 0 520 190" fill="none" aria-hidden="true" focusable="false">
      <path className="freight-route-line" d="M28 57c50 0 56-33 102-33s53 33 99 33 56-31 103-31 62 24 102 24 43-16 63-16" />
      <circle className="freight-route-node freight-route-node-one" cx="130" cy="24" r="4" />
      <circle className="freight-route-node freight-route-node-two" cx="229" cy="57" r="4" />
      <circle className="freight-route-node freight-route-node-three" cx="332" cy="26" r="4" />
      <circle className="freight-route-node freight-route-node-four" cx="434" cy="50" r="4" />

      <g className="freight-ship-float">
        <g className="freight-cargo-block freight-cargo-block-one">
          <rect x="139" y="75" width="72" height="48" rx="5" fill="#e4a62c" />
          <path d="M151 83v32m12-32v32m12-32v32m12-32v32m12-32v32" stroke="#fff7db" strokeOpacity=".45" strokeWidth="2" />
          <circle cx="157" cy="75" r="3" fill="#f4c45a" /><circle cx="193" cy="75" r="3" fill="#f4c45a" />
        </g>
        <g className="freight-cargo-block freight-cargo-block-two">
          <rect x="216" y="75" width="72" height="48" rx="5" fill="#20a0a5" />
          <path d="M228 83v32m12-32v32m12-32v32m12-32v32m12-32v32" stroke="#e6ffff" strokeOpacity=".42" strokeWidth="2" />
          <circle cx="234" cy="75" r="3" fill="#66c4c4" /><circle cx="270" cy="75" r="3" fill="#66c4c4" />
        </g>
        <g className="freight-cargo-block freight-cargo-block-three">
          <rect x="293" y="75" width="72" height="48" rx="5" fill="#66c4c4" />
          <path d="M305 83v32m12-32v32m12-32v32m12-32v32m12-32v32" stroke="#efffff" strokeOpacity=".6" strokeWidth="2" />
          <circle cx="311" cy="75" r="3" fill="#a8e8df" /><circle cx="347" cy="75" r="3" fill="#a8e8df" />
        </g>
        <g className="freight-cargo-block freight-cargo-block-top">
          <rect x="216" y="25" width="72" height="43" rx="5" fill="#3b5b6d" />
          <path d="M228 33v27m12-27v27m12-27v27m12-27v27m12-27v27" stroke="#e7f2f1" strokeOpacity=".42" strokeWidth="2" />
          <circle cx="234" cy="25" r="3" fill="#7595a2" /><circle cx="270" cy="25" r="3" fill="#7595a2" />
        </g>
        <path d="M92 128h332l-23 34c-6 9-16 14-27 14H151c-20 0-38-11-48-28l-11-20z" fill="#102d43" />
        <path d="M101 139h315" stroke="#66c4c4" strokeWidth="4" />
        <path d="M114 156c10 4 20 4 30 0m28 0c10 4 20 4 30 0m28 0c10 4 20 4 30 0" stroke="#e7b64d" strokeLinecap="round" strokeWidth="2" opacity=".8" />
        <circle cx="374" cy="146" r="3" fill="#f4c45a" />
        <circle cx="389" cy="146" r="3" fill="#f4c45a" />
        <path d="M375 156c3 4 7 6 12 6s9-2 12-6" stroke="#e6f7f3" strokeLinecap="round" strokeWidth="2" />
      </g>

      <path className="freight-wave freight-wave-one" d="M24 173c20-8 40-8 60 0s40 8 60 0 40-8 60 0 40 8 60 0 40-8 60 0 40 8 60 0 40-8 60 0 40 8 60 0" />
      <path className="freight-wave freight-wave-two" d="M56 184c18-6 36-6 54 0s36 6 54 0 36-6 54 0 36 6 54 0 36-6 54 0 36 6 54 0 36-6 54 0" />
      <g className="freight-sparkle freight-sparkle-one"><path d="M80 75v12m-6-6h12" /></g>
      <g className="freight-sparkle freight-sparkle-two"><path d="M451 91v9m-4.5-4.5h9" /></g>
    </svg>
  )
}
