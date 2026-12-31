# User guide

This tool estimates whether solar panels on your house are worth what they cost. It takes about 15 minutes if you have your electricity bill and a quote at hand. It is an estimate, not financial advice.

## Start the tool

1. Download the project as a zip file and unpack it.
2. Open the `start` folder and start the file for your computer:
   - **Windows:** double-click `start-windows.bat`. If Windows warns about an unknown program, choose "More info" and "Run anyway".
   - **Mac:** right-click `start-mac.command` and choose "Open". If the Mac refuses, allow the file under System Settings, Privacy & Security.
   - **Linux:** run `./start-linux.sh` in a terminal.
3. The first start downloads what the tool needs, which takes a few minutes. Everything ends up in the same folder, except Python itself and a download cache, which go into your user folder.
4. The tool opens in your browser. Keep the black window open while you use it, and close it when you are done.

## What to have ready

- Your address.
- Roughly how steep the roof is, and how high the walls are.
- The number of panels and the price, from the quote.
- Your electricity use per year and the price per kWh, from the bill.

You need the last two only for a verdict. To see just how much energy the panels would give, choose **How much energy?** at the top of **Your home**. The tool then asks for place, roof and size. You can switch at any time, and nothing you entered is lost.

## Your home

The five steps under **Your home** ask for what the tool cannot know. **Calculate** becomes available when everything is filled in. Until then, the line below it says what is missing.

- **Place:** search for the address, click the map or type coordinates.
- **Roof:** draw the house on the map, as described below. If you do not want to draw, choose a direction and a pitch from the pictures instead.
- **Size:** for each side of the roof, enter the number of panels, or press **Fill** to use the whole side. The tool checks that they fit, and compares them with the main fuse.
- **Electricity:** enter the yearly use from the bill, or load a file with measured values from your grid company. If you heat with electricity, say so: it matters a lot, because heating is needed when the sun is weak. If you do not know your contract type, the tool uses the monthly average price. In Sweden, the hourly market prices come from elprisetjustnu.se, without an account. Choose the price on your bill instead if you prefer that. The project remembers your choice, but a price file has to be loaded again each time.
- **Cost:** enter prices with VAT and before deductions. The tool subtracts the Swedish green technology deduction itself. Remember costs outside the quote, such as roof repairs.

### Draw the house

The map and the 3D view show the same house, and both change as you draw.

1. Press **House part** and click the map where the house stands. Or press **Show buildings**, click your house, and choose **My house**.
2. Drag the house to move it, a corner to resize it, and the round handle to turn it. The fields below the map hold the same values, so you can type them instead.
3. Choose the kind of roof, its pitch and the height of the walls. The line along the middle of the house is the ridge.
4. For a house with wings, add one house part for each. Parts may overlap. Each side of a part holds one group of panels. If a wing splits a side in two, draw the main house as two parts, end to end, and fill both.
5. Add the trees and buildings that may give shade. For another form, press **Other shape** and click its corners. For many trees together, press **Forest** and do the same. The next section shows how to fetch buildings and forests instead of drawing them.

An orange arrow shows which way each group of panels faces. Choose a day and a time above the map to see where the shadows fall then, and compare with what you see outside. These are the same shadows that the calculation uses. A roof that you only chose from the pictures gives no shade, so draw the house if it can shade other panels. If you had already entered panels before you drew the house, the step **Size** warns when they end up inside it, and can remove them.

With the keyboard: Tab goes from object to object, Enter selects one, the arrow keys move it by 10 cm (with Shift, 1 m), and Delete removes it.

### Fetch the surroundings

Beside the map, choose a distance from 50 to 500 m. The outlines come from OpenStreetMap.

- **Create all buildings** makes every building within the distance give shade. Many have no known height and get 5 m, so check the ones nearest to your panels. If you have not drawn your house, the building at the centre is left for you: say below the map whether it is your house or a neighbour's.
- **Create forests** does the same for forests. OpenStreetMap rarely knows how tall the trees are, so most forests get 20 m. If it does not know the kind of tree either, the forest counts as one that loses its leaves in winter. Correct this for the nearest forests.

What you have drawn already is not created twice, and a building or forest that you moved does not come back at its old place. A building that would cover your house is not created. This happens when OpenStreetMap has one outline for a whole row of houses. If a part beside yours is higher than your roof, draw that part. If you do not like the outcome, one button removes all created buildings, and another all created forests.

A forest is one object: an outline, a height above the ground that its top follows, and how fast the light fades in it. The deeper the light has to go through the trees, the less is left. Without a value of your own, 10 m of trees let through 45% of the light with leaves, 78% without, and 32% for evergreens. After 40 m, that is 4, 37 and 1%. So a thin strip of trees gives a light shade, and a deep forest nearly a full one. If you gave a forest your own value in an older version, the result page shows how it was converted, so check it. On the map and in 3D, the shadow gets darker in steps. Draw single trees where one tree matters. Around the house that you drew, 5 m always stay free of forest, also when you draw or move the house later. If panels end up inside a building or a forest, the page says so.

