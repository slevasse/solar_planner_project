/* Draws the site on a map and reports what the user moves, adds or removes.
   Python sends the shapes and the shadows, and decides what a change means. This script only
   moves corners. It works in metres from the site origin, with the scale that Python sends. */

const MOST_ZOOM = 22
const TILE_ZOOM = 19 // OpenStreetMap has no pictures beyond this, so they are enlarged
const LEAST_M = 0.3
const TURN_PX = 34
const STEP_M = 0.1
const MANY = 30 // objects. With more, their names would cover the map
const MOST_HANDLES = 80 // corners. A shape with more can only be moved as a whole
const OUTLINED = ["shape", "forest"] // drawn corner by corner
const AROUND_M = 60 // the first view shows the house and what is this near

const LOOK = {
  outline: { color: "#5c5c5c", fillColor: "#8d8d8d", fillOpacity: 0.25, weight: 2, dashArray: "5 4" },
  house: { color: "#7a4a1e", fillColor: "#ecd3b4", fillOpacity: 0.75, weight: 3 },
  building: { color: "#4a4a4a", fillColor: "url(#lines)", fillOpacity: 1, weight: 2 },
  tree: { color: "#1f6b2c", fillColor: "url(#dots)", fillOpacity: 1, weight: 2 },
  shape: { color: "#6a3d85", fillColor: "url(#crosses)", fillOpacity: 1, weight: 2 },
  forest: { color: "#2f5d2a", fillColor: "url(#forest)", fillOpacity: 1, weight: 2 },
  surface: { color: "#0b3d91", fillColor: "url(#panels)", fillOpacity: 1, weight: 2 },
}
const PATTERNS = `
  <pattern id="lines" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <rect width="8" height="8" fill="#d6d6d6" fill-opacity=".7"/><path d="M0 0V8" stroke="#4a4a4a" stroke-width="2"/></pattern>
  <pattern id="dots" width="9" height="9" patternUnits="userSpaceOnUse">
    <rect width="9" height="9" fill="#bfe3c1" fill-opacity=".7"/><circle cx="4.5" cy="4.5" r="1.7" fill="#1f6b2c"/></pattern>
  <pattern id="forest" width="14" height="14" patternUnits="userSpaceOnUse">
    <rect width="14" height="14" fill="#a9cf9b" fill-opacity=".55"/><path d="M4 2l3 7H1zM11 7l3 7H8z" fill="#2f5d2a" fill-opacity=".8"/></pattern>
  <pattern id="crosses" width="10" height="10" patternUnits="userSpaceOnUse">
    <rect width="10" height="10" fill="#e6d5ef" fill-opacity=".7"/><path d="M2 2l6 6M8 2l-6 6" stroke="#6a3d85" stroke-width="1.3"/></pattern>
  <pattern id="panels" width="7" height="11" patternUnits="userSpaceOnUse">
    <rect width="7" height="11" fill="#2e6ebe" fill-opacity=".85"/><path d="M0 0H7M0 0V11" stroke="#fff" stroke-width="1"/></pattern>`

const middle = points => [0, 1].map(i => points.reduce((sum, p) => sum + p[i], 0) / points.length)
const add = (p, q, times = 1) => [p[0] + times * q[0], p[1] + times * q[1]]
const between = (p, q) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]
const long = p => Math.hypot(p[0], p[1])
const compass = p => (Math.atan2(p[0], p[1]) * 180 / Math.PI + 360) % 360

function element(tag, className, text) {
  const made = document.createElement(tag)
  if (className) made.className = className
  if (text) made.textContent = text // never as HTML: names come from project files
  return made
}

