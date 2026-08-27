import type { Metadata } from "next";
import { Band, PageHead } from "@/components/Chrome";
import { security } from "@/content/site";

export const metadata: Metadata = {
  title: "Security",
  description:
    "The model runs on your hardware, so your documents never reach an AI provider.",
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
        body="We would rather answer the hard ones early than discover them during a rollout."
        cta={{ label: "Contact us", href: "/contact" }}
      />
    </>
  );
}
