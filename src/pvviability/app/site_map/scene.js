/* Shows the 3D view, and updates it in place so that the camera stays where the user turned it.
   (Streamlit's own chart is made anew after every change.) */

// Plotly remembers the camera in the layout of its first drawing only, and only when the mouse is
// let go inside the picture. So the camera is read from the picture itself before each drawing.
function keepCamera(root, layout) {
  const scene = root._fullLayout?.scene?._scene
  if (root.turned && scene?.camera && layout?.scene) layout.scene.camera = scene.getCamera()
}

export default function ({ data, parentElement }) {
  const root = parentElement.querySelector(".live-scene")
  const figure = JSON.parse(data.figure)
  root.style.height = `${data.height}px`
  root.setAttribute("aria-label", data.alt)
  root.latest = figure
  // Until the user turns the view, it follows what is drawn.
  root.onpointerdown = root.onwheel = event => {
    if (event.target.closest(".gl-container")) root.turned = true
  }
  window.pvviabilityPlotly ??= new Promise(done => { window.pvviabilityPlotlyIsHere = done })
  window.pvviabilityPlotly.then(Plotly => {
    if (root.latest !== figure) return
    keepCamera(root, figure.layout)
    root._transitionData?._frameQueue?.splice(0) // or playback goes on in the new picture
    Plotly.react(root, { data: figure.data, layout: figure.layout, frames: figure.frames ?? [],
      config: { ...data.config, responsive: true } })
    if (root.watched) return
    root.watched = true
    root.on("plotly_beforeplot", () => { keepCamera(root, root.layout) }) // each step in time
  })
  return () => {
    root.latest = null
    window.Plotly?.purge(root)
  }
}
