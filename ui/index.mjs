// SI Radar Companion - dashboard page bundle.
//
// Hand-written ESM (no build step): the Kiro Crew host loads this module and
// renders the default-exported component. React and lucide-react are injected
// by the host on window.__kirocrew_modules before the import.
//
// One pass: point the app at a folder of local clones, scan it, and track the
// health of every project in it - not just the git clones. Each folder gets a
// health (healthy / needs-register / needs-crew / needs-remote / needs-git) and,
// where the companion can safely fix it, a single action (register, create
// crew). Git setup is surfaced read-only. The registry doubles as a persistent
// health ledger, so a folder's health is tracked across re-scans.
//
// Re-scans are add-only: new folders are tracked, known ones are refreshed, and
// a folder that has vanished is marked stale without ever touching its crew.

import {
  scanFolder,
  registerRepo,
  registerAll,
  getRegistry,
  pickFolder,
} from "./lib.mjs"

const React = window.__kirocrew_modules.react
const { useState, useEffect, useCallback, useMemo } = React
const h = React.createElement
const {
  Radar,
  Folder,
  FolderOpen,
  RefreshCw,
  CircleCheck,
  CircleAlert,
  LoaderCircle,
  GitBranch,
  Users,
  Zap,
  ListChecks,
  Activity,
  Terminal,
  Link,
  Wrench,
  Cpu,
  Server,
} = window.__kirocrew_modules["lucide-react"]

const MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

// ---------------------------------------------------------------------------
// health model - the primary states the backend emits, mapped to a chip tone,
// a phosphor color and a lucide icon. `stale` only appears in the registry
// ledger (a vanished folder), never in a live scan.

const HEALTH = {
  "healthy":        { label: "HEALTHY",        tone: "ok",    icon: CircleCheck },
  "needs-register": { label: "NEEDS REGISTER", tone: "info",  icon: GitBranch },
  "needs-crew":     { label: "NEEDS CREW",     tone: "crew",  icon: Users },
  "needs-remote":   { label: "NEEDS REMOTE",   tone: "warn",  icon: Link },
  "needs-git":      { label: "NEEDS GIT",      tone: "dim",   icon: Wrench },
  "stale":          { label: "STALE",          tone: "stale", icon: Activity },
}

const TONE = {
  ok:    { c: "rgba(77,255,166,.5)",  bg: "rgba(77,255,166,.12)",  t: "#7dffbe" },
  info:  { c: "rgba(55,224,255,.5)",  bg: "rgba(55,224,255,.12)",  t: "#8ef3ff" },
  crew:  { c: "rgba(255,92,225,.5)",  bg: "rgba(255,92,225,.12)",  t: "#ff9deb" },
  warn:  { c: "rgba(255,191,63,.5)",  bg: "rgba(255,191,63,.12)",  t: "#ffd98a" },
  dim:   { c: "rgba(143,160,176,.4)", bg: "rgba(143,160,176,.08)", t: "#9fb0c0" },
  stale: { c: "rgba(255,90,90,.5)",   bg: "rgba(255,90,90,.10)",   t: "#ff8f8f" },
}

function toneStyle(tone) {
  return TONE[tone] || TONE.dim
}

// the registered -> crew -> healthy ladder, mirroring the backend's assess().
function computeHealth(registered, crewId, radarOk) {
  if (!registered) return "needs-register"
  if (radarOk && !crewId) return "needs-crew"
  return "healthy"
}

// ---------------------------------------------------------------------------
// theme - a <style> block with a scoped `rc-` prefix (radar-companion) so it
// never collides with the host's own CSS. A full CRT treatment on top of the
// deep-space language: fixed scanlines + vignette + a drifting scan beam,
// phosphor-green terminal type, and arcade-OS bracket chrome on card title
// bars. All motion respects prefers-reduced-motion.

