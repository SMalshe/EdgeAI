import type { Metadata } from "next";
import { Band, PageHead } from "@/components/Chrome";
import { security } from "@/content/site";

export const metadata: Metadata = {
  title: "Security",
  description:
    "The model runs on your hardware, so your documents are read and written where they already live.",
};

export default function Security() {
  return (
    <>
      <PageHead {...security.hero} />

      <section className="wrap section">
        <div className="grid grid--2">
          {security.points.map((p) => (
            <div className="card" key={p.title}>
              <h3>{p.title}</h3>
              <p>{p.body}</p>
            </div>
          ))}
        </div>

        <div className="callout">
          <h3>{security.note.heading}</h3>
          <p>{security.note.body}</p>
        </div>
      </section>

      <Band
        heading="Bring your security questions."
        body="We will walk you through exactly what runs where, and answer them before a rollout rather than during one."
        cta={{ label: "Contact us", href: "/contact" }}
      />
    </>
  );
}
