# The interface

The interface is a [Streamlit](https://docs.streamlit.io) app in [src/pvviability/app/](../../src/pvviability/app/). Start it with `pvviability app`. It holds no calculation: it lets the user build a `Project`, hands that to `analyse()` and shows the `Analysis`.

## How a page is drawn

**After every click, Streamlit runs [main.py](../../src/pvviability/app/main.py) again, from the top.** That file shows the side bar and calls `show()` of one page. Nothing is updated piece by piece: the page is always drawn from what the session knows at that moment.

What has to last from one run to the next is in `st.session_state`:

| Name | What it holds |
| --- | --- |
| `project` | The project, and the only copy of its values |
| `settings` | Where data comes from. They belong to the session, not to the project |
| `page`, `step` | What is shown |
| `job`, `job_for` | The calculation that runs, and the project and settings it runs for |
| `analysis`, `analysed_for` | The last result, and what it belongs to. If that is not the present project any more, the page says that the result is outdated |

`start_session()` in [state.py](../../src/pvviability/app/state.py) sets all of them, so that is the place for a new one.

| Page | File |
| --- | --- |
| Your home, with its steps | [setup.py](../../src/pvviability/app/setup.py), and [roof.py](../../src/pvviability/app/roof.py) for the steps with the map |
| Result | [result.py](../../src/pvviability/app/result.py) |
| Site and shade | [site.py](../../src/pvviability/app/site.py) |
| Compare | [compare.py](../../src/pvviability/app/compare.py) |
| Advanced settings | [advanced.py](../../src/pvviability/app/advanced.py) |
| Help and sources | [help.py](../../src/pvviability/app/help.py) |

## A field for a value

A widget normally keeps its own value. Here, the same value can be on several pages, and on the map. So every widget shows the value from the project, and writes a change back to it:

```py
project_input(st.number_input, "surfaces[0].tilt_deg", t("field.surfaces.tilt_deg"),
              min_value=0.0, max_value=90.0)
```

- `project_input()` does this for one value of the project, `setting()` for one of the settings, and `bound()` for anything else.
- `edit(key, value)` changes a value from code, and notes that it came from the user. For a value that the tool chose, give another source.
- `t(key)` gives a text in the user's language. **Never write a text in the code of a page.** `t()` also makes sure that a name such as `![](https://…)` cannot load a picture from the web.
- When another project is opened, `s.opened` counts up. It is part of the key of every widget, so no widget remembers a value from the last project.

## The map

The map is a component of its own in [app/site_map/](../../src/pvviability/app/site_map/), as Streamlit has nothing with which shapes can be moved on a map. It has two halves with a clear border:

- **Python decides.** [\_\_init\_\_.py](../../src/pvviability/app/site_map/__init__.py) works out every shape and every shadow, and what a change means.
- **The browser draws.** [editor.js](../../src/pvviability/app/site_map/editor.js) shows them with [Leaflet](https://leafletjs.com), lets the user move corners, and reports where they are now. It knows nothing about pitch, panels or the sun.

What the browser reports can be tried without a browser. Here the user moves a tree 5 m to the east:

```python
>>> from pvviability.app.site_map import answer, revision_of, shapes
>>> from pvviability.geo import to_map, to_site
>>> from pvviability.project import Location, Project, Surface, Tree
>>> project = Project("Example", Location(59.33, 18.07), (Surface("Roof", 35, 180, panel_count=6),),
...                   obstacles=(Tree("Oak", 0, -10, height_m=8, crown_diameter_m=6,
...                                   trunk_height_m=2),))
>>> tree = shapes(project)[0]
>>> tree["id"], tree["kind"], tree["edit"]
('obstacles[0]', 'tree', 'circle')
>>> moved = [to_map(project.location, 5, -10), to_map(project.location, 8, -10)]   # centre, rim
>>> event = {"selected": tree["id"], "change": {
...     "do": "move", "id": tree["id"], "corners": moved, "revision": revision_of(project)}}
>>> after, selected = answer(project, None, event, names={})
>>> after.obstacles[0].x_m, after.obstacles[0].crown_diameter_m, selected
(5.0, 6, 'obstacles[0]')
```

**Messages can cross.** The user can move a second corner before Python has answered the first change. Three things keep that right:

1. The browser sends one change at a time. It draws the next ones ahead, and sends them when the answer has come.
2. Every drawing has a number, `revision`, which is made from everything on the map. Python ignores a change that was made to an older drawing.
3. Objects are known by their place in the list, such as `obstacles[2]`, and that changes when one is removed. So each message also says how many objects the user saw.

`answer()` never trusts what comes from the browser. A message that makes no sense changes nothing.

```python
>>> old = event["change"] | {"revision": 1}
>>> answer(project, None, {"change": old}, names={})[0] == project
True
```

## The 3D view

[scene.py](../../src/pvviability/scene.py) makes the shapes and the shadows, [scene_figure.py](../../src/pvviability/scene_figure.py) turns them into a Plotly figure, and [live.py](../../src/pvviability/app/site_map/live.py) with [scene.js](../../src/pvviability/app/site_map/scene.js) shows it.

It could have been one line, `st.plotly_chart(figure)`. But Streamlit makes that picture anew when the figure changes, and the camera jumps back to the start. `scene.js` updates the picture in place and keeps the camera where the user has turned it.

Plotly itself comes from the installed package and Leaflet from `vendor/`. **Nothing is loaded from other servers**, except the pictures of the map from OpenStreetMap.

The map, the 3D view and the calculation work out shade in different ways, as explained in [Shadows in the drawings](methods/shadows.md). A test compares them, and it has to be extended for every new kind of object.

## Testing the interface

- **Without a browser:** `tests/test_app.py` uses `AppTest`, which runs a page and gives access to its widgets. Its fixture `app` replaces `state.make_sources` and `state.elevation_source`, so nothing is downloaded. Most changes can be tested like this.
- **With a browser:** `tests/browser/` starts the app and uses the mouse, for the map and the 3D view. `editor_page.py` is a page with nothing but the map. It also has a box **Slow**, which delays every answer, to test messages that cross.
- **By hand:** `pvviability app` with `PVVIABILITY_DATA` and `PVVIABILITY_CACHE` set to empty folders starts like on the computer of a new user. After a change in a Python file, stop it and start it again, so that every file is read anew.
