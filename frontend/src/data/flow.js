import { ref } from 'vue'
import { call } from 'frappe-ui'

// Frappe Flow's launcher (frappe/flow/launcher.py) adds its script to
// /budget-mis pages only for users who may use Flow (System Manager or the
// "Flow User" role) once Flow is set up, and the script defines
// window.flow. So window.flow existing is the permission check: no Flow
// button shows for anyone else. The script is deferred, so check again
// once the page has loaded.
export const flowAvailable = ref(false)

function detect() {
  flowAvailable.value = typeof window !== 'undefined' && !!window.flow
}
detect()
if (typeof window !== 'undefined') {
  window.addEventListener('load', detect)
  setTimeout(detect, 1500)
}

// The Flow agent is named after Master Settings' "Assistant Name" (the same name Budi
// shows), so the labels and the agent to open both come from get_assistant_config. Not
// cache-keyed on purpose: an admin can rename it any time. Until it loads (or if it
// fails) the labels say "Budget Analyst" and the default agent name is used.
export const flowName = ref('Budget Analyst')
let flowAgent = 'budget_mis/Budget Analyst'
let configLoad = null

function loadFlowConfig() {
  if (!configLoad) {
    configLoad = call('budget_mis.ai.assistant.get_assistant_config')
      .then((config) => {
        if (config?.flow_name) flowName.value = config.flow_name
        if (config?.flow_agent) flowAgent = config.flow_agent
      })
      .catch(() => {
        configLoad = null // try again on the next open
      })
  }
  return configLoad
}
loadFlowConfig()

// One remembered chat per agent: a renamed agent is a different one, and its chats
// can't be opened on the old.
const sessionKey = () => `budget-mis:flow-session:${flowAgent}`

// Opens Flow's chat panel beside the page, on a chat with the agent: the one started
// from here before (remembered in this browser), else a new one. If the agent isn't on
// this site, the panel opens on Flow's default.
export async function openFlow() {
  if (!window.flow) return
  await loadFlowConfig()
  let session = null
  try {
    session = localStorage.getItem(sessionKey())
  } catch {
    /* storage blocked: start a new chat */
  }
  if (!session) {
    try {
      const created = await call('frappe.flow.api.api.create_session', { agent: flowAgent, title: flowName.value })
      session = created?.name || null
      if (session) {
        try {
          localStorage.setItem(sessionKey(), session)
        } catch {
          /* not remembered: fine */
        }
      }
    } catch {
      session = null
    }
  }
  window.flow.open(session ? { session } : {})
}

// Click outside the panel closes it. Flow's launcher script (frappe/public/js/flow_launcher.bundle.js)
// only exposes window.flow.toggle()/open(), with no "is it open" or "close", so this reads the
// open state from the launcher's own <flow-launcher> shadow DOM (`.panel` is `inert` while
// closed) and closes it with toggle(). Clicks that must NOT close it: inside the panel itself,
// on the Flow open buttons (they call openFlow, which would just reopen it), and inside
// dialogs/menus/popovers (including the command palette, which can open Flow itself).
function flowPanelOpen() {
  const panel = document.querySelector('flow-launcher')?.shadowRoot?.querySelector('.panel')
  return !!panel && !panel.inert
}

const KEEP_OPEN_SELECTOR = [
  '[aria-label="Open Flow"]',
  '[data-flow-toggle]',
  '[data-flow-keep-open]',
  '[role="dialog"]',
  '[role="menu"]',
  '[role="listbox"]',
  '[role="tooltip"]',
  '[data-headlessui-state]',
  '[data-radix-popper-content-wrapper]',
].join(',')

// Browser extensions such as Grammarly inject their own overlay elements (its "G" button,
// suggestion cards: <grammarly-extension>, <grammarly-popups>, ...) into the page. They
// sit outside the panel, so a click on one is not a click on the page.
const isExtensionOverlay = (el) => el.localName.startsWith('grammarly-')

function closeFlowOnOutsideClick(event) {
  if (event.button !== 0 || !window.flow || !flowPanelOpen()) return
  const path = event.composedPath()
  if (path.some((el) => el instanceof Element && (el.localName === 'flow-launcher' || isExtensionOverlay(el) || el.matches?.(KEEP_OPEN_SELECTOR)))) return
  window.flow.toggle()
}

if (typeof window !== 'undefined') {
  // capture phase: runs even where a page handler stops propagation
  document.addEventListener('pointerdown', closeFlowOnOutsideClick, true)
}

// Start over with a fresh chat next time.
export function forgetFlowSession() {
  try {
    localStorage.removeItem(sessionKey())
  } catch {
    /* nothing to forget */
  }
}