const RC_CSS = `
@keyframes rc-fade-up { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }
@keyframes rc-cursor { 0%,49% { opacity: 1; } 50%,100% { opacity: 0; } }
@keyframes rc-flicker { 0%,100% { opacity: 1; } 50% { opacity: .965; } }
@keyframes rc-beam { 0% { top: -22%; } 100% { top: 122%; } }
.rc-root {
  position: relative; min-height: 100vh; padding: 28px 30px 56px;
  background-color: #04060a;
  background-image:
    radial-gradient(1000px 520px at 18% -8%, rgba(77,255,166,.10), transparent 62%),
    radial-gradient(820px 460px at 92% 4%, rgba(55,224,255,.09), transparent 62%),
    linear-gradient(rgba(77,255,166,.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(77,255,166,.05) 1px, transparent 1px);
  background-size: auto, auto, 40px 40px, 40px 40px;
  color: #cfe9dd; font-family: ${MONO}; letter-spacing: .02em;
  animation: rc-flicker 6s steps(1) infinite;
}
/* -- CRT overlays (fixed to the app's viewport, non-interactive) -- */
.rc-crt-scanlines {
  position: fixed; inset: 0; z-index: 9998; pointer-events: none;
  background: repeating-linear-gradient(to bottom,
    rgba(0,0,0,0) 0px, rgba(0,0,0,0) 2px, rgba(0,0,0,.22) 3px, rgba(0,0,0,.22) 4px);
  mix-blend-mode: multiply;
}
.rc-crt-vignette {
  position: fixed; inset: 0; z-index: 9997; pointer-events: none;
  box-shadow: inset 0 0 130px 24px rgba(0,0,0,.88);
}
.rc-crt-beam {
  position: fixed; left: 0; right: 0; top: -22%; height: 150px; z-index: 9996; pointer-events: none;
  background: linear-gradient(to bottom, transparent, rgba(77,255,166,.06), transparent);
  animation: rc-beam 8s linear infinite;
}
/* -- terminal boot line -- */
.rc-term {
  border: 1px solid rgba(77,255,166,.25); border-radius: 4px; padding: 9px 14px;
  background: rgba(3,7,6,.6); font-size: 12px; color: #4dffa6; letter-spacing: .04em;
  text-shadow: 0 0 8px rgba(77,255,166,.4);
}
.rc-cursor {
  display: inline-block; width: 8px; height: 14px; background: #4dffa6; margin-left: 4px;
  vertical-align: -2px; box-shadow: 0 0 8px rgba(77,255,166,.8);
  animation: rc-cursor 1.1s steps(1) infinite;
}
/* -- arcade-OS card + title bar -- */
.rc-card {
  position: relative; background: rgba(6,12,10,.74); border: 1px solid rgba(77,255,166,.22);
  border-radius: 4px; padding: 16px 18px; margin-top: 18px; backdrop-filter: blur(4px);
  box-shadow: 0 0 0 1px rgba(0,0,0,.4), inset 0 0 22px rgba(77,255,166,.06);
  transition: border-color .25s ease, box-shadow .25s ease;
}
.rc-card::before {
  content: ""; position: absolute; left: 0; right: 0; top: 0; height: 2px;
  background: linear-gradient(90deg, rgba(77,255,166,.6), transparent 60%);
}
.rc-card:hover { border-color: rgba(77,255,166,.45); box-shadow: 0 0 24px rgba(77,255,166,.16); }
.rc-card-head {
  display: flex; align-items: center; gap: 10px; margin-bottom: 12px;
  font-size: 12px; letter-spacing: .14em; text-transform: uppercase;
  color: #4dffa6; text-shadow: 0 0 8px rgba(77,255,166,.5);
}
.rc-brk { color: rgba(77,255,166,.7); }
/* -- inputs / buttons -- */
.rc-input {
  background: rgba(3,7,6,.85); border: 1px solid rgba(77,255,166,.3); border-radius: 3px;
  color: #cfe9dd; padding: 10px 12px; font-family: ${MONO}; font-size: 13px; outline: none;
  transition: border-color .2s ease, box-shadow .2s ease;
}
.rc-input:focus { border-color: rgba(77,255,166,.85); box-shadow: 0 0 0 3px rgba(77,255,166,.16), 0 0 14px rgba(77,255,166,.25); }
.rc-input::placeholder { color: #4d6a5c; }
.rc-btn {
  display: inline-flex; align-items: center; gap: 7px; cursor: pointer;
  background: rgba(77,255,166,.10); border: 1px solid rgba(77,255,166,.45); color: #eafff4;
  border-radius: 3px; padding: 9px 14px; font-family: ${MONO}; font-size: 13px; font-weight: 600;
  letter-spacing: .04em; text-transform: uppercase;
  transition: box-shadow .2s ease, transform .15s ease, filter .2s ease, background .2s ease;
}
.rc-btn:hover:not(:disabled) { box-shadow: 0 0 16px rgba(77,255,166,.5); filter: brightness(1.12); background: rgba(77,255,166,.18); }
.rc-btn:active:not(:disabled) { transform: translateY(1px); }
.rc-btn:disabled { opacity: .4; cursor: not-allowed; }
.rc-btn-ghost { background: transparent; border-color: rgba(230,237,243,.2); color: #b8c9c0; }
.rc-btn-ghost:hover:not(:disabled) { box-shadow: 0 0 12px rgba(77,255,166,.25); border-color: rgba(77,255,166,.5); }
/* -- chips / rows -- */
.rc-chip {
  display: inline-flex; align-items: center; gap: 5px; font-size: 11px; font-weight: 600;
  padding: 3px 9px; border-radius: 3px; border: 1px solid; letter-spacing: .03em; font-family: ${MONO};
}
.rc-mono { font-family: ${MONO}; font-size: 12px; color: #a9c7b8; }
.rc-fleet { display: grid; grid-template-columns: 1.2fr 1.3fr .9fr 1fr .9fr 1.3fr; gap: 12px; align-items: center;
  padding: 11px 8px; border-bottom: 1px dashed rgba(77,255,166,.12); }
.rc-ledger { display: grid; grid-template-columns: 1.3fr 1.4fr 1.1fr 1fr 1.2fr; gap: 12px; align-items: center;
  padding: 11px 8px; border-bottom: 1px dashed rgba(77,255,166,.12); }
.rc-row-head { font-size: 11px; text-transform: uppercase; letter-spacing: .12em; color: #4d6a5c;
  border-bottom: 1px solid rgba(77,255,166,.25); }
/* -- summary strip -- */
.rc-strip { display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; margin-top: 18px; }
.rc-tile { position: relative; border: 1px solid; border-radius: 4px; padding: 12px 12px 10px;
  background: rgba(6,12,10,.6); overflow: hidden; }
.rc-tile-num { font-size: 26px; font-weight: 700; line-height: 1; }
.rc-tile-lbl { font-size: 10px; text-transform: uppercase; letter-spacing: .12em; margin-top: 6px; opacity: .8; }
/* -- read-only git hint -- */
.rc-hint { font-family: ${MONO}; font-size: 11px; color: #6b7a90; display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.rc-hint code { color: #ffb000; background: rgba(255,176,0,.08); border: 1px solid rgba(255,176,0,.25); padding: 1px 5px; border-radius: 3px; }
.rc-banner {
  display: flex; align-items: center; gap: 10px; padding: 12px 16px; margin-top: 18px;
  border-radius: 4px; border: 1px solid rgba(255,191,63,.4); background: rgba(255,191,63,.10);
  color: #ffd98a; font-size: 13px;
}
.rc-fade-up { animation: rc-fade-up .5s cubic-bezier(.22,1,.36,1) both; }
@media (prefers-reduced-motion: reduce) {
  .rc-root, .rc-crt-beam, .rc-cursor { animation: none !important; }
  .rc-crt-beam { display: none; }
  .rc-fade-up { animation: none !important; }
  .rc-card, .rc-btn, .rc-input { transition: none !important; }
}
`

