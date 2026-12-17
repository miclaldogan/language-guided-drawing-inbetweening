import { Link } from "react-router-dom"
import { useTitle } from "./ui"

/** In the read-only showcase, the pages that would make or change something say so instead. */
export function Closed({ what }: { what: string }) {
  useTitle(what)
  return (
    <>
      <div className="titlerow"><div><h1>{what}</h1><p className="titlerow__sub">Not on this showcase.</p></div></div>
      <div className="empty">
        <p>This copy of Cue only shows animations made ahead of time. New animations, drawings and styled pictures are made on the lab machine, where the models run.</p>
        <Link className="btn btn--primary" to="/app/animations">See the examples</Link>
      </div>
    </>
  )
}

export function ShowcaseBanner() {
  return <div className="alert alert--neu banner" role="status"><span><strong>Showcase.</strong> These animations were made ahead of time; nothing can be created or changed here.</span></div>
}
