import { useEffect } from 'react'

const motionQuery = '(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)'
const restPosition = 50
const trailTime = 75

function approach(current, target, blend, precision) {
  const next = current + (target - current) * blend
  return Math.abs(target - next) < precision ? target : next
}

function percentage(value, start, size) {
  return size ? Math.max(0, Math.min(100, (value - start) / size * 100)) : restPosition
}

function clearReflection(element) {
  element.style.removeProperty('--reflection-x')
  element.style.removeProperty('--reflection-y')
  element.style.removeProperty('--reflection-strength')
}

export function usePointerReflection(pathname) {
  useEffect(() => {
    const motion = window.matchMedia(motionQuery)
    const reflections = new Map()
    let frame = null
    let lastFrame
    let pointerX
    let pointerY
    let hovered = []
    let listeners

    function animate(now) {
      frame = null
      const elapsed = lastFrame === undefined ? 16 : now - lastFrame
      const blend = 1 - Math.exp(-elapsed / trailTime)
      lastFrame = now
      let moving = false

      // Read geometry before writing styles, including the current hover transforms.
      for (const [element, reflection] of reflections) {
        const active = hovered.includes(element) && element.isConnected
        const box = active ? element.getBoundingClientRect() : null
        const x = box ? percentage(pointerX, box.left, box.width) : restPosition
        const y = box ? percentage(pointerY, box.top, box.height) : restPosition
        const strength = active ? 1 : 0

        const nextX = approach(reflection.x, x, blend, 0.15)
        const nextY = approach(reflection.y, y, blend, 0.15)
        const nextStrength = approach(reflection.strength, strength, blend, 0.005)
        reflection.changed = nextX !== reflection.x || nextY !== reflection.y || nextStrength !== reflection.strength
        reflection.x = nextX
        reflection.y = nextY
        reflection.strength = nextStrength
        moving ||= nextX !== x || nextY !== y || nextStrength !== strength
      }

      for (const [element, { x, y, strength, changed }] of reflections) {
        if (!element.isConnected || (strength === 0 && x === restPosition && y === restPosition)) {
          clearReflection(element)
          reflections.delete(element)
        } else if (changed) {
          element.style.setProperty('--reflection-x', `${x.toFixed(2)}%`)
          element.style.setProperty('--reflection-y', `${y.toFixed(2)}%`)
          element.style.setProperty('--reflection-strength', strength.toFixed(3))
        }
      }

      if (moving) frame = requestAnimationFrame(animate)
      else lastFrame = undefined
    }

    function track(event) {
      if (event.pointerType !== 'mouse' && event.pointerType !== 'pen') return

      const target = event.type === 'pointerout' ? event.relatedTarget : event.target
      const origin = target instanceof Element ? target : null
      const surface = origin?.closest('.hero, .platform-sidebar nav a[aria-current="page"]')
      const next = surface ? [surface] : []
      if (!next.length && !reflections.size) return
      if (event.clientX === pointerX && event.clientY === pointerY &&
          next.length === hovered.length && next.every((element, index) => element === hovered[index])) return

      hovered = next
      pointerX = event.clientX
      pointerY = event.clientY
      for (const element of hovered) {
        if (!reflections.has(element)) {
          reflections.set(element, { x: restPosition, y: restPosition, strength: 0 })
        }
      }

      if (frame === null && reflections.size) frame = requestAnimationFrame(animate)
    }

    function stop() {
      listeners?.abort()
      listeners = undefined
      if (frame !== null) cancelAnimationFrame(frame)
      frame = null
      lastFrame = undefined
      hovered = []
      for (const element of reflections.keys()) clearReflection(element)
      reflections.clear()
    }

    function updateTracking() {
      if (!motion.matches || document.hidden) {
        stop()
      } else if (!listeners) {
        listeners = new AbortController()
        const options = { passive: true, signal: listeners.signal }
        document.addEventListener('pointermove', track, options)
        document.addEventListener('pointerover', track, options)
        document.addEventListener('pointerout', track, options)
      }
    }

    motion.addEventListener('change', updateTracking)
    document.addEventListener('visibilitychange', updateTracking)
    updateTracking()

    return () => {
      stop()
      motion.removeEventListener('change', updateTracking)
      document.removeEventListener('visibilitychange', updateTracking)
    }
  }, [pathname])
}
