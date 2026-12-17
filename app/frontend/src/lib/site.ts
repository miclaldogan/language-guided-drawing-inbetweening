/** True when the studio is built as the read-only showcase (VITE_SHOWCASE=1). */
export const SHOWCASE = import.meta.env.VITE_SHOWCASE === "1"

/** A path under the site's base: "/" in development, "/cue/" for the showcase (CUE_BASE). */
export const at = (path: string) => import.meta.env.BASE_URL + path.replace(/^\//, "")
