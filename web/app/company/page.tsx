import type { Metadata } from "next";
import { Band, PageHead } from "@/components/Chrome";
import { companyPage } from "@/content/site";

export const metadata: Metadata = {
  title: "Company",
  description: "Who we are and how we build.",
};

export default function Company() {
  return (
    <>
      <PageHead {...companyPage.hero} />

      <section className="wrap section">
        <div className="prose">
          {companyPage.story.map((p) => (
            <p key={p.slice(0, 32)}>{p}</p>
          ))}
        </div>
      </section>

      <div className="tint">
        <section className="wrap section">
          <p className="eyebrow">How we work</p>
          <h2 className="h2">Three things we hold to.</h2>
          <div className="grid">
            {companyPage.values.map((v) => (
              <div className="card" key={v.title}>
                <h3>{v.title}</h3>
                <p>{v.body}</p>
              </div>
            ))}
          </div>
        </section>
      </div>

      <Band
        heading="We are taking on new clients."
        body="If your work is the kind that cannot leave the building, we would like to hear about it."
        cta={{ label: "Get in touch", href: "/contact" }}
      />
    </>
  );
}