function RcStyles() {
  return h("style", null, RC_CSS)
}

// ---------------------------------------------------------------------------
// small bits

function Chip({ tone, children }) {
  const s = toneStyle(tone)
  return h(
    "span",
    { className: "rc-chip", style: { color: s.t, borderColor: s.c, background: s.bg } },
    children
  )
}

function HealthChip({ health }) {
  const conf = HEALTH[health] || { label: String(health).toUpperCase(), tone: "dim", icon: Wrench }
  const s = toneStyle(conf.tone)
  const Icon = conf.icon
  return h(
    "span",
    { className: "rc-chip", style: { color: s.t, borderColor: s.c, background: s.bg } },
    h(Icon, { size: 11 }),
    conf.label
  )
}

function GitBadge({ repo }) {
  if (!repo.is_repo) return h(Chip, { tone: "dim" }, h(Wrench, { size: 11 }), "not a repo")
  if (repo.has_origin) return h(Chip, { tone: "ok" }, h(GitBranch, { size: 11 }), "repo+origin")
  return h(Chip, { tone: "warn" }, h(GitBranch, { size: 11 }), "no remote")
}

function CardHead({ icon: Icon, title, right }) {
  return h(
    "div",
    { className: "rc-card-head" },
    h(Icon, { size: 15 }),
    h("span", { className: "rc-brk" }, "["),
    h("span", null, title),
    h("span", { className: "rc-brk" }, "]"),
    h("span", { style: { flex: 1 } }),
    right
  )
}

