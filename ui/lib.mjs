// SI Radar Companion - shared UI helpers.
//
// Imported by the UI bundle (index.mjs). All traffic goes to the Kiro Crew
// gateway's own in-process route registry at /api/apps/si-crewapp-radar-companion/*
// with the dashboard session cookie; the UI and the API are served by the same
// gateway, so a plain same-origin fetch is all that is needed - no host SDK.

const APP = "si-crewapp-radar-companion"

export const apiPath = (p) => `/api/apps/${APP}/${p}`

export async function http(method, path, body) {
  const res = await fetch(apiPath(path), {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  let data = null
  try {
    data = await res.json()
  } catch {
    /* non-JSON response */
  }
  if (!res.ok) {
    const msg = (data && (data.error || data.detail)) || `request failed: HTTP ${res.status}`
    const err = new Error(msg)
    err.status = res.status
    err.data = data
    throw err
  }
  return data
}

// -- actions ----------------------------------------------------

/** Scan a folder of local clones. Returns {radar_available, repos[], count}. */
export const scanFolder = (folder) => http("POST", "scan", { folder })

/** Register one repo (registry + Issue Radar connected repo + crew). */
export const registerRepo = (fields) => http("POST", "register", fields)

/** Register every not-yet-known repo in a folder. Returns {radar_available, registered, results[]}. */
export const registerAll = (folder) => http("POST", "register-all", { folder })

/** The companion's own registry entries. Returns {radar_available, entries[]}. */
export const getRegistry = () => http("GET", "registry")

/** Open the native OS folder picker. Returns {folder: string | null} (null = cancelled). */
export const pickFolder = () => http("POST", "pick-folder", {})
