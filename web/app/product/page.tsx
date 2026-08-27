import type { Metadata } from "next";
import { Band, PageHead } from "@/components/Chrome";
import { product } from "@/content/site";

export const metadata: Metadata = {
  title: "Product",
  description: "What the assistant does, how it stays reliable, and what it runs on.",
};

export default function Product() {
  return (
    <>
      <PageHead {...product.hero} />

      <section className="wrap section">
        <p className="eyebrow">What it does</p>
        <h2 className="h2">Four kinds of work, on day one.</h2>
        <div className="grid grid--2">
          {product.does.map((d) => (
            <div className="card" key={d.title}>
              <h3>{d.title}</h3>
              <p>{d.body}</p>
            </div>
          ))}
        </div>
      </section>

      <div className="tint">
        <section className="wrap section">
          <p className="eyebrow">{product.reliability.eyebrow}</p>
          <h2 className="h2">{product.reliability.heading}</h2>
          <p className="lead">{product.reliability.body}</p>
          <div className="rows">
            {product.reliability.points.map((p) => (
              <div className="row" key={p.title}>
                <h3>{p.title}</h3>
                <p>{p.body}</p>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="wrap section">
        <p className="eyebrow">{product.app.eyebrow}</p>
        <h2 className="h2">{product.app.heading}</h2>
        <p className="lead">{product.app.body}</p>
        <ul className="checks">
          {product.app.facts.map((f) => (
            <li key={f}>{f}</li>
          ))}
        </ul>

        <dl className="specs">
          {product.specs.map(([term, detail]) => (
            <div className="specRow" key={term}>
              <dt>{term}</dt>
              <dd>{detail}</dd>
            </div>
          ))}
        </dl>
      </section>

      <Band
        heading="Bring us a task you do every week."
        body="We will build a first version on your own material and show you it running."
        cta={{ label: "Request a demo", href: "/contact" }}
      />
    </>
  );
}
