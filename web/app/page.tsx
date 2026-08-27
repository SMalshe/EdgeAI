import Link from "next/link";
import { Band } from "@/components/Chrome";
import { Bars } from "@/components/Stat";
import { home } from "@/content/site";

/**
 * The home page is three claims and a proof.
 *
 * Each claim gets a full-bleed panel of its own, alternating black and white,
 * because "free", "unlimited" and "private" are the entire pitch and a grid of
 * three cards would rank them as features. The one statistic comes after them:
 * the claims are why you would want this, the number is why it works.
 */
export default function Home() {
  return (
    <>
      <section className="hero">
        <div className="wrap">
          <p className="kicker heroKicker">{home.hero.kicker}</p>
          <h1>{home.hero.headline}</h1>
          <p className="lead">{home.hero.sub}</p>
          <div className="btnRow">
            <Link className="btn" href={home.hero.primary.href}>
              {home.hero.primary.label}
            </Link>
            <Link className="btn btn--ghost" href={home.hero.secondary.href}>
              {home.hero.secondary.label}
            </Link>
          </div>
        </div>
      </section>

      {home.panels.map((panel) => (
        <section
          key={panel.id}
          id={panel.id}
          className={`panel ${panel.tone === "dark" ? "panel--dark" : "panel--light"}`}
        >
          <div className="wrap claim">
            <div>
              <p className="claimWord">{panel.word}</p>
              <h3>{panel.headline}</h3>
              <p className="body">{panel.body}</p>
              <ul className="claimPoints">
                {panel.points.map((point) => (
                  <li key={point}>{point}</li>
                ))}
              </ul>
            </div>
            <div
              className="claimFigure"
              aria-hidden="true"
              style={
                {
                  "--figure-scale": "scale" in panel.figure ? panel.figure.scale : 1,
                } as React.CSSProperties
              }
            >
              <strong>{panel.figure.value}</strong>
              <span>{panel.figure.caption}</span>
            </div>
          </div>
        </section>
      ))}

      <section className="section">
        <div className="wrap center">
          <p className="kicker">{home.proof.kicker}</p>
          <h2 className="h2">{home.proof.headline}</h2>
          <p className="lead">{home.proof.body}</p>
        </div>
        <div className="wrap statPanel">
          <Bars bars={home.proof.bars} />
          <p className="method">{home.proof.method}</p>
        </div>
      </section>

      <div className="panel panel--light">
        <div className="wrap center">
          <p className="kicker">{home.steps.kicker}</p>
          <h2 className="h2">{home.steps.headline}</h2>
          <p className="lead">{home.steps.body}</p>
          <div className="steps" style={{ textAlign: "left" }}>
            {home.steps.items.map((s) => (
              <div className="stepItem" key={s.title}>
                <h3>{s.title}</h3>
                <p>{s.body}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      <Band {...home.closing} />
    </>
  );
}
