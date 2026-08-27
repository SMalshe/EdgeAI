/**
 * The OnPrem AI mark.
 *
 * An enclosure with a way in and something running inside it: the rounded
 * square is the premises, the break at the foot is the door, the dot is the
 * model. The gap is what stops it reading as a record button — a closed ring
 * around a dot is a glyph everyone already owns.
 *
 * Drawn in `currentColor` rather than a fixed value, because the site inverts
 * and the same mark has to hold on white and on black without a second asset.
 * Geometry is tuned at 16px first: a 3-unit stroke on a 24-unit box stays
 * visible in a browser tab, and the doorway stays open at that size.
 */
export function Mark({ size = 20 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      focusable="false"
    >
      <path
        d="M9.4 21.4H9a6 6 0 0 1-6-6V9a6 6 0 0 1 6-6h6a6 6 0 0 1 6 6v6.4a6 6 0 0 1-6 6h-.4"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <circle cx="12" cy="12" r="3.4" fill="currentColor" />
    </svg>
  );
}

export function Wordmark({ size = 20 }: { size?: number }) {
  return (
    <>
      <Mark size={size} />
      <span>
        OnPrem<span className="brandThin">AI</span>
      </span>
    </>
  );
}
