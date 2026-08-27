import Link from "next/link";
import { Band } from "@/components/Chrome";
import { AppPreview } from "@/components/AppPreview";
import { Bars } from "@/components/Stat";
import { home } from "@/content/site";

export default function Home() {
  return (
    <>
      <section className="hero">
        <div className="wrap heroGrid">
          <div>
            <p className="eyebrow">{home.eyebrow}</p>
            <h1>{home.headline}</h1>
            <p className="lead">{home.sub}</p>
            <div className="btnRow">
              <Link className="btn" href={home.primary.href}>
                {home.primary.label}
              </Link>
              <Link className="btn btn--ghost" href={home.secondary.href}>
                {home.secondary.label}
              </Link>
            </div>
          </div>
          <AppPreview />
        </div>
      </section>

      <div className="tint">
        <div className="wrap section--tight">
          <div className="grid" style={{ marginTop: 0 }}>
            {home.pillars.map((p) => (
              <div key={p.title}>
                <h3 style={{ fontSize: "1.06rem" }}>{p.title}</h3>
                <p style={{ marginTop: "0.5rem", color: "var(--ink-2)" }}>{p.body}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      <section className="wrap section">
        <div className="statPanel">
          <div>
            <p className="eyebrow">{home.proof.eyebrow}</p>
            <h2 className="h2">{home.proof.heading}</h2>
            <p className="lead">{home.proof.body}</p>
          </div>
          <div>
            <Bars bars={home.proof.bars} />
            <p className="method">{home.proof.method}</p>
          </div>
        </div>
      </section>

      <div className="tint">
        <section className="wrap section">
          <p className="eyebrow">How we work</p>
          <h2 className="h2">Three steps to something your team uses.</h2>
          <div className="steps">
            {home.steps.map((s) => (
              <div className="stepItem" key={s.title}>
                <h3>{s.title}</h3>
                <p>{s.body}</p>
              </div>
            ))}
          </div>
        </section>
      </div>

      <Band {...home.closing} />
    </>
  );
}
