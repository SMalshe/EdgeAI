import type { Metadata } from "next";
import { Band, PageHead } from "@/components/Chrome";
import { solutions } from "@/content/site";

export const metadata: Metadata = {
  title: "Solutions",
  description: "Assistants built around the work your team already repeats.",
};

export default function Solutions() {
  return (
    <>
      <PageHead {...solutions.hero} />

      <section className="wrap section">
        <div className="grid grid--2">
          {solutions.industries.map((i) => (
            <div className="card" key={i.title}>
              <h3>{i.title}</h3>
              <p>{i.body}</p>
              <ul>
                {i.examples.map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <div className="tint">
        <section className="wrap section">
          <p className="eyebrow">{solutions.custom.eyebrow}</p>
          <h2 className="h2">{solutions.custom.heading}</h2>
          <p className="lead">{solutions.custom.body}</p>
          <ul className="checks">
            {solutions.custom.points.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </section>
      </div>

      <Band
        heading="Not sure it fits your work?"
        body="Tell us the three things your team does most often. We will tell you honestly which of them this suits."
        cta={{ label: "Talk to us", href: "/contact" }}
      />
    </>
  );
}
