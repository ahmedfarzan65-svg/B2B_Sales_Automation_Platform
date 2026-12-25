export function Brand({ markOnly = false }: { markOnly?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2 font-serif text-lg font-semibold">
      <svg width="22" height="16" viewBox="0 0 22 16" aria-hidden>
        <path d="M0 0h8l5 8-5 8H0l5-8z" fill="currentColor" />
        <path d="M11 0h5l6 8-6 8h-5l5-8z" fill="var(--color-data-categorical-blue)" />
      </svg>
      {!markOnly && "ProspectFlow"}
    </span>
  );
}
