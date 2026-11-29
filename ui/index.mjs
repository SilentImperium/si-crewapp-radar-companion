// SI Radar Companion - dashboard page bundle.
//
// Hand-written ESM (no build step): the Kiro Crew host loads this module and
// renders the default-exported component. React and lucide-react are injected
// by the host on window.__kirocrew_modules before the import.
//
// The whole job is one pass: point the app at a folder of local git clones,
// scan it, and onboard every repo at once - registered in the companion's own
// registry, then (when Issue Radar is running) as a connected repo plus a crew.
// Re-scans are add-only: new folders are registered, known ones are skipped,
// and a folder that has vanished is marked stale without ever touching its crew.

import {
  scanFolder,
  registerRepo,
  registerAll,
  getRegistry,
  pickFolder,
} from "./lib.mjs"

const React = window.__kirocrew_modules.react
const { useState, useEffect, useCallback } = React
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
} = window.__kirocrew_modules["lucide-react"]

const MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

// ---------------------------------------------------------------------------
// theme - a <style> block with a scoped `rc-` prefix (radar-companion) so it
// never collides with the host's own CSS. Same deep-space / neon language as the
// rest of the SI companion apps; all motion respects prefers-reduced-motion.

const RC_CSS = `
@keyframes rc-fade-up { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }
@keyframes rc-glow { 0%,100% { box-shadow: 0 0 10px rgba(34,211,238,.18); } 50% { box-shadow: 0 0 26px rgba(34,211,238,.45); } }
@keyframes rc-sweep { 0% { transform: translateX(-120%); } 100% { transform: translateX(320%); } }
.rc-root {
  position: relative; min-height: 100vh; padding: 28px 30px 48px;
  background-color: #05060f;
  background-image:
    radial-gradient(1100px 560px at 20% -6%, rgba(34,211,238,.16), transparent 60%),
    radial-gradient(900px 480px at 90% 2%, rgba(168,85,247,.16), transparent 60%),
    linear-gradient(rgba(34,211,238,.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(34,211,238,.05) 1px, transparent 1px);
  background-size: auto, auto, 44px 44px, 44px 44px;
  color: #e6edf3; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
}
.rc-title { text-shadow: 0 0 10px rgba(34,211,238,.7), 0 0 22px rgba(34,211,238,.35); }
.rc-card {
  background: rgba(13,18,32,.72); border: 1px solid rgba(34,211,238,.22);
  border-radius: 14px; padding: 18px 20px; margin-top: 18px;
  backdrop-filter: blur(6px); transition: border-color .25s ease, box-shadow .25s ease;
}
.rc-card:hover { border-color: rgba(34,211,238,.5); box-shadow: 0 0 24px rgba(34,211,238,.18); }
.rc-input {
  background: rgba(5,8,18,.8); border: 1px solid rgba(34,211,238,.3); border-radius: 10px;
  color: #e6edf3; padding: 10px 12px; font-family: ${MONO}; font-size: 13px; outline: none;
  transition: border-color .2s ease, box-shadow .2s ease;
}
.rc-input:focus { border-color: rgba(34,211,238,.8); box-shadow: 0 0 0 3px rgba(34,211,238,.16); }
.rc-btn {
  display: inline-flex; align-items: center; gap: 7px; cursor: pointer;
  background: linear-gradient(135deg, rgba(34,211,238,.18), rgba(168,85,247,.18));
  border: 1px solid rgba(34,211,238,.4); color: #eafcff; border-radius: 10px;
  padding: 9px 14px; font-size: 13px; font-weight: 600;
  transition: box-shadow .2s ease, transform .15s ease, filter .2s ease;
}
.rc-btn:hover:not(:disabled) { box-shadow: 0 0 18px rgba(34,211,238,.5); transform: translateY(-1px); filter: brightness(1.1); }
.rc-btn:active:not(:disabled) { transform: translateY(0); }
.rc-btn:disabled { opacity: .45; cursor: not-allowed; }
.rc-btn-ghost { background: transparent; border-color: rgba(230,237,243,.18); color: #cbd5e1; }
.rc-chip {
  display: inline-flex; align-items: center; gap: 5px; font-size: 11px; font-weight: 600;
  padding: 3px 9px; border-radius: 999px; border: 1px solid;
}
.rc-row { display: grid; grid-template-columns: 1.4fr 1.6fr 1.1fr 1.3fr auto; gap: 12px; align-items: center;
  padding: 12px 8px; border-bottom: 1px solid rgba(34,211,238,.12); }
.rc-row-head { font-size: 11px; text-transform: uppercase; letter-spacing: .08em; color: #6b7a90; border-bottom: 1px solid rgba(34,211,238,.2); }
.rc-mono { font-family: ${MONO}; font-size: 12px; color: #b6c2d4; }
.rc-banner {
  display: flex; align-items: center; gap: 10px; padding: 12px 16px; margin-top: 18px;
  border-radius: 12px; border: 1px solid rgba(245,158,11,.4);
  background: rgba(245,158,11,.10); color: #fcd9a0; font-size: 13px;
}
.rc-fade-up { animation: rc-fade-up .5s cubic-bezier(.22,1,.36,1) both; }
.rc-sweep { position: relative; overflow: hidden; }
.rc-sweep::after {
  content: ""; position: absolute; inset: 0; width: 40%;
  background: linear-gradient(90deg, transparent, rgba(34,211,238,.14), transparent);
  animation: rc-sweep 3.2s ease-in-out infinite;
}
@media (prefers-reduced-motion: reduce) {
  .rc-fade-up, .rc-sweep::after { animation: none !important; }
  .rc-card, .rc-btn, .rc-input { transition: none !important; }
}
`

