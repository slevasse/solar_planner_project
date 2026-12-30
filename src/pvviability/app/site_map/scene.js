/* Shows the 3D view, and updates it in place so that the camera stays where the user turned it.
   (Streamlit's own chart is made anew after every change.) */

export default function ({ data, parentElement }) {
  const root = parentElement.querySelector(".live-scene")
  const figure = JSON.parse(data.figure)
  root.style.height = `${data.height}px`
  root.setAttribute("aria-label", data.alt)
  root.latest = figure
  window.pvviabilityPlotly ??= new Promise(done => { window.pvviabilityPlotlyIsHere = done })
  window.pvviabilityPlotly.then(Plotly => {
    if (root.latest === figure) Plotly.react(root, figure.data, figure.layout, { displaylogo: false, responsive: true })
  })
  return () => {
    root.latest = null
    window.Plotly?.purge(root)
  }
}
