import Link from "next/link";
import { company, nav } from "@/content/site";

/* Shared page furniture: the bar at the top, the closing call to action, and
   the footer. Every page is assembled from these plus its own sections. */

export function Nav() {
  return (
    <header className="nav">
      <div className="wrap navInner">
        <Link className="brand" href="/">
          <span className="brandMark" aria-hidden="true" />
          {company.name}
        </Link>
        <nav className="navLinks" aria-label="Main">
          {nav.map((item) => (
            <Link key={item.href} href={item.href}>
              {item.label}
            </Link>
          ))}
        </nav>
        <div className="navCta">
          <Link className="btn btn--sm" href="/contact">
            Request a demo
          </Link>
        </div>
      </div>
    </header>
  );
}

export function PageHead({
  eyebrow,
  headline,
  sub,
}: {
  eyebrow: string;
  headline: string;
  sub: string;
}) {
  return (
    <div className="pageHead">
      <div className="wrap">
        <p className="eyebrow">{eyebrow}</p>
        <h1>{headline}</h1>
        <p className="lead">{sub}</p>
      </div>
    </div>
  );
}

export function Band({
  heading,
  body,
  cta,
}: {
  heading: string;
  body: string;
  cta: { label: string; href: string };
}) {
  return (
    <section className="band">
      <div className="wrap section--tight">
        <h2>{heading}</h2>
        <p>{body}</p>
        <Link className="btn" href={cta.href}>
          {cta.label}
        </Link>
      </div>
    </section>
  );
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="wrap">
        <div className="footerGrid">
          <div>
            <Link className="brand" href="/">
              <span className="brandMark" aria-hidden="true" />
              {company.name}
            </Link>
            <p style={{ marginTop: "0.9rem", color: "var(--muted)", fontSize: "0.94rem", maxWidth: "22ch" }}>
              {company.what}
            </p>
          </div>
          <div>
            <h4>Product</h4>
            <ul>
              <li>
                <Link href="/product">Overview</Link>
              </li>
              <li>
                <Link href="/security">Security</Link>
              </li>
              <li>
                <Link href="/solutions">Solutions</Link>
              </li>
            </ul>
          </div>
          <div>
            <h4>Company</h4>
            <ul>
              <li>
                <Link href="/company">About us</Link>
              </li>
              <li>
                <Link href="/contact">Contact</Link>
              </li>
              <li>
                <a href={company.repo} rel="noreferrer">
                  Source code
                </a>
              </li>
            </ul>
          </div>
          <div>
            <h4>Get started</h4>
            <ul>
              <li>
                <Link href="/contact">Request a demo</Link>
              </li>
              <li>
                <a href={`mailto:${company.email}`}>{company.email}</a>
              </li>
            </ul>
          </div>
        </div>
        <div className="footerNote">
          <span>
            © {new Date().getFullYear()} {company.name}
          </span>
          <span>Runs on your hardware. Your data stays with you.</span>
        </div>
      </div>
    </footer>
  );
}