// ---------------------------------------------------------------------------
// the page

export default function RadarCompanionApp() {
  const [folder, setFolder] = useState("")
  const [repos, setRepos] = useState([])
  const [scanned, setScanned] = useState(false)
  const [radarAvailable, setRadarAvailable] = useState(true)
  const [registry, setRegistry] = useState([])
  const [busy, setBusy] = useState(false)
  const [picking, setPicking] = useState(false)
  const [regBusy, setRegBusy] = useState({})
  const [error, setError] = useState("")
  const [flash, setFlash] = useState("")

  const loadRegistry = useCallback(async () => {
    try {
      const data = await getRegistry()
      setRegistry(data.entries || [])
      setRadarAvailable(data.radar_available !== false)
    } catch {
      /* registry read is best-effort */
    }
  }, [])

  useEffect(() => {
    loadRegistry()
  }, [loadRegistry])

  const doScan = useCallback(async () => {
    if (!folder.trim()) return
    setBusy(true)
    setError("")
    setFlash("")
    try {
      const data = await scanFolder(folder.trim())
      setRepos(data.repos || [])
      setRadarAvailable(data.radar_available !== false)
      setScanned(true)
      loadRegistry()
    } catch (e) {
      setError(e.message || String(e))
    } finally {
      setBusy(false)
    }
  }, [folder, loadRegistry])

  const doPick = useCallback(async () => {
    setPicking(true)
    setError("")
    try {
      const data = await pickFolder()
      if (data.folder) setFolder(data.folder)
    } catch (e) {
      setError(e.message || String(e))
    } finally {
      setPicking(false)
    }
  }, [])

  const doRegisterAll = useCallback(async () => {
    if (!folder.trim()) return
    setBusy(true)
    setError("")
    setFlash("")
    try {
      const data = await registerAll(folder.trim())
      setRadarAvailable(data.radar_available !== false)
      setFlash(`onboarded ${data.registered} of ${(data.results || []).length} projects`)
      await doScan() // re-scan so the fleet table reflects the new health
    } catch (e) {
      setError(e.message || String(e))
    } finally {
      setBusy(false)
    }
  }, [folder, doScan])

  const doRegister = useCallback(async (repo) => {
    const key = repo.identity || `${repo.provider}|${repo.host}|${repo.owner}|${repo.repo}`
    setRegBusy((m) => ({ ...m, [key]: true }))
    setError("")
    try {
      const data = await registerRepo(repo)
      const newCrew = data.crew_id || null
      // refresh this row locally so the fleet table reacts without a full re-scan
      setRepos((rs) =>
        rs.map((r) =>
          r.identity === key
            ? {
                ...r,
                registered: true,
                connected: radarAvailable ? true : r.connected,
                crew_id: newCrew || r.crew_id,
                crew_count: newCrew ? (r.crew_count || 0) + 1 : r.crew_count,
                health: computeHealth(true, newCrew || r.crew_id, radarAvailable),
              }
            : r
        )
      )
      loadRegistry()
    } catch (e) {
      setError(`${repo.name || repo.repo}: ${e.message || String(e)}`)
    } finally {
      setRegBusy((m) => ({ ...m, [key]: false }))
    }
  }, [radarAvailable, loadRegistry])

  // summary counts for the strip: five from the live scan, stale from the ledger
  const counts = useMemo(() => {
    const c = { "healthy": 0, "needs-register": 0, "needs-crew": 0, "needs-remote": 0, "needs-git": 0 }
    for (const r of repos) if (c[r.health] !== undefined) c[r.health] += 1
    c["stale"] = registry.filter((e) => e.status === "stale").length
    return c
  }, [repos, registry])

  const stripOrder = ["healthy", "needs-register", "needs-crew", "needs-remote", "needs-git", "stale"]

  // a row's action cell, contextual to its health
  const actionCell = (repo) => {
    const key = repo.identity || `${repo.provider}|${repo.host}|${repo.owner}|${repo.repo}`
    const busyRow = regBusy[key]
    if (repo.health === "needs-register") {
      return h("button", { className: "rc-btn", style: { padding: "6px 12px" }, disabled: busyRow, onClick: () => doRegister(repo) },
        busyRow ? h(LoaderCircle, { size: 14 }) : h(Zap, { size: 14 }), "Register")
    }
    if (repo.health === "needs-crew") {
      return h("button", { className: "rc-btn", style: { padding: "6px 12px" }, disabled: busyRow, onClick: () => doRegister(repo) },
        busyRow ? h(LoaderCircle, { size: 14 }) : h(Users, { size: 14 }), "Create crew")
    }
    if (repo.health === "needs-remote") {
      return h("span", { className: "rc-hint" },
        h(Cpu, { size: 12 }), "set up remote:", h("code", null, `git remote add origin ${repo.url || "<url>"}`))
    }
    if (repo.health === "needs-git") {
      return h("span", { className: "rc-hint" }, h(Cpu, { size: 12 }), "initialize:", h("code", null, "git init"))
    }
    // healthy
    return h("span", null,
      h(Chip, { tone: "ok" }, h(CircleCheck, { size: 11 }), repo.crew_id ? `crew ${repo.crew_id}` : "done"))
  }

  return h(
    "div",
    { className: "rc-root" },
    h(RcStyles),
    h("div", { className: "rc-crt-scanlines", "aria-hidden": "true" }),
    h("div", { className: "rc-crt-vignette", "aria-hidden": "true" }),
    h("div", { className: "rc-crt-beam", "aria-hidden": "true" }),
    // header
    h(
      "div",
      { style: { display: "flex", alignItems: "center", gap: 14 } },
      h(Radar, { size: 30, color: "#4dffa6" }),
      h(
        "div",
        null,
        h("div", { style: { fontSize: 22, fontWeight: 700, color: "#eafff4", textShadow: "0 0 12px rgba(77,255,166,.7), 0 0 26px rgba(77,255,166,.35)" } }, "SI Radar Companion"),
        h("div", { style: { fontSize: 12, color: "#8b98ad", marginTop: 2 } },
          "Point it at a folder of projects. Every folder is tracked for health - registered, then on-boarded into Issue Radar as a crew.")
      )
    ),
    // terminal boot line
    h(
      "div",
      { className: "rc-term", style: { marginTop: 14 } },
      h(Terminal, { size: 13, style: { verticalAlign: "-2px" } }), " ",
      "si-radar :: fleet health monitor",
      h("span", { className: "rc-cursor", "aria-hidden": "true" })
    ),
    // Issue Radar unavailable banner
    radarAvailable === false
      ? h(
          "div",
          { className: "rc-banner" },
          h(CircleAlert, { size: 18, color: "#ffb000" }),
          h("div", null,
            h("div", { fontWeight: 600 }, "Issue Radar is not available"),
            h("div", { style: { opacity: .85, marginTop: 2 } },
              "Projects are tracked in the companion registry only. Enable Issue Radar to create connected repos and crews."))
        )
      : null,
    // controls
    h(
      "div",
      { className: "rc-card", style: { display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" } },
      h(Folder, { size: 18, color: "#4dffa6", style: { flex: "none" } }),
      h("input", {
        className: "rc-input",
        style: { flex: 1, minWidth: 260 },
        placeholder: "Folder of projects, e.g. D:\\repos\\my-projects",
        value: folder,
        onChange: (e) => setFolder(e.target.value),
        onKeyDown: (e) => { if (e.key === "Enter") doScan() },
      }),
      h("button", { className: "rc-btn rc-btn-ghost", disabled: picking || busy, onClick: doPick },
        picking ? h(LoaderCircle, { size: 15 }) : h(FolderOpen, { size: 15 }),
        "Browse"),
      h("button", { className: "rc-btn", disabled: busy || !folder.trim(), onClick: doScan },
        busy ? h(LoaderCircle, { size: 15 }) : h(RefreshCw, { size: 15 }),
        "Scan"),
      h("button", { className: "rc-btn rc-btn-ghost", disabled: busy || !folder.trim(), onClick: doRegisterAll },
        h(Zap, { size: 15 }),
        "Register all")
    ),
    // flash / error
    flash ? h("div", { style: { marginTop: 14, fontSize: 13, color: "#7dffbe" } }, h(CircleCheck, { size: 14, style: { verticalAlign: "-2px" } }), " ", flash) : null,
    error ? h("div", { style: { marginTop: 14, fontSize: 13, color: "#ff8f8f" } }, h(CircleAlert, { size: 14, style: { verticalAlign: "-2px" } }), " ", error) : null,
    // summary strip + fleet health table
    scanned
      ? h(
          "div",
          null,
          h("div", { className: "rc-strip" },
            stripOrder.map((key) => {
              const conf = HEALTH[key]
              const s = toneStyle(conf.tone)
              return h(
                "div",
                { key, className: "rc-tile", style: { borderColor: s.c, color: s.t } },
                h("div", { className: "rc-tile-num" }, String(counts[key] ?? 0)),
                h("div", { className: "rc-tile-lbl" }, conf.label)
              )
            })
          ),
          h(
            "div",
            { className: "rc-card" },
            h(CardHead, {
              icon: ListChecks,
              title: `Fleet health · ${repos.length} folder${repos.length === 1 ? "" : "s"}`,
              right: h(Chip, { tone: radarAvailable ? "ok" : "warn" }, radarAvailable ? "radar on" : "registry only"),
            }),
            h("div", { className: "rc-fleet rc-row-head" },
              h("span", null, "Folder"),
              h("span", null, "Identity"),
              h("span", null, "Git"),
              h("span", null, "Health"),
              h("span", null, "Crew"),
              h("span", { style: { textAlign: "right" } }, "Action")),
            repos.length === 0
              ? h("div", { style: { padding: "18px 8px", color: "#8b98ad", fontSize: 13 } },
                  "No folders were found in that path.")
              : repos.map((repo, i) => {
                  const key = repo.identity || `${repo.provider}|${repo.host}|${repo.owner}|${repo.repo}`
                  const idText = repo.owner && repo.repo ? `${repo.owner}/${repo.repo}` : "—"
                  const crewText = repo.crew_id
                    ? `crew ${repo.crew_id}`
                    : repo.connected ? "connected"
                    : repo.registered ? "registered"
                    : "—"
                  return h(
                    "div",
                    { key, className: "rc-fleet rc-fade-up", style: { animationDelay: `${Math.min(i, 10) * 35}ms` } },
                    h("span", { className: "rc-mono" }, repo.name),
                    h("span", { className: "rc-mono" }, idText),
                    h(GitBadge, { repo }),
                    h(HealthChip, { health: repo.health }),
                    h("span", { className: "rc-mono" }, crewText),
                    actionCell(repo)
                  )
                })
          )
        )
      : null,
    // the companion's persistent health ledger
    registry.length > 0
      ? h(
          "div",
          { className: "rc-card" },
          h(CardHead, {
            icon: Server,
            title: `Health ledger · ${registry.length}`,
            right: h("button", { className: "rc-btn rc-btn-ghost", style: { padding: "5px 10px" }, onClick: loadRegistry },
              h(RefreshCw, { size: 13 }), "Refresh"),
          }),
          h("div", { className: "rc-ledger rc-row-head" },
            h("span", null, "Project"),
            h("span", null, "Identity"),
            h("span", null, "Provider / host"),
            h("span", null, "Status"),
            h("span", { style: { textAlign: "right" } }, "Last seen")),
          registry.map((e, i) => {
            const stale = e.status === "stale"
            const statusTone = stale ? "stale" : e.status === "registered" ? "ok" : "dim"
            const statusLabel = stale ? "stale" : e.status === "registered" ? "registered" : "seen"
            const idText = e.owner && e.repo ? `${e.owner}/${e.repo}` : e.folder ? e.folder : "—"
            return h(
              "div",
              { key: `${e.identity || e.provider}|${e.host}|${e.owner}|${e.repo}|${i}`, className: "rc-ledger rc-fade-up", style: { animationDelay: `${Math.min(i, 10) * 30}ms` } },
              h("span", { className: "rc-mono" }, e.name || e.repo || e.folder || "—"),
              h("span", { className: "rc-mono" }, idText),
              h("span", { className: "rc-mono" }, e.owner && e.repo ? `${e.provider} · ${e.host}` : "folder"),
              h("span", null,
                h(Chip, { tone: statusTone }, h(Activity, { size: 11 }), statusLabel),
                e.health ? h("span", { style: { marginLeft: 8 } }, h(HealthChip, { health: e.health })) : null),
              h("span", { className: "rc-mono", style: { textAlign: "right", opacity: stale ? .5 : .9 } },
                e.last_seen ? new Date(e.last_seen).toLocaleString() : "—")
            )
          })
        )
      : null,
    // footer hint
    h(
      "div",
      { style: { marginTop: 22, fontSize: 12, color: "#5a6678", display: "flex", gap: 8, alignItems: "center" } },
      h(Users, { size: 13 }),
      "Re-scans are add-only: new folders are tracked, known ones are refreshed, and a folder that vanished is marked stale - its crew is never touched.")
  )
}