function RcStyles() {
  return h("style", null, RC_CSS)
}

// ---------------------------------------------------------------------------
// small bits

function Chip({ tone, children }) {
  const map = {
    ok: { c: "rgba(52,211,153,.5)", bg: "rgba(52,211,153,.12)", t: "#7ff0c0" },
    warn: { c: "rgba(245,158,11,.5)", bg: "rgba(245,158,11,.12)", t: "#fcd9a0" },
    info: { c: "rgba(34,211,238,.5)", bg: "rgba(34,211,238,.12)", t: "#a5f0ff" },
    dim: { c: "rgba(148,163,184,.4)", bg: "rgba(148,163,184,.08)", t: "#94a3b8" },
  }
  const s = map[tone] || map.dim
  return h(
    "span",
    { className: "rc-chip", style: { color: s.t, borderColor: s.c, background: s.bg } },
    children
  )
}

function statusChips(repo) {
  if (repo.crew_id) return h(Chip, { tone: "ok" }, h(CircleCheck, { size: 12 }), "crew ", h("b", null, repo.crew_id))
  if (repo.connected) return h(Chip, { tone: "ok" }, h(CircleCheck, { size: 12 }), "connected")
  if (repo.registered) return h(Chip, { tone: "info" }, h(GitBranch, { size: 12 }), "in registry")
  return h(Chip, { tone: "warn" }, h(Zap, { size: 12 }), "new")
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
      setFlash(`onboarded ${data.registered} of ${(data.results || []).length} repos`)
      setRepos([])
      setScanned(false)
      loadRegistry()
    } catch (e) {
      setError(e.message || String(e))
    } finally {
      setBusy(false)
    }
  }, [folder, loadRegistry])

  const doRegister = useCallback(async (repo) => {
    const key = `${repo.provider}|${repo.host}|${repo.owner}|${repo.repo}`
    setRegBusy((m) => ({ ...m, [key]: true }))
    setError("")
    try {
      await registerRepo(repo)
      loadRegistry()
    } catch (e) {
      setError(`${repo.repo}: ${e.message || String(e)}`)
    } finally {
      setRegBusy((m) => ({ ...m, [key]: false }))
    }
  }, [loadRegistry])

  return h(
    "div",
    { className: "rc-root" },
    h(RcStyles),
    // header
    h(
      "div",
      { style: { display: "flex", alignItems: "center", gap: 14 } },
      h(Radar, { size: 30, color: "#22d3ee" }),
      h(
        "div",
        null,
        h("div", { className: "rc-title", style: { fontSize: 22, fontWeight: 700 } }, "SI Radar Companion"),
        h("div", { style: { fontSize: 12, color: "#8b98ad", marginTop: 2 } },
          "Point it at a folder of clones. Every repo is registered, then on-boarded into Issue Radar as a crew.")
      )
    ),
    // Issue Radar unavailable banner
    radarAvailable === false
      ? h(
          "div",
          { className: "rc-banner" },
          h(CircleAlert, { size: 18, color: "#f59e0b" }),
          h("div", null,
            h("div", { fontWeight: 600 }, "Issue Radar is not available"),
            h("div", { style: { opacity: .85, marginTop: 2 } },
              "Repos are registered in the companion registry only. Enable Issue Radar to create connected repos and crews.")
          )
        )
      : null,
    // controls
    h(
      "div",
      { className: "rc-card", style: { display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" } },
      h(Folder, { size: 18, color: "#22d3ee", style: { flex: "none" } }),
      h("input", {
        className: "rc-input",
        style: { flex: 1, minWidth: 260 },
        placeholder: "Folder of local git clones, e.g. D:\\repos\\my-projects",
        value: folder,
        onChange: (e) => setFolder(e.target.value),
        onKeyDown: (e) => { if (e.key === "Enter") doScan() },
      }),
      h("button", { className: "rc-btn rc-btn-ghost", disabled: picking || busy, onClick: doPick },
        picking ? h(LoaderCircle, { size: 15 }) : h(FolderOpen, { size: 15 }),
        "Browse…"),
      h("button", { className: "rc-btn", disabled: busy || !folder.trim(), onClick: doScan },
        busy ? h(LoaderCircle, { size: 15, className: "" }) : h(RefreshCw, { size: 15 }),
        "Scan"),
      h("button", { className: "rc-btn rc-btn-ghost", disabled: busy || !folder.trim(), onClick: doRegisterAll },
        h(Zap, { size: 15 }),
        "Register all")
    ),
    // flash / error
    flash ? h("div", { style: { marginTop: 14, fontSize: 13, color: "#7ff0c0" } }, h(CircleCheck, { size: 14, style: { verticalAlign: "-2px" } }), " ", flash) : null,
    error ? h("div", { style: { marginTop: 14, fontSize: 13, color: "#fca5a5" } }, h(CircleAlert, { size: 14, style: { verticalAlign: "-2px" } }), " ", error) : null,
    // scan results table
    scanned
      ? h(
          "div",
          { className: "rc-card", style: { marginTop: 18 } },
          h(
            "div",
            { style: { display: "flex", alignItems: "center", gap: 8, marginBottom: 6 } },
            h(ListChecks, { size: 16, color: "#22d3ee" }),
            h("div", { fontWeight: 600, fontSize: 14 }, `${repos.length} clone${repos.length === 1 ? "" : "s"} found`),
            h("div", { style: { flex: 1 } }),
            h(Chip, { tone: radarAvailable ? "ok" : "warn" }, radarAvailable ? "Issue Radar on" : "registry only")
          ),
          h("div", { className: "rc-row rc-row-head" },
            h("span", null, "Folder"),
            h("span", null, "Repository"),
            h("span", null, "Provider / host"),
            h("span", null, "Status"),
            h("span", { style: { textAlign: "right" } }, "Action")),
          repos.length === 0
            ? h("div", { style: { padding: "18px 8px", color: "#8b98ad", fontSize: 13 } },
                "No git clones with an origin remote were found in that folder.")
            : repos.map((repo, i) => {
                const key = `${repo.provider}|${repo.host}|${repo.owner}|${repo.repo}`
                const busyRow = regBusy[key]
                const done = repo.crew_id || repo.connected
                return h(
                  "div",
                  { className: "rc-row rc-fade-up", key, style: { animationDelay: `${Math.min(i, 8) * 40}ms` } },
                  h("span", { className: "rc-mono" }, repo.name),
                  h("span", { className: "rc-mono" }, `${repo.owner}/${repo.repo}`),
                  h("span", { className: "rc-mono" }, `${repo.provider} · ${repo.host}`),
                  statusChips(repo),
                  h("button", {
                    className: "rc-btn",
                    style: { padding: "6px 12px" },
                    disabled: busyRow || done,
                    onClick: () => doRegister(repo),
                  },
                    busyRow ? h(LoaderCircle, { size: 14 }) : done ? h(CircleCheck, { size: 14 }) : h(Zap, { size: 14 }),
                    done ? (repo.crew_id ? `crew ${repo.crew_id}` : "done") : "Register")
                )
              })
        )
      : null,
    // the companion's own registry
    registry.length > 0
      ? h(
          "div",
          { className: "rc-card", style: { marginTop: 18 } },
          h(
            "div",
            { style: { display: "flex", alignItems: "center", gap: 8, marginBottom: 6 } },
            h(GitBranch, { size: 16, color: "#a855f7" }),
            h("div", { fontWeight: 600, fontSize: 14 }, `Companion registry · ${registry.length}`),
            h("div", { style: { flex: 1 } }),
            h("button", { className: "rc-btn rc-btn-ghost", style: { padding: "5px 10px" }, onClick: loadRegistry },
              h(RefreshCw, { size: 13 }), "Refresh")
          ),
          registry.map((e) => {
            const stale = e.status === "stale"
            return h(
              "div",
              { key: `${e.provider}|${e.host}|${e.owner}|${e.repo}`, className: "rc-row" },
              h("span", { className: "rc-mono" }, e.name || e.repo),
              h("span", { className: "rc-mono" }, `${e.owner}/${e.repo}`),
              h("span", { className: "rc-mono" }, `${e.provider} · ${e.host}`),
              h(
                "span",
                null,
                stale
                  ? h(Chip, { tone: "dim" }, h(Activity, { size: 12 }), "stale")
                  : e.connected
                    ? h(Chip, { tone: "ok" }, h(CircleCheck, { size: 12 }), "connected")
                    : h(Chip, { tone: "info" }, h(GitBranch, { size: 12 }), "registered")),
              h("span", { className: "rc-mono", style: { textAlign: "right", opacity: e.crew_id ? 1 : 0.4 } },
                e.crew_id ? `crew ${e.crew_id}` : "no crew")
            )
          })
        )
      : null,
    // footer hint
    h(
      "div",
      { style: { marginTop: 22, fontSize: 12, color: "#5a6678", display: "flex", gap: 8, alignItems: "center" } },
      h(Users, { size: 13 }),
      "Re-scans are add-only: new folders register, known ones are skipped, and a folder that vanished is marked stale - its crew is never touched.")
  )
}