### The ground

The ground follows the terrain, which is known in cells of 30 m. Close to the house, it is drawn as an even slope. New objects stand on the ground, at the lowest point under them, so that their walls reach it on every side. A height that you type yourself stays. For projects from an older version, press **Set heights from the terrain** once. What stands on the roof, such as a chimney, moves with the house. This can change the shade.

## Read the result

The verdict is based on a thousand possible futures, with different prices, weather, costs and electricity use:

| Verdict | Meaning |
| --- | --- |
| Worth it | The installation pays off in at least 80% of them |
| Marginal | It pays off in 50 to 80% |
| Not worth it | It pays off in fewer than 50% |

"Pays off" means that it earns more than the same money would at 4% yearly interest. You can change that rate under **Advanced settings**, **Money**. This is why an installation can pay back its price and still be called not worth it.

The coloured bands and thin lines in the plots show the spread. Choose above the plots whether they go from the lowest to the highest weather year, or show one, two or three standard deviations.

Below the verdict are five tabs with key numbers and plots. "Show the numbers" under a plot gives the same content as a table. **Download the report** saves everything, with every input and source, as a page that you can print or save as PDF.

### What each panel gives

The tab **Panels** shows how much electricity each panel gives in an average year, on a drawing of every surface. The first sentence names the weakest panel. Under each drawing, the table compares every panel with the total and with the average panel. **Lost without it** is what the whole installation would lose if you left that panel out. Compare it with what the panel costs to see whether it is worth having.

**Sun and shade** shows how much light each panel loses to shade. All surfaces have the same colour scale, so that you can compare them.

### Several price years

With market prices, the result is the average of three years, each with its own sun and prices. The table under **Money** shows the result with the prices of each year. If the years differ much, your result depends much on what electricity will cost. Under **Advanced settings**, **Project**, you can choose another last year and from 1 to 10 years. elprisetjustnu.se has prices from November 2022, so 2023 is its first full year. A year that is not over yet cannot be used.

## Shade

Trees and buildings are drawn on the map, in the steps **Roof** and **Size**. Open **Site and shade** to follow the shadows through a whole day. All obstacles are also in a table there. Positions are in metres from the place you chose: east and north are positive, west and south negative.

To measure a height, use the length of a shadow: the tool turns it into metres under "Measure a height from its shadow".

### Hills and mountains

Shade from hills and mountains is calculated automatically, from heights measured by satellite (Copernicus). While the sun is behind them, the map and the 3D view are drawn in shade and say so. Below the time, you can read from when to when the sun gets over the mountains on that day.

Under **Site and shade**, **Landscape** shows the land for 5, 10 or 20 km to each side, with the moving shadows of the mountains and the path of the sun. The lines join places of the same height, and the numbers are metres above sea level.

**Distance for hills and mountains** sets how far away the land can hide the sun, from 1 to 100 km. The normal 60 km is enough nearly everywhere. The line below it says how much the outer half adds, so you can see whether a longer distance would matter.

The satellite heights contain a part of the trees. Therefore, a forest may stand up to a few metres too high in the calculation. If a forest near the house decides the result, compare its shadow on the map with the real one.

## Save your work

**Save** puts the project back in its own file. A new project goes to the folder that you used last, which is the standard folder at first. **Save as…** lets you choose the folder and the name, and **Open from another folder…** finds it again. The tool asks before it replaces another project.

## Compare designs

Save the project, press **Duplicate**, change something, such as the battery, and save again. Then choose up to four projects under **Compare**.

## When a download fails

The tool needs sunlight data from PVGIS and Open-Meteo, terrain heights from Copernicus, and market prices from elprisetjustnu.se if you use them. If one of them does not answer, the result page offers a way around, and says what is left out. Data that has been downloaded once is kept, so later calculations for the same place work without internet.

## Your data

Everything is calculated on your computer. Only these things are sent:

| What | To whom | When |
| --- | --- | --- |
| Coordinates | PVGIS, Open-Meteo | When you calculate |
| Coordinates, as the names of map tiles | Copernicus data on Amazon's servers | When you draw the house, open Site and shade, or calculate |
| Coordinates | OpenStreetMap (Overpass) | Only when you press **Show buildings**, **Create all buildings** or **Create forests** |
| The address you type | OpenStreetMap's search | When you press Search |
| The area on the map | OpenStreetMap | When you see a map |
| Nothing but the request itself | The public libraries that supply the map program | When you pick the place, or mark the roof, on a map |
| Price zone and dates | elprisetjustnu.se | When you calculate with its market prices, which is where a new project in Sweden starts |
| Price zone, dates and your token | ENTSO-E. The dates also go to the European Central Bank, for exchange rates | Only if you choose ENTSO-E |

Projects and meter files stay on your computer. A project file contains your coordinates and your electricity use, so think before you share it.

## What the tool does not count

- Charging the battery from the grid, unless you choose it under **Advanced settings**, **Battery**.
- Income from grid services with a battery.
- Tax relief on the interest of a loan.
- Changes in taxes and fees that have not been decided.
