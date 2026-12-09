import { useEffect, useRef, useState, type DragEvent } from "react"
import { Link } from "react-router-dom"
import { ImagePlus } from "lucide-react"
import { api, drawingUrl, type Drawing, type Style, type StyleId } from "./api"
import { message, useLoad, useTitle } from "./ui"

/** Style choice shared by this page and the animation builder. */
export function StylePicker({ value, onChange, styles }: { value: StyleId; onChange: (s: StyleId) => void; styles: Style[] }) {
  return (
    <div className="styles" role="radiogroup" aria-label="Style">
      {styles.map((s) => (
        <label key={s.id} className={`style${value === s.id ? " is-on" : ""}`}>
          <input type="radio" name="style" value={s.id} checked={value === s.id} onChange={() => onChange(s.id)} />
          <b>{s.label}</b><span>{s.note}</span>
        </label>
      ))}
    </div>
  )
}

export function StylizePage() {
  useTitle("Style a picture")
  const styles = useLoad(api.styles)
  const billing = useLoad(api.billing)
  const [style, setStyle] = useState<StyleId>("watercolour")
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState("")
  const [made, setMade] = useState<Drawing[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])
  const cost = billing.data?.prices.picture_cost ?? 1
  const left = billing.data?.balance

  function take(f?: File | null) {
    if (!f) return
    setFile(f); setPreview(URL.createObjectURL(f)); setError("")
  }
  async function run() {
    if (!file) return
    setBusy(true); setError("")
    try {
      const label = styles.data?.find((s) => s.id === style)?.label ?? style
      const d = await api.stylePicture(file, style, `${file.name.replace(/\.[^.]+$/, "")} · ${label}`)
      setMade((m) => [d, ...m]); billing.reload()
    } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  const drop = {
    onDragOver: (e: DragEvent) => { e.preventDefault(); setOver(true) },
    onDragLeave: () => setOver(false),
    onDrop: (e: DragEvent) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]) },
  }
  return (
    <>
      <div className="titlerow">
        <div><h1>Style a picture</h1><p className="titlerow__sub">Turn a photo or a drawing into one of Cue’s styles. It goes to My drawings, ready to use as a first or last frame.</p></div>
        <div className="titlerow__acts">{left !== undefined && <Link className="pill pill--draft" to="/app/credits">{left} credits</Link>}</div>
      </div>
      <div className="stylize">
        <section className="block">
          <div className="sec"><h2>Picture</h2></div>
          <div {...drop} className={`slot__drop stylize__drop${over ? " is-over" : ""}`}>
            {preview ? <img src={preview} alt="Your picture" /> : <><ImagePlus /><span><b>Drop a picture or </b><button className="textlink" type="button" onClick={() => input.current?.click()}>browse</button></span></>}
          </div>
          {preview && <button className="btn btn--ghost" type="button" onClick={() => input.current?.click()}>Choose another</button>}
          <input ref={input} type="file" accept="image/*" hidden aria-label="Picture file" onChange={(e) => { take(e.target.files?.[0]); e.target.value = "" }} />
        </section>
        <section className="block">
          <div className="sec"><h2>Style</h2></div>
          {styles.data ? <StylePicker value={style} onChange={setStyle} styles={styles.data} /> : <div className="skel" style={{ height: 160 }} />}
          <button className="btn btn--primary" type="button" style={{ marginTop: 16 }} disabled={!file || busy} onClick={run}>{busy ? "Styling…" : `Style it · ${cost} ${cost === 1 ? "credit" : "credits"}`}</button>
          {error && <div className="alert alert--neg" role="alert" style={{ marginTop: 12 }}><strong>Not styled.</strong>{error}{error.includes("credits") && <> <Link className="textlink" to="/app/credits">Get credits</Link></>}</div>}
        </section>
      </div>
      {made.length > 0 && (
        <section className="block">
          <div className="sec"><h2>Made now</h2><Link to="/app/drawings">My drawings</Link></div>
          <div className="draws">{made.map((d) => <a key={d.id} className="drawing" href={drawingUrl(d.id)} target="_blank" rel="noreferrer" aria-label={d.title ?? "Styled picture"}><img src={drawingUrl(d.id)} alt="" /></a>)}</div>
        </section>
      )}
    </>
  )
}
