interface BrandLogoProps {
  compact?: boolean;
  className?: string;
}

export function BrandLogo({ compact = false, className = "" }: BrandLogoProps) {
  return (
    <span className={`inline-flex items-center gap-2.5 select-none ${className}`}>
      <svg
        width="32"
        height="32"
        viewBox="0 0 32 32"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0"
      >
        <rect
          x="1"
          y="1"
          width="30"
          height="30"
          rx="9"
          fill="#FFFFFF"
          stroke="#DCE4E0"
          strokeWidth="1.5"
        />
        <path
          d="M16.2 6.5C21.6 6.8 25.2 10.6 25.2 16C25.2 21.1 21.1 25.2 16 25.2C10.9 25.2 6.8 21.1 6.8 16C6.8 12.1 9.2 8.7 12.8 7.3"
          stroke="#1F5E43"
          strokeWidth="2"
          strokeLinecap="round"
        />
        <path
          d="M8.5 17.5H12.2L14.3 12.4L17.4 20.1L19.6 15.2H23.2"
          stroke="#008F4C"
          strokeWidth="2.1"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="21.5" cy="9.5" r="2.2" fill="#E5B82E" />
      </svg>

      {!compact && (
        <span className="flex flex-col leading-none">
          <span className="text-[17px] font-bold tracking-[-0.03em] text-ink">
            Energi<span className="text-epm-primary">Q</span>
          </span>
          <span className="text-[10.5px] font-medium text-ink-muted mt-0.5">
            Del Medidor a la Acción
          </span>
        </span>
      )}
    </span>
  );
}
