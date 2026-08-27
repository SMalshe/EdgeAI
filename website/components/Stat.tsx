/**
 * The one statistic on the site, drawn as a comparison rather than asserted in
 * a sentence. One bar carries the accent and the other is deliberately grey:
 * the point is the gap, not two competing colours.
 */
export function Bars({
  bars,
}: {
  bars: { name: string; detail: string; value: number; emphasis: boolean }[];
}) {
  return (
    <div className="bars">
      {bars.map((bar) => (
        <div key={bar.name}>
          <div className="barName">
            <span>
              {bar.name} <small>{bar.detail}</small>
            </span>
            <span className="barVal">{bar.value}%</span>
          </div>
          <div className="track">
            <div
              className={bar.emphasis ? "fill fill--accent" : "fill"}
              style={{ width: `${bar.value}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
