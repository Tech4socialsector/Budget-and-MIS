import { onBeforeUnmount, onMounted, ref } from 'vue'

// Scales a page's content down (never up) just enough to fit the visible
// height of the app shell's <main>, so a page meant to be seen at a glance
// (Home) never needs a scrollbar, whatever the screen/window size.
//
// Uses CSS `zoom` on the content wrapper rather than the root font size:
// the root size also drives the top bar/sidebar, which must not change,
// and `zoom` re-lays-out the content at the new scale (a smaller zoom gives
// the content more layout width, so it wraps less and gets shorter - not
// linear, hence the bisection below instead of a single height ratio).
//
// Only applied from `minWidth` up (the two-column desktop layout); below
// that the page stays at zoom 1 and scrolls normally (phones/tablets). If
// even `MIN_ZOOM` can't fit, it scrolls rather than becoming unreadable.
const MIN_ZOOM = 0.6
const FIT_SLACK_PX = 2

export function useFitToViewport({ minWidth = 1024 } = {}) {
  const el = ref(null)
  const zoom = ref(1)
  let observer = null
  let frame = 0

  function available(main) {
    const style = getComputedStyle(main)
    return main.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom) - FIT_SLACK_PX
  }

  function fit() {
    const node = el.value
    const main = node?.closest('main')
    if (!node || !main) return
    const apply = (z) => {
      node.style.zoom = z === 1 ? '' : String(z)
    }
    let result = 1
    if (window.innerWidth >= minWidth) {
      const target = available(main)
      const heightAt = (z) => {
        apply(z)
        return node.getBoundingClientRect().height
      }
      if (heightAt(1) > target) {
        let lo = MIN_ZOOM
        let hi = 1
        if (heightAt(lo) > target) {
          result = lo
        } else {
          for (let i = 0; i < 7; i++) {
            const mid = (lo + hi) / 2
            if (heightAt(mid) <= target) lo = mid
            else hi = mid
          }
          result = Math.floor(lo * 1000) / 1000
        }
      }
    }
    apply(result)
    zoom.value = result
  }

  function schedule() {
    cancelAnimationFrame(frame)
    frame = requestAnimationFrame(fit)
  }

  onMounted(() => {
    schedule()
    window.addEventListener('resize', schedule)
    // Content height changes as data loads (tiles, overview cards).
    if (typeof ResizeObserver !== 'undefined' && el.value) {
      observer = new ResizeObserver(schedule)
      observer.observe(el.value)
    }
  })

  onBeforeUnmount(() => {
    cancelAnimationFrame(frame)
    window.removeEventListener('resize', schedule)
    observer?.disconnect()
  })

  return { el, zoom }
}
