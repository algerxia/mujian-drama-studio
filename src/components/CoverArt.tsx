import { useId } from 'react'
import type { CoverTheme } from '../types'

interface CoverArtProps {
  theme: CoverTheme
  title?: string
  subtitle?: string
  eyebrow?: string
  variant?: 'poster' | 'backdrop' | 'thumb'
  className?: string
  showText?: boolean
  children?: React.ReactNode
}

const themeLabels: Record<CoverTheme, string> = {
  noir: 'NOIR / 1927',
  blossom: 'CITY / 32',
  lantern: 'DA LIANG',
  cyber: 'SIGNAL / 00:00',
  desert: 'AFTER HOURS',
  ink: 'REBIRTH',
}

export function CoverArt({
  theme,
  title,
  subtitle,
  eyebrow,
  variant = 'poster',
  className = '',
  showText = true,
  children,
}: CoverArtProps) {
  const rawId = useId().replace(/:/g, '')
  const id = `cover-${theme}-${rawId}`

  return (
    <div className={`cover-art cover-${theme} cover-${variant} ${className}`}>
      <svg
        className="cover-svg"
        viewBox="0 0 600 800"
        preserveAspectRatio="xMidYMid slice"
        role="img"
        aria-label={title ? `${title} 封面` : '短剧封面'}
      >
        <defs>
          <linearGradient id={`${id}-bg`} x1="0" y1="0" x2="1" y2="1">
            {theme === 'noir' && (
              <>
                <stop offset="0" stopColor="#0b1218" />
                <stop offset="0.55" stopColor="#223139" />
                <stop offset="1" stopColor="#0b0e11" />
              </>
            )}
            {theme === 'blossom' && (
              <>
                <stop offset="0" stopColor="#2c1b20" />
                <stop offset="0.5" stopColor="#6a3e3c" />
                <stop offset="1" stopColor="#26191c" />
              </>
            )}
            {theme === 'lantern' && (
              <>
                <stop offset="0" stopColor="#211410" />
                <stop offset="0.55" stopColor="#5a2a1b" />
                <stop offset="1" stopColor="#140f0d" />
              </>
            )}
            {theme === 'cyber' && (
              <>
                <stop offset="0" stopColor="#07121a" />
                <stop offset="0.6" stopColor="#12313b" />
                <stop offset="1" stopColor="#050b10" />
              </>
            )}
            {theme === 'desert' && (
              <>
                <stop offset="0" stopColor="#2b1e15" />
                <stop offset="0.6" stopColor="#82583a" />
                <stop offset="1" stopColor="#1f1711" />
              </>
            )}
            {theme === 'ink' && (
              <>
                <stop offset="0" stopColor="#151a17" />
                <stop offset="0.55" stopColor="#3a4439" />
                <stop offset="1" stopColor="#0d100e" />
              </>
            )}
          </linearGradient>
          <radialGradient id={`${id}-glow`} cx="50%" cy="50%" r="50%">
            <stop offset="0" stopColor="#f0c176" stopOpacity="0.7" />
            <stop offset="1" stopColor="#f0c176" stopOpacity="0" />
          </radialGradient>
          <filter id={`${id}-blur`}>
            <feGaussianBlur stdDeviation="18" />
          </filter>
          <filter id={`${id}-grain`}>
            <feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="3" stitchTiles="stitch" />
            <feColorMatrix type="saturate" values="0" />
            <feComponentTransfer>
              <feFuncA type="linear" slope="0.14" />
            </feComponentTransfer>
          </filter>
          <pattern id={`${id}-rain`} width="40" height="80" patternUnits="userSpaceOnUse">
            <line x1="8" y1="-10" x2="-8" y2="90" stroke="#cbd8da" strokeWidth="1" opacity="0.14" />
            <line x1="34" y1="-10" x2="18" y2="90" stroke="#cbd8da" strokeWidth="0.8" opacity="0.08" />
          </pattern>
          <pattern id={`${id}-grid`} width="46" height="46" patternUnits="userSpaceOnUse">
            <path d="M 46 0 L 0 0 0 46" fill="none" stroke="#77d2d7" strokeWidth="0.6" opacity="0.16" />
          </pattern>
        </defs>

        <rect width="600" height="800" fill={`url(#${id}-bg)`} />

        {theme === 'noir' && (
          <>
            <circle cx="430" cy="215" r="112" fill="#d8bf91" opacity="0.82" />
            <circle cx="430" cy="215" r="112" fill="none" stroke="#f2dcb4" strokeWidth="0.8" opacity="0.4" />
            <rect width="600" height="800" fill={`url(#${id}-rain)`} />
            <path d="M0 615 L70 585 L92 610 L150 570 L190 600 L235 550 L285 590 L340 562 L392 606 L452 572 L505 608 L552 580 L600 605 L600 800 L0 800 Z" fill="#080d11" opacity="0.86" />
            <path d="M0 675 L80 648 L140 673 L220 640 L300 678 L380 650 L460 680 L540 646 L600 670 L600 800 L0 800 Z" fill="#05090c" />
            <path d="M0 712 Q150 690 300 708 T600 700" fill="none" stroke="#c1a474" strokeWidth="1" opacity="0.35" />
            <g opacity="0.66">
              <rect x="90" y="610" width="4" height="130" fill="#9b8a6c" />
              <circle cx="92" cy="606" r="10" fill="#d6aa67" />
              <circle cx="92" cy="606" r="26" fill="#d6aa67" opacity="0.16" filter={`url(#${id}-blur)`} />
            </g>
            <path d="M466 420 L478 560 L500 588 L462 588 L440 560 Z" fill="#080b0e" opacity="0.75" />
            <ellipse cx="470" cy="405" rx="15" ry="18" fill="#080b0e" opacity="0.8" />
          </>
        )}

        {theme === 'blossom' && (
          <>
            <circle cx="190" cy="230" r="190" fill="#e2a28e" opacity="0.2" />
            <circle cx="490" cy="330" r="160" fill="#f0cbb6" opacity="0.12" />
            <circle cx="330" cy="350" r="230" fill="none" stroke="#f0c7b3" strokeWidth="0.9" opacity="0.22" />
            <circle cx="330" cy="350" r="290" fill="none" stroke="#f0c7b3" strokeWidth="0.5" opacity="0.12" />
            <g filter={`url(#${id}-blur)`} opacity="0.75">
              <ellipse cx="195" cy="520" rx="130" ry="80" fill="#d78676" opacity="0.26" />
              <ellipse cx="430" cy="585" rx="160" ry="90" fill="#e9b89f" opacity="0.18" />
            </g>
            <path d="M0 660 Q140 590 300 650 T600 610 L600 800 L0 800 Z" fill="#1d1316" opacity="0.7" />
            <g stroke="#f3d6c4" fill="none" opacity="0.4">
              <path d="M110 440 C170 380 250 440 300 390 C350 340 430 380 470 320" strokeWidth="1" />
              <circle cx="110" cy="440" r="3" fill="#f3d6c4" />
              <circle cx="470" cy="320" r="3" fill="#f3d6c4" />
            </g>
            <g opacity="0.9">
              <circle cx="338" cy="360" r="38" fill="#f3d9c7" opacity="0.18" />
              <path d="M302 690 L322 560 L352 560 L376 690 Z" fill="#160f11" opacity="0.85" />
              <circle cx="338" cy="534" r="22" fill="#160f11" opacity="0.9" />
              <path d="M372 690 L390 592 L414 592 L432 690 Z" fill="#160f11" opacity="0.7" />
              <circle cx="401" cy="568" r="18" fill="#160f11" opacity="0.75" />
            </g>
          </>
        )}

        {theme === 'lantern' && (
          <>
            <circle cx="150" cy="190" r="90" fill="#e39b4f" opacity="0.25" filter={`url(#${id}-blur)`} />
            <circle cx="445" cy="280" r="120" fill="#d9773e" opacity="0.2" filter={`url(#${id}-blur)`} />
            <g>
              <line x1="150" y1="80" x2="150" y2="155" stroke="#6b4930" strokeWidth="2" />
              <ellipse cx="150" cy="205" rx="50" ry="66" fill="#e8a04d" opacity="0.92" />
              <ellipse cx="150" cy="205" rx="50" ry="66" fill="none" stroke="#ffd58a" strokeWidth="1" opacity="0.6" />
              <path d="M130 155 Q150 185 170 155 M130 255 Q150 225 170 255" stroke="#8a4b27" strokeWidth="2" fill="none" opacity="0.6" />
              <line x1="150" y1="271" x2="150" y2="298" stroke="#bb7442" strokeWidth="2" />
              <line x1="445" y1="130" x2="445" y2="208" stroke="#6b4930" strokeWidth="2" />
              <ellipse cx="445" cy="263" rx="56" ry="74" fill="#d97b3f" opacity="0.8" />
              <ellipse cx="445" cy="263" rx="56" ry="74" fill="none" stroke="#ffca7e" strokeWidth="1" opacity="0.35" />
              <line x1="445" y1="337" x2="445" y2="366" stroke="#bb7442" strokeWidth="2" />
            </g>
            <path d="M0 590 L80 540 L140 575 L210 520 L280 565 L350 515 L420 560 L500 510 L560 555 L600 535 L600 800 L0 800 Z" fill="#160e0b" opacity="0.9" />
            <path d="M0 680 Q120 640 240 680 T480 665 T600 690 L600 800 L0 800 Z" fill="#0e0907" />
            <g stroke="#f3d6a4" fill="none" opacity="0.26">
              <path d="M240 500 C220 450 270 420 250 380" strokeWidth="2" />
              <path d="M260 505 C285 455 245 430 270 390" strokeWidth="1.2" />
            </g>
            <g fill="#f0c982" opacity="0.55">
              <circle cx="90" cy="420" r="2" />
              <circle cx="520" cy="390" r="2.5" />
              <circle cx="330" cy="250" r="1.8" />
              <circle cx="390" cy="470" r="2" />
            </g>
          </>
        )}

        {theme === 'cyber' && (
          <>
            <rect width="600" height="800" fill={`url(#${id}-grid)`} opacity="0.7" />
            <circle cx="310" cy="300" r="150" fill={`url(#${id}-glow)`} opacity="0.5" />
            <circle cx="310" cy="300" r="120" fill="none" stroke="#83dade" strokeWidth="1" opacity="0.55" />
            <circle cx="310" cy="300" r="78" fill="none" stroke="#83dade" strokeWidth="0.7" opacity="0.35" />
            <circle cx="310" cy="300" r="26" fill="#b8f2e9" opacity="0.8" />
            <path d="M0 560 L90 500 L150 545 L240 470 L320 535 L410 455 L500 525 L560 490 L600 520 L600 800 L0 800 Z" fill="#08141a" opacity="0.92" />
            <path d="M0 620 L80 590 L160 620 L240 585 L320 625 L410 590 L500 620 L600 585 L600 800 L0 800 Z" fill="#050d12" />
            <g stroke="#7fe2df" opacity="0.45">
              <line x1="0" y1="660" x2="600" y2="660" />
              <line x1="0" y1="700" x2="600" y2="700" />
              <line x1="0" y1="750" x2="600" y2="750" />
            </g>
            <g fill="#9be8e2" opacity="0.7">
              <rect x="80" y="610" width="4" height="4" />
              <rect x="210" y="585" width="3" height="3" />
              <rect x="460" y="600" width="4" height="4" />
            </g>
            <g opacity="0.65" stroke="#8ce4dd" fill="none">
              <path d="M40 120 L140 120 L140 90 L190 90" strokeWidth="0.8" />
              <path d="M410 80 L470 80 L470 140 L530 140" strokeWidth="0.8" />
              <path d="M510 430 L560 430 L560 390" strokeWidth="0.8" />
            </g>
          </>
        )}

        {theme === 'desert' && (
          <>
            <circle cx="310" cy="330" r="150" fill="#e8b476" opacity="0.82" />
            <circle cx="310" cy="330" r="190" fill="#e8b476" opacity="0.12" filter={`url(#${id}-blur)`} />
            <path d="M0 470 Q150 430 300 468 T600 450 L600 800 L0 800 Z" fill="#3e2a1d" opacity="0.7" />
            <path d="M0 560 Q150 510 300 555 T600 530 L600 800 L0 800 Z" fill="#241a13" />
            <path d="M0 680 Q200 640 400 685 T600 670 L600 800 L0 800 Z" fill="#130e0a" />
            <g fill="#120c08" opacity="0.9">
              <path d="M290 500 L306 500 L312 660 L284 660 Z" />
              <circle cx="298" cy="478" r="18" />
              <path d="M306 660 L338 662 L318 672 L288 670 Z" opacity="0.8" />
            </g>
            <path d="M0 360 Q120 340 220 372" stroke="#f4d6ac" strokeWidth="0.7" fill="none" opacity="0.2" />
            <g fill="#f8dfb8" opacity="0.45">
              <circle cx="110" cy="230" r="1.5" />
              <circle cx="490" cy="190" r="2" />
              <circle cx="430" cy="260" r="1.2" />
            </g>
          </>
        )}

        {theme === 'ink' && (
          <>
            <circle cx="300" cy="330" r="205" fill="none" stroke="#c7cdb8" strokeWidth="2" opacity="0.22" />
            <circle cx="300" cy="330" r="160" fill="none" stroke="#c7cdb8" strokeWidth="0.8" opacity="0.16" />
            <path d="M120 540 C210 430 180 310 300 250 C400 200 480 280 470 380 C460 500 340 560 260 530 C190 505 205 430 255 415 C305 400 350 445 340 490" stroke="#d4d8c7" strokeWidth="38" fill="none" opacity="0.12" strokeLinecap="round" />
            <path d="M0 620 Q120 560 250 620 T520 590 T600 610 L600 800 L0 800 Z" fill="#0b0e0c" opacity="0.85" />
            <path d="M0 700 Q160 650 330 700 T600 680 L600 800 L0 800 Z" fill="#070908" />
            <g fill="#b6bfa8" opacity="0.5">
              <path d="M120 520 L128 470 L136 520 Z" />
              <path d="M455 490 L463 440 L471 490 Z" />
            </g>
            <path d="M300 800 L300 640" stroke="#d9c8a4" strokeWidth="1" opacity="0.3" />
          </>
        )}

        <rect width="600" height="800" fill="#000" filter={`url(#${id}-grain)`} opacity="0.55" />
        <rect x="16" y="16" width="568" height="768" fill="none" stroke="#fff" strokeWidth="0.5" opacity="0.12" />
      </svg>

      <div className="cover-vignette" />
      <div className="cover-scanline" />

      {showText && (
        <div className="cover-copy">
          <span className="cover-eyebrow">{eyebrow ?? themeLabels[theme]}</span>
          {title ? <h3 className="cover-title">{title}</h3> : null}
          {subtitle ? <p className="cover-subtitle">{subtitle}</p> : null}
        </div>
      )}

      {children}
    </div>
  )
}
