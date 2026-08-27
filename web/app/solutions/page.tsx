import type { Metadata } from "next";
import Link from "next/link";

/**
 * /solutions moved to /applications when the page stopped presenting industries
 * as clients. This stays behind so the old URL still lands somewhere — an open
 * tab, a bookmark, a link already sent to someone.
 *
 * A meta refresh rather than a Next redirect because the site is a static
 * export: there is no server to issue a 301, so the forward has to travel in
 * the HTML itself. Any host will serve it, and the visible link covers the case
 * where the refresh is blocked.
 */
export const metadata: Metadata = {
  title: "Applications",
  robots: { index: false, follow: true },
};

export default function MovedPage() {
  return (
    <>
      <meta httpEquiv="refresh" content="0; url=/applications/" />
      <div className="pageHead">
        <div className="wrap">
          <p className="kicker">Moved</p>
          <h1>This page is now Applications.</h1>
          <p className="lead">
            Taking you there now. If nothing happens,{" "}
            <Link href="/applications" style={{ textDecoration: "underline" }}>
              open it here
            </Link>
            .
          </p>
        </div>
      </div>
    </>
  );
}
