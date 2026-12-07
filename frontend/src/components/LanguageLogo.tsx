interface LanguageLogoProps {
  languageId: string;
  size?: number;
}

export function LanguageLogo({ languageId, size = 24 }: LanguageLogoProps) {
  switch (languageId) {
    case "python":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <path
            fill="#3776AB"
            d="M15.88 3C11.45 3 11.73 4.92 11.73 4.92l.01 1.99h4.22v.6H10.1S7.2 7.18 7.2 11.73c0 4.55 2.53 4.39 2.53 4.39h1.51v-2.11s-.08-2.53 2.49-2.53h4.29s2.41.04 2.41-2.33V5.22S20.8 3 15.88 3Zm-2.38 1.29a.78.78 0 1 1 0 1.56.78.78 0 0 1 0-1.56Z"
          />
          <path
            fill="#FFD43B"
            d="M16.12 29c4.43 0 4.15-1.92 4.15-1.92l-.01-1.99h-4.22v-.6h5.86s2.9.33 2.9-4.22c0-4.55-2.53-4.39-2.53-4.39h-1.51v2.11s.08 2.53-2.49 2.53h-4.29s-2.41-.04-2.41 2.33v3.93S11.2 29 16.12 29Zm2.38-1.29a.78.78 0 1 1 0-1.56.78.78 0 0 1 0 1.56Z"
          />
        </svg>
      );

    case "cpp":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <polygon points="16,2 28,9 28,23 16,30 4,23 4,9" fill="#00599C" />
          <polygon points="16,2 28,9 16,16 4,9" fill="#004482" opacity="0.45" />
          <path
            d="M17.2 19.6a4.4 4.4 0 1 1 0-7.2l-1.9 1.5a2 2 0 1 0 0 4.2l1.9 1.5Z"
            fill="#FFFFFF"
          />
          <path
            d="M19.6 15h1.1v-1.1h.9V15h1.1v.9h-1.1V17h-.9v-1.1h-1.1V15Zm3.8 0h1.1v-1.1h.9V15h1.1v.9h-1.1V17h-.9v-1.1h-1.1V15Z"
            fill="#FFFFFF"
          />
        </svg>
      );

    case "c":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <polygon points="16,2 28,9 28,23 16,30 4,23 4,9" fill="#283593" />
          <polygon points="28,9 28,23 16,30 16,16" fill="#5C6BC0" opacity="0.5" />
          <path
            d="M21 20.6a6.2 6.2 0 1 1 0-9.2l-2.8 2.2a2.8 2.8 0 1 0 0 4.8l2.8 2.2Z"
            fill="#FFFFFF"
          />
        </svg>
      );

    case "java":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <path
            fill="#F89820"
            d="M16.5 4.2c1.9 2-1.7 3.7-1.1 5.6.4 1.1 1.7 1.7 1.3 3.2 1.6-1.4 1.6-3.1.5-4.4-.9-1.1.4-2.5-.7-4.4Zm3.3 2.5c1 1.5-1.1 2.7-.5 4.1.4.8 1.2 1.3.9 2.3 1.2-1 1.2-2.2.3-3.2-.7-.8.2-1.9-.7-3.2Z"
          />
          <path
            fill="#5382A1"
            d="M9.5 16.2h11.2v3.3a5.6 5.6 0 0 1-11.2 0v-3.3Zm11.2 1h1.6a2.1 2.1 0 0 1 0 4.2h-2.1"
          />
          <path
            fill="none"
            stroke="#5382A1"
            strokeWidth="1.9"
            strokeLinecap="round"
            d="M20.5 17h2a2 2 0 0 1 0 4h-2"
          />
          <path
            fill="#F89820"
            d="M7.5 25.4c2.8 1.4 12.2 1.4 15.2 0 .5-.2.2-.9-.4-.8-3.1.5-11.2.5-14.4 0-.6-.1-.9.6-.4.8Z"
          />
        </svg>
      );

    case "javascript":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <rect x="3" y="3" width="26" height="26" rx="5" fill="#F7DF1E" />
          <text
            x="16.5"
            y="23"
            textAnchor="middle"
            fontFamily="Inter, sans-serif"
            fontWeight="800"
            fontSize="13.5"
            fill="#111827"
          >
            JS
          </text>
        </svg>
      );

    case "typescript":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <rect x="3" y="3" width="26" height="26" rx="5" fill="#3178C6" />
          <text
            x="16.5"
            y="23"
            textAnchor="middle"
            fontFamily="Inter, sans-serif"
            fontWeight="800"
            fontSize="13.5"
            fill="#FFFFFF"
          >
            TS
          </text>
        </svg>
      );

    case "bash":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <rect
            x="3"
            y="4"
            width="26"
            height="24"
            rx="5"
            fill="#1E293B"
            stroke="#4ADE80"
            strokeWidth="1.6"
          />
          <path
            d="M8.5 12.5 13 16l-4.5 3.5"
            fill="none"
            stroke="#4ADE80"
            strokeWidth="2.3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <line
            x1="15.5"
            y1="20"
            x2="23"
            y2="20"
            stroke="#E2E8F0"
            strokeWidth="2.3"
            strokeLinecap="round"
          />
        </svg>
      );

    case "go":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <rect x="3" y="6" width="26" height="20" rx="10" fill="#00ADD8" />
          <text
            x="16"
            y="20"
            textAnchor="middle"
            fontFamily="Inter, sans-serif"
            fontWeight="800"
            fontSize="11.5"
            fill="#FFFFFF"
          >
            GO
          </text>
        </svg>
      );

    case "rust":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <circle
            cx="16"
            cy="16"
            r="11.5"
            fill="#1C1917"
            stroke="#F97316"
            strokeWidth="2.6"
            strokeDasharray="3.2 2.2"
          />
          <circle cx="16" cy="16" r="8.2" fill="#292524" />
          <text
            x="16"
            y="20.5"
            textAnchor="middle"
            fontFamily="Georgia, serif"
            fontWeight="800"
            fontSize="13.5"
            fill="#FDBA74"
          >
            R
          </text>
        </svg>
      );

    case "ruby":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <polygon
            points="9,6 23,6 28,12.5 16,27 4,12.5"
            fill="#E11D48"
            stroke="#FDA4AF"
            strokeWidth="1.2"
          />
          <polygon points="9,6 23,6 20,12.5 12,12.5" fill="#FB7185" opacity="0.6" />
          <polygon points="12,12.5 20,12.5 16,27" fill="#BE123C" opacity="0.7" />
        </svg>
      );

    case "php":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <ellipse cx="16" cy="16" rx="13.5" ry="9" fill="#777BB4" stroke="#C4B5FD" strokeWidth="1.2" />
          <text
            x="16"
            y="19.5"
            textAnchor="middle"
            fontFamily="Inter, sans-serif"
            fontStyle="italic"
            fontWeight="800"
            fontSize="10.2"
            fill="#FFFFFF"
          >
            php
          </text>
        </svg>
      );

    case "html":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <polygon points="5,4 27,4 25,25 16,28 7,25" fill="#E34F26" />
          <polygon points="16,6 25,6 23.4,23.6 16,25.8" fill="#EF652A" />
          <text
            x="16"
            y="20"
            textAnchor="middle"
            fontFamily="Inter, sans-serif"
            fontWeight="800"
            fontSize="10.5"
            fill="#FFFFFF"
          >
            &lt;/&gt;
          </text>
        </svg>
      );

    default:
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <rect x="4" y="4" width="24" height="24" rx="6" fill="#38BDF8" />
          <text
            x="16"
            y="20"
            textAnchor="middle"
            fontFamily="Inter, sans-serif"
            fontWeight="800"
            fontSize="11"
            fill="#0F172A"
          >
            {languageId.slice(0, 2).toUpperCase()}
          </text>
        </svg>
      );
  }
}
