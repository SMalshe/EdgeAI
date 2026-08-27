import type { Metadata } from "next";
import { PageHead } from "@/components/Chrome";
import { company, contact } from "@/content/site";

export const metadata: Metadata = {
  title: "Contact",
  description: "Tell us what your team repeats, and we will show you the assistant doing it.",
};

export default function Contact() {
  return (
    <>
      <PageHead {...contact.hero} />

      <section className="wrap section">
        <div className="contactGrid">
          <div>
            <h2 style={{ fontSize: "var(--step-2)" }}>Send us a note</h2>
            <p className="body" style={{ marginTop: "0.8rem" }}>
              This form opens your own mail app — nothing is submitted to a server, because
              there is no server. You can also write to{" "}
              <a href={`mailto:${company.email}`}>{company.email}</a> directly.
            </p>

            <form
              action={`mailto:${company.email}`}
              method="post"
              encType="text/plain"
              style={{ marginTop: "2rem" }}
            >
              <div className="field">
                <label htmlFor="name">Your name</label>
                <input id="name" name="name" type="text" autoComplete="name" required />
              </div>
              <div className="field">
                <label htmlFor="org">Company</label>
                <input id="org" name="org" type="text" autoComplete="organization" />
              </div>
              <div className="field">
                <label htmlFor="email">Email</label>
                <input id="email" name="email" type="email" autoComplete="email" required />
              </div>
              <div className="field">
                <label htmlFor="tasks">What does your team do every week?</label>
                <textarea
                  id="tasks"
                  name="tasks"
                  placeholder="Two or three tasks you repeat — the more ordinary, the better."
                  required
                />
              </div>
              <button className="btn" type="submit">
                Send
              </button>
            </form>
          </div>

          <div>
            <h2 style={{ fontSize: "var(--step-2)" }}>What happens next</h2>
            <div className="rows" style={{ marginTop: "1.5rem" }}>
              {contact.expect.map((e) => (
                <div className="row" key={e.title} style={{ gridTemplateColumns: "1fr" }}>
                  <h3>{e.title}</h3>
                  <p>{e.body}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
