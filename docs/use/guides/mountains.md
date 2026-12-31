# Hills and mountains

You do not need to do anything. The tool fetches the heights of the land around the place, and calculates when hills and mountains hide the sun. The heights were measured by satellite (Copernicus).

## See it

While the sun is behind a mountain, the map and the 3D view are drawn in shade, and say so. Below the time, you can read from when to when the sun gets over the mountains on that day.

Under **Site and shade**, **Landscape** shows the land for 5, 10 or 20 km to each side, with the moving shadows of the mountains.

![A valley in 3D, with lines and numbers for the height, the house in the middle, and the path of the sun](../../images/app/landscape.png)

The lines join places of the same height, and the numbers are metres above sea level. The yellow line is the path of the sun.

## How far the tool looks

**Distance for hills and mountains (km)** under **Site and shade** sets how far away the land can hide the sun, from 1 to 100 km. The normal 60 km is enough nearly everywhere. The line below it says how much the outer half adds. If that is nearly nothing, a longer distance changes nothing.

## The ground at the house

The ground follows the terrain, which is known in cells of 30 m. Close to the house, it is drawn as an even slope, so your garden can look different.

**New objects stand on the ground,** at the lowest point under them, so that their walls reach it on every side. A height that you type yourself stays. For a project from an older version, press **Set heights from the terrain** once. This can change the shade.

:::{admonition} How sure is this?
The satellite sees the top of what stands there, so the heights contain a part of the trees and houses. A hill nearby or the ground under a forest can be some metres too high. For mountains some kilometres away, this does not matter. [Hills and mountains](../../develop/methods/mountains.md) explains the method.
:::

If you know the horizon better, for example from a surveyor, write it under **Site and shade**, **Hills and mountains**. The field there explains how.
