# Trees, buildings and forests

What stands to the south, east and west of the panels takes sunlight. Draw what is higher than the lowest panel. Something ten times as far away as it is high above the panels only hides the sun when it stands below 6°, so you can leave out what is farther away than that. Hills and mountains are [found automatically](mountains.md).

You draw on the map in the steps **Roof** and **Size**. The buttons are above it.

| Button | For | How |
| --- | --- | --- |
| **Building** | A house, a garage, a chimney | Click where it stands, then drag the corners |
| **Tree** | A single tree | Click where it stands, then enter the height and the width of the crown |
| **Forest** | Many trees together | Click the corners one by one. End on the first corner |
| **Other shape** | A building with another form | The same |

## How high is it?

The height matters most. Measure it with a shadow: on a sunny day, measure how long the shadow of the tree is on level ground. Click the tree on the map, open **Measure a height from its shadow**, and enter the length and the time. The tool knows where the sun stood.

## Fetch buildings and forests

Beside the map, choose a distance from 50 to 500 m. The outlines come from OpenStreetMap.

![A slider for the distance, and the buttons Show buildings, Create all buildings and Create forests](../../images/app/surroundings.png)

- **Create all buildings** makes every building within the distance give shade. Many have no known height and get 5 m, so **check the nearest ones**. If you have not drawn your house, the building at the centre is left for you: say below the map whether it is your house or a neighbour's.
- **Create forests** does the same for forests. OpenStreetMap rarely knows how tall the trees are, so most forests get 20 m. If it does not know the kind of tree either, the forest counts as one that loses its leaves in winter. **Correct this for the nearest forests.**

What you have drawn already is not created twice. What you moved does not come back at its old place. If you do not like the outcome, one button removes all created buildings, and another all created forests.

A building that would cover your house is not created. This happens when OpenStreetMap has one outline for a whole row of houses. If a part beside yours is higher than your roof, draw that part.

## Trees and light

A tree lets some light through: 20% with leaves, 60% when it is bare, and 10% if it is evergreen. You can change this for each tree, also for each month.

A tree can grow. Click it, and enter its **Growth per year**. Only the verdict counts this, and not the energy.

**A forest is one object:** an outline, a height above the ground, and how fast the light fades in it. The farther the light goes through the trees, the less is left:

| Way through the trees | With leaves | Bare | Evergreen |
| --- | --- | --- | --- |
| 10 m | 45% | 78% | 32% |
| 40 m | 4% | 37% | 1% |

So a thin strip of trees gives a light shade, and a deep forest nearly a full one. Draw single trees where one tree matters. Around the house that you drew, 5 m always stay free of forest.

:::{admonition} How sure is this?
No measurement was found of how light fades in a forest beside a house, so these numbers are an assumption. If a forest stands to the south of your panels, compare its shadow on the map with the real one, and try other values. [Light through forests](../../develop/methods/forests.md) explains the method.
:::

## See the shade through a day

Open **Site and shade** to follow the shadows. Press **Play**, or drag the time.

![A house on a slope beside a large forest, with the shade of the forest on the ground, and a slider for the time](../../images/app/forest.png)

All obstacles are also in a table there, **All obstacles as a table**. Positions are in metres from the place you chose: east and north are positive, west and south negative.