class Editor {
  constructor(root) {
    this.root = root
    this.tools = element("div", "tools")
    this.tools.setAttribute("role", "toolbar")
    this.hint = element("div", "hint")
    this.hint.setAttribute("aria-live", "polite")
    this.frame = element("div", "map")
    this.sun = element("div", "sun")
    root.replaceChildren(this.tools, this.frame, this.hint)
    this.map = L.map(this.frame, { maxZoom: MOST_ZOOM, zoomSnap: 0.5, doubleClickZoom: false })
    this.map.attributionControl.setPrefix(false)
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: MOST_ZOOM, maxNativeZoom: TILE_ZOOM,
      attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>',
    }).addTo(this.map)
    this.map.createPane("shadows").style.zIndex = 390
    this.drawn = L.layerGroup().addTo(this.map)
    this.sketch = L.layerGroup().addTo(this.map)
    const corner = L.control({ position: "bottomleft" })
    corner.onAdd = () => this.sun
    corner.addTo(this.map)
    this.map.on("click", e => this.clicked(this.metres(e.latlng)))
    this.map.on("zoomend", () => {
      if (this.shapes && !this.gesture) this.draw() // the first view is set before anything can be drawn
    })
    root.addEventListener("keydown", e => this.key(e))
    this.watch = new ResizeObserver(() => this.map.invalidateSize({ animate: false }))
    this.watch.observe(this.frame)
    this.waiting = false // for the answer to the last change
    this.sent = null // that change
    this.queue = [] // changes made in the meantime, sent one by one
  }

  remove() {
    this.watch.disconnect()
    this.map.remove()
  }

  metres(latlng) {
    const [lat, lon] = this.data.origin, [north, east] = this.data.scale
    return [(latlng.lng - lon) * east, (latlng.lat - lat) * north]
  }

  onMap([x, y]) {
    const [lat, lon] = this.data.origin, [north, east] = this.data.scale
    return [lat + y / north, lon + x / east]
  }

  show(data) {
    const old = this.data
    this.data = data
    this.frame.style.height = `${data.height}px`
    if (!old || String(old.origin) !== String(data.origin)) {
      this.queue = [] // they were meant for another site
      this.map.invalidateSize({ animate: false })
      const mine = data.shapes.filter(s => s.kind === "house" || s.kind === "surface")
      const close = s => s.corners.some(([lat, lng]) => long(this.metres({ lat, lng })) < AROUND_M)
      const corners = (mine.length ? [...mine, ...data.shapes.filter(close)] : data.shapes).flatMap(s => s.kind === "outline" && mine.length ? [] : s.corners)
      if (corners.length) this.map.fitBounds(L.latLngBounds(corners).pad(0.4), { maxZoom: 21, animate: false })
      else this.map.setView(data.origin, 20, { animate: false })
    }
    const gone = this.expectedIn && Object.keys(data.counts).some(group => data.counts[group] < this.expectedIn[group])
    if (this.expected === undefined || this.expected === data.selected || gone) {
      this.selected = data.selected
      this.expected = this.expectedIn = undefined
      this.unsent = false
    }
    this.toolbar()
    this.waiting = false
    this.sent = null
    if (!this.gesture) this.draw() // else it draws when the hand lets go
    if (this.queue.length) {
      const next = this.queue.shift()
      this.change(next, next.seen)
    } else if (this.unsent && !this.gesture) {
      this.unsent = false
      this.send({ selected: this.selected, seen: this.expectedIn })
    }
  }

  // Talking to Python

  /* seen has the number of objects in the drawing that the user acted on. After a removal the
     objects are numbered anew, and Python then ignores what was meant for the old numbers. */
  change(what, seen = this.data.counts) {
    what = { ...what, seen }
    if (this.waiting) {
      if (what.do !== "add" && this.removing()) return this.draw() // its number will mean another object
      const last = this.queue.at(-1)
      if (what.do === "move" && last?.do === "move" && last.id === what.id) this.queue.pop()
      this.queue.push(what)
      return
    }
    this.waiting = true
    this.sent = what
    if (what.do !== "move") this.expected = undefined
    const corners = (what.corners || []).map(p => this.onMap(p))
    this.send({ change: { ...what, corners, revision: this.data.revision }, selected: this.selected, seen })
  }

  removing() {
    return [this.sent, ...this.queue].some(what => what?.do === "remove")
  }

  /* Draw a move that Python does not know yet, so that the next step starts from there. */
  ahead({ do: act, id, corners, seen }) {
    const shape = act === "move" && this.shapes.find(s => s.id === id)
    if (!shape || Object.keys(seen).some(group => this.data.counts[group] < seen[group])) return
    const way = add(corners[0], shape.at[0], -1)
    const whole = corners.length === shape.at.length && corners.every((p, k) => long(add(add(p, shape.at[k], -1), way, -1)) < 0.001)
    if (whole) shape.moved = way
    this.place(shape, corners, whole ? p => add(p, way) : null)
  }

  select(id, seen = this.data.counts) {
    if (id === this.selected || this.removing()) return
    this.selected = this.expected = id
    this.expectedIn = seen
    this.draw()
    this.toolbar()
    if (this.waiting) this.unsent = true // a second message could push out the first
    else this.send({ selected: id, seen })
  }

  // Tools

  toolbar() {
    const t = this.data.texts
    const focused = this.root.getRootNode().activeElement?.dataset?.tool
    this.tools.setAttribute("aria-label", t.tools)
    this.tools.replaceChildren(...["house", "building", "tree", "forest", "shape"].map(kind => {
      const button = element("button", `tool ${kind}`, t[kind])
      button.type = "button"
      button.dataset.tool = kind
      button.setAttribute("aria-pressed", String(this.adding === kind))
      button.onclick = () => this.start(this.adding === kind ? null : kind)
      return button
    }))
    const gone = element("button", "tool", t.remove)
    gone.type = "button"
    gone.dataset.tool = "remove"
    gone.disabled = !this.selected || this.selected.startsWith("outline")
    gone.onclick = () => this.change({ do: "remove", id: this.selected })
    this.tools.append(gone)
    if (focused) this.tools.querySelector(`[data-tool=${focused}]`)?.focus()
    this.say()
  }

  say(text) {
    const t = this.data.texts
    this.hint.textContent = text || (this.adding ? t[OUTLINED.includes(this.adding) ? "hint_shape" : "hint_add"]
      : !this.selected ? t.hint : this.selected.startsWith("outline") ? t.hint_outline : t.hint_selected)
  }

  start(kind) {
    this.adding = kind
    this.corners = []
    this.sketch.clearLayers()
    this.root.classList.toggle("adding", Boolean(kind))
    this.toolbar()
  }

  clicked(point) {
    if (!this.adding) return this.select(null)
    if (!OUTLINED.includes(this.adding)) return this.finish([point])
    const near = p => this.map.latLngToContainerPoint(this.onMap(p))
      .distanceTo(this.map.latLngToContainerPoint(this.onMap(point))) < 12
    if (this.corners.length > 2 && near(this.corners[0])) return this.finish(this.corners)
    if (this.corners.length && near(this.corners.at(-1))) return
    this.corners.push(point)
    this.sketch.clearLayers()
    L.polyline(this.corners.map(p => this.onMap(p)), { ...LOOK[this.adding], fill: false, interactive: false }).addTo(this.sketch)
    this.corners.forEach(p => L.circleMarker(this.onMap(p), { ...LOOK[this.adding], fillColor: "#fff", radius: 5, interactive: false }).addTo(this.sketch))
  }

  finish(corners) {
    const kind = this.adding
    this.start(null)
    this.change({ do: "add", kind, corners })
  }

  key(e) {
    if (e.key === "Escape" && this.adding) return this.start(null)
    if (this.adding && e.key === "Enter" && !e.target.dataset?.tool) {
      e.preventDefault()
      if (!OUTLINED.includes(this.adding)) return this.finish([this.metres(this.map.getCenter())])
      if (this.corners.length > 2) return this.finish(this.corners)
      return
    }
    const shape = e.target.shape
    if (!shape) return
    if (e.key === "Enter" || e.key === " ") this.select(shape.id)
    else if (shape.edit === "none") return
    else if ((e.key === "Delete" || e.key === "Backspace") && shape.id === this.selected) this.change({ do: "remove", id: shape.id })
    else if (e.key.startsWith("Arrow") && shape.id === this.selected) {
      const far = e.shiftKey ? 10 * STEP_M : STEP_M
      const way = { ArrowUp: [0, far], ArrowDown: [0, -far], ArrowLeft: [-far, 0], ArrowRight: [far, 0] }[e.key]
      shape.at = shape.at.map(p => add(p, way))
      shape.moved = add(shape.moved || [0, 0], way)
      this.place(shape, shape.at, p => add(p, shape.moved))
      this.change({ do: "move", id: shape.id, corners: shape.at })
    } else return
    e.preventDefault()
    e.stopPropagation()
  }

  // Drawing

  draw() {
    const focused = this.root.getRootNode().activeElement?.shape?.id
    this.drawn.clearLayers()
    const { sun, shapes } = this.data
    for (const cast of sun.shapes) {
      L.polygon(cast.rings.map(ring => [ring]), {
        pane: "shadows", stroke: false, fillColor: "#1c2430", fillOpacity: 0.38 * cast.strength,
        fillRule: "nonzero", smoothFactor: 0, interactive: false, className: "shadow",
      }).addTo(this.drawn)
    }
    this.shapes = shapes.map(s => ({ ...s, seen: this.data.counts, at: s.corners.map(([lat, lng]) => this.metres({ lat, lng })) }))
    for (const shape of this.shapes) this.drawShape(shape)
    for (const what of [this.sent, ...this.queue]) if (what) this.ahead(what)
    this.patterns()
    const chosen = this.shapes.find(s => s.id === this.selected)
    if (chosen) this.handles(chosen)
    this.drawSun(sun)
    if (focused) this.shapes.find(s => s.id === focused)?.layer.getElement()?.focus({ preventScroll: true })
  }

  drawShape(shape) {
    const chosen = shape.id === this.selected
    const look = { ...LOOK[shape.kind], smoothFactor: 0, className: `item ${shape.kind}` }
    if (chosen) Object.assign(look, { color: "#c2185b", weight: 4 })
    shape.layer = shape.edit === "circle" ? L.circleMarker([0, 0], look) : L.polygon([[0, 0]], look)
    shape.details = (shape.lines || []).map(line => {
      const at = line.map(([lat, lng]) => this.metres({ lat, lng }))
      return { at, layer: L.polyline([[0, 0]], { color: LOOK[shape.kind].color, weight: 1, interactive: false, smoothFactor: 0 }) }
    })
    if (shape.arrow) {
      const [from, to] = shape.arrow.map(([lat, lng]) => this.metres({ lat, lng }))
      const back = [from[0] - to[0], from[1] - to[1]], side = [-back[1], back[0]]
      const head = [add(add(to, back, 0.3), side, 0.18), to, add(add(to, back, 0.3), side, -0.18)]
      for (const [color, weight] of [["#fff", 7], ["#d35400", 3.5]]) {
        for (const at of [[from, to], head]) shape.details.push({ at, layer: L.polyline([[0, 0]], { color, weight, interactive: false, smoothFactor: 0, className: "arrow" }) })
      }
    }
    shape.gaps = (shape.holes || []).map(hole => hole.map(([lat, lng]) => this.metres({ lat, lng })))
    this.place(shape, shape.at)
    shape.layer.addTo(this.drawn)
    shape.details.forEach(d => d.layer.addTo(this.drawn))
    // The names of panels are long, and would cover each other.
    const always = (shape.kind !== "surface" && shape.kind !== "outline" && this.shapes.length <= MANY) || chosen
    shape.layer.bindTooltip(element("span", "", shape.name), { permanent: always, direction: "center", className: "name", interactive: false })
    const node = shape.layer.getElement()
    node.shape = shape
    node.dataset.id = shape.id
    node.setAttribute("tabindex", "0")
    node.setAttribute("role", "button")
    node.setAttribute("aria-pressed", String(chosen))
    node.setAttribute("aria-label", `${this.data.texts[shape.kind]}: ${shape.name}`)
    shape.layer.on("click", e => {
      L.DomEvent.stopPropagation(e)
      this.select(shape.id, shape.seen)
      node.focus({ preventScroll: true })
    })
    if (chosen && shape.edit !== "none") {
      node.classList.add("chosen")
      this.hold(node, start => {
        const from = shape.at
        return point => {
          const way = [point[0] - start[0], point[1] - start[1]]
          this.place(shape, from.map(p => add(p, way)), p => add(p, way))
        }
      }, shape)
    }
  }

  place(shape, at, along) {
    shape.at = at
    if (shape.edit === "circle") {
      shape.layer.setLatLng(this.onMap(at[0]))
      shape.layer.setRadius(this.pixels(at[0], at[1]))
    } else shape.layer.setLatLngs([at, ...shape.gaps.map(gap => along ? gap.map(along) : gap)].map(ring => ring.map(p => this.onMap(p))))
    for (const detail of shape.details) {
      if (along === null) detail.layer.remove()
      else detail.layer.setLatLngs(detail.at.map(p => this.onMap(along ? along(p) : p)))
    }
    if (shape.layer.getTooltip()) shape.layer.getTooltip().setLatLng(this.onMap(shape.edit === "circle" ? at[0] : middle(at)))
    this.moveHandles?.()
  }

  pixels(p, q) {
    return this.map.latLngToLayerPoint(this.onMap(p)).distanceTo(this.map.latLngToLayerPoint(this.onMap(q)))
  }

  patterns() {
    const svg = this.map.getPane("overlayPane").querySelector("svg")
    if (!svg || svg.querySelector("defs")) return
    const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs")
    defs.innerHTML = PATTERNS
    svg.prepend(defs)
  }

  drawSun(sun) {
    const t = this.data.texts
    const arrow = element("span", "way", sun.hidden ? "⛰" : sun.elevation > 0 ? "↑" : "☾")
    arrow.setAttribute("aria-hidden", "true")
    // The arrow points at the sun. Shadows fall the other way.
    if (sun.elevation > 0 && !sun.hidden) arrow.style.transform = `rotate(${sun.azimuth}deg)`
    this.sun.replaceChildren(arrow, element("span", "", sun.hidden ? t.hidden : sun.elevation > 0 ? t.sun : t.night))
    this.frame.classList.toggle("hidden-sun", Boolean(sun.hidden))
  }

  // Handles

  handles(shape) {
    const made = []
    const handle = (kind, where, begin) => {
      const marker = L.marker([0, 0], { icon: L.divIcon({ className: `handle ${kind}`, iconSize: [24, 24] }), keyboard: false, zIndexOffset: 1000 })
      marker.addTo(this.drawn)
      made.push(() => marker.setLatLng(this.onMap(where())))
      this.hold(marker.getElement(), begin, shape)
    }
    this.moveHandles = () => made.forEach(move => move())
    if (shape.edit === "box") {
      for (let k = 0; k < 4; k++) handle("size", () => shape.at[k], () => this.resize(shape, k))
    } else if (shape.edit === "circle") {
      handle("size", () => shape.at[1], () => point => {
        const far = Math.max(LEAST_M, long(add(point, shape.at[0], -1)))
        this.place(shape, [shape.at[0], add(shape.at[0], [far, 0])], null)
      })
    } else if (shape.edit === "polygon" && shape.at.length <= MOST_HANDLES) {
      shape.at.forEach((_, k) => handle("size", () => shape.at[k], () => point =>
        this.place(shape, shape.at.map((p, i) => i === k ? point : p), null)))
      if (shape.at.length < 40) shape.at.forEach((_, k) => handle("extra", () => between(shape.at[k], shape.at[(k + 1) % shape.at.length]), () => {
        const from = shape.at
        this.moveHandles = null // the corners are numbered anew when Python answers
        return point => this.place(shape, [...from.slice(0, k + 1), point, ...from.slice(k + 1)], null)
      }))
    }
    if (shape.edit === "box" || shape.edit === "turn") {
      const front = () => shape.edit === "box" ? between(shape.at[2], shape.at[3]) : between(shape.at[0], shape.at[1])
      const outside = () => {
        const centre = middle(shape.at), way = add(front(), centre, -1)
        const far = long(way) || 1
        return add(front(), way, TURN_PX / Math.max(this.pixels(centre, add(centre, [1, 0])), 0.01) / far)
      }
      handle("turn", outside, () => {
        const from = shape.at, centre = middle(from), first = compass(add(front(), centre, -1))
        return point => {
          const angle = (Math.round(compass(add(point, centre, -1))) - first) * Math.PI / 180
          const turn = ([x, y]) => {
            const [u, v] = [x - centre[0], y - centre[1]]
            return [centre[0] + u * Math.cos(angle) + v * Math.sin(angle), centre[1] - u * Math.sin(angle) + v * Math.cos(angle)]
          }
          this.place(shape, from.map(turn), turn)
        }
      })
    }
    this.moveHandles()
  }

  resize(shape, k) {
    const from = shape.at, fixed = from[(k + 2) % 4]
    const across = add(from[1], from[0], -1), along = add(from[3], from[0], -1)
    const u = across.map(v => v / long(across)), v = along.map(w => w / long(along))
    const right = k === 1 || k === 2 ? 1 : -1, ahead = k > 1 ? 1 : -1
    return point => {
      const to = add(point, fixed, -1)
      const width = Math.max(LEAST_M, right * (to[0] * u[0] + to[1] * u[1]))
      const length = Math.max(LEAST_M, ahead * (to[0] * v[0] + to[1] * v[1]))
      const low = add(add(fixed, u, right > 0 ? 0 : -width), v, ahead > 0 ? 0 : -length)
      this.place(shape, [low, add(low, u, width), add(add(low, u, width), v, length), add(low, v, length)], null)
    }
  }

  /* Follow the pointer from the moment it is pressed on a node until it is let go. */
  hold(node, begin, shape) {
    L.DomEvent.disableClickPropagation(node)
    node.addEventListener("pointerdown", down => {
      if (down.button !== 0 || this.gesture) return
      down.preventDefault()
      const first = this.metres(this.map.mouseEventToLatLng(down))
      const follow = begin(first)
      let moved = false
      this.gesture = true
      node.setPointerCapture(down.pointerId)
      const move = e => {
        if (!moved && Math.hypot(e.clientX - down.clientX, e.clientY - down.clientY) < 3) return
        moved = true
        follow(this.metres(this.map.mouseEventToLatLng(e)))
        this.say(this.measure(shape))
      }
      const stop = e => {
        node.removeEventListener("pointermove", move)
        node.removeEventListener("pointerup", stop)
        node.removeEventListener("pointercancel", stop)
        this.gesture = false
        this.say()
        if (moved && e.type === "pointerup") this.change({ do: "move", id: shape.id, corners: shape.at }, shape.seen)
        else this.draw()
      }
      node.addEventListener("pointermove", move)
      node.addEventListener("pointerup", stop)
      node.addEventListener("pointercancel", stop)
    })
  }

  measure(shape) {
    const write = (value, decimals = 1) => value.toLocaleString(this.data.language, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
    const at = shape.at
    if (shape.edit === "circle") return `⌀ ${write(2 * long(add(at[1], at[0], -1)))} m`
    if (shape.edit === "box") {
      const along = add(at[3], at[0], -1)
      return `${write(long(along))} × ${write(long(add(at[1], at[0], -1)))} m, ${write(compass(along), 0)}°`
    }
    if (shape.edit === "turn") return `${write(compass(add(at[0], at[3], -1)), 0)}°`
    return ""
  }
}

const editors = new WeakMap()

export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector(".site-map")
  if (!editors.has(root)) editors.set(root, new Editor(root))
  const editor = editors.get(root)
  editor.send = event => setTriggerValue("event", event)
  editor.show(data)
  return () => {
    editor.remove()
    editors.delete(root)
  }
}
