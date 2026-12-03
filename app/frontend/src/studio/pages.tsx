import type { ReactNode } from "react"
import { Link } from "react-router-dom"
import { Mark, useTitle } from "./ui"

function Page({ title, children }: { title: string; children: ReactNode }) {
  useTitle(title)
  return <div className="doc"><header><Link className="brand" to="/"><Mark />Cue</Link><nav aria-label="Pages"><Link to="/help">Help</Link><Link to="/privacy">Privacy</Link><Link to="/terms">Terms</Link><Link to="/app">Studio</Link></nav></header><main id="main"><h1>{title}</h1>{children}</main></div>
}
export function Privacy() {
  return (
    <Page title="Privacy">
      <p>Cue is a university project. This page says what the software stores and why.</p>
      <h2>What is stored</h2>
      <ul><li>Your email address, the name, username, text and picture you add, and a hash of your password.</li><li>Your phone number, if you use text message codes.</li><li>Connected Google or GitHub accounts: their identifier, email address and, if you keep it, your name.</li><li>When you accepted the terms.</li><li>Drawings, layered projects, instructions, plans and results.</li><li>Sessions and security history: time, network address and browser, for up to a year.</li></ul>
      <h2>What it is used for</h2><p>Running your account and making your animations. Your drawings are visible to you only and are not used to train models.</p>
      <h2>Who else receives it</h2><p>Google or GitHub when you sign in with them, the mail service that delivers messages, and the SMS service if you use it. There is no advertising and no tracking.</p>
      <h2>Cookies</h2><p>One cookie keeps you logged in. Three short-lived ones protect sign-in and sign-up. Drafts and drawing settings are kept on your device.</p>
      <h2>Your choices</h2><p>Download or delete everything under <Link className="textlink" to="/app/account/data">Privacy and data</Link>. Deleted drawings leave the trash after 30 days, a deleted account is erased after seven.</p>
    </Page>
  )
}
export function Terms() {
  return (
    <Page title="Terms">
      <p>Your drawings and results stay yours. Upload only what you may use, and no pictures of people who haven’t agreed.</p>
      <p>Don’t try to reach other people’s data, overload the service or get around its limits.</p>
      <p>Cue is a student project: it comes without any guarantee, and results can be wrong. Keep your own copies.</p>
      <p>You can leave at any time. Accounts that break these terms can be closed.</p>
    </Page>
  )
}
const KEYS: [string, string][] = [["B", "Brush"], ["E", "Eraser"], ["S", "Smudge"], ["G", "Fill"], ["I", "Pick a colour"], ["M / L", "Select a rectangle / with the lasso"], ["V", "Move and transform"], ["U", "Shapes"], ["T", "Text"], ["H or Space", "Move the page"], ["[ / ]", "Smaller / larger brush"], ["X", "Swap colours"], ["Ctrl Z / Ctrl Shift Z", "Undo / redo"], ["Ctrl C, X, V", "Copy, cut, paste"], ["Ctrl D", "Deselect"], ["Delete", "Clear the selection or layer"], ["Ctrl S", "Save"], ["+ / − / 0", "Zoom in, out, fit"], ["R / Shift R", "Rotate the page"], ["F", "Mirror the page"], ["O", "Onion skin"], ["Tab", "Hide the panels"]]
export function Help() {
  return (
    <Page title="Help">
      <h2>Make an animation</h2><ol><li>Add a start and an end drawing: upload them or draw them in the studio.</li><li>Describe what happens in between in English, up to three motions. Check the plan and approve it.</li><li>Generate. You can leave; a notice appears when it is done.</li></ol>
      <p>The current model is a baseline that blends along the motion between both drawings. It doesn’t follow the plan yet and shows double images when the poses are far apart.</p>
      <h2>Drawing with a pen</h2><p>Pressure and tilt work in Chrome, Edge, Firefox and Safari when the tablet driver offers them (on Windows, switch on “Windows Ink”). Adjust the pressure curve under Pen in the studio. When a pen is used, touch moves the page instead of drawing.</p>
      <h2>Keyboard shortcuts in the drawing studio</h2><table><tbody>{KEYS.map(([k, v]) => <tr key={k}><td><kbd>{k}</kbd></td><td>{v}</td></tr>)}</tbody></table>
    </Page>
  )
}
