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
- **Electricity:** enter the yearly use from the bill, or load a file with measured values from your grid company. If you heat with electricity, say so: it matters a lot, because heating is needed when the sun is weak. If you do not know your contract type, the tool uses the monthly average price.
- **Cost:** enter prices with VAT and before deductions. The tool subtracts the Swedish green technology deduction itself. Remember costs outside the quote, such as roof repairs.

### Draw the house

The map and the 3D view show the same house, and both change as you draw.

1. Press **House part** and click the map where the house stands. Or press **Show buildings from OpenStreetMap**, click your house, and choose **My house**.
2. Drag the house to move it, a corner to resize it, and the round handle to turn it. The fields below the map hold the same values, so you can type them instead.
3. Choose the kind of roof, its pitch and the height of the walls. The line along the middle of the house is the ridge.
4. For a house with wings, add one house part for each. Parts may overlap. Each side of a part holds one group of panels. If a wing splits a side in two, draw the main house as two parts, end to end, and fill both.
5. Add the trees and buildings that may give shade. For another form, press **Other shape** and click its corners.

An orange arrow shows which way each group of panels faces. Choose a day and a time above the map to see where the shadows fall then, and compare with what you see outside. These are the same shadows that the calculation uses. A roof that you only chose from the pictures gives no shade, so draw the house if it can shade other panels. If you had already entered panels before you drew the house, the step **Size** warns when they end up inside it, and can remove them.

With the keyboard: Tab goes from object to object, Enter selects one, the arrow keys move it by 10 cm (with Shift, 1 m), and Delete removes it.

The ground in the 3D view follows the terrain, which is known in cells of 30 m. Everything stands level with the house until you press **Set heights from the terrain**, or enter heights yourself.

## Read the result

The verdict is based on a thousand possible futures, with different prices, weather, costs and electricity use:

| Verdict | Meaning |
| --- | --- |
| Worth it | The installation pays off in at least 80% of them |
| Marginal | It pays off in 50 to 80% |
| Not worth it | It pays off in fewer than 50% |

"Pays off" means that it earns more than the same money would at 4% yearly interest. You can change that rate under **Advanced settings**, **Money**. This is why an installation can pay back its price and still be called not worth it.

The coloured bands and thin lines in the plots show the spread. Choose above the plots whether they go from the lowest to the highest weather year, or show one, two or three standard deviations.

Below the verdict are four tabs with key numbers and plots. "Show the numbers" under a plot gives the same content as a table. **Download the report** saves everything, with every input and source, as a page that you can print or save as PDF.

## Shade

Trees and buildings are drawn on the map, in the steps **Roof** and **Size**. Open **Site and shade** to follow the shadows through a whole day. There, **Landscape** shows the land for 5 km around with the path of the sun. All obstacles are also in a table. Positions are in metres from the place you chose: east and north are positive, west and south negative.

To measure a height, use the length of a shadow: the tool turns it into metres under "Measure a height from its shadow".

Shade from hills and mountains is calculated automatically, from heights measured by satellite (Copernicus).

## Save your work

**Save** puts the project back in its own file. A new project goes to the folder that you used last, which is the standard folder at first. **Save as…** lets you choose the folder and the name, and **Open from another folder…** finds it again. The tool asks before it replaces another project.

## Compare designs

Save the project, press **Duplicate**, change something, such as the battery, and save again. Then choose up to four projects under **Compare**.

## When a download fails

The tool needs sunlight data from PVGIS and Open-Meteo, and terrain heights from Copernicus. If one of them does not answer, the result page offers a way around, and says what is left out. Data that has been downloaded once is kept, so later calculations for the same place work without internet.

## Your data

Everything is calculated on your computer. Only these things are sent:

| What | To whom | When |
| --- | --- | --- |
| Coordinates | PVGIS, Open-Meteo | When you calculate |
| Coordinates, as the names of map tiles | Copernicus data on Amazon's servers | When you draw the house, open Site and shade, or calculate |
| Coordinates | OpenStreetMap (Overpass) | Only when you press **Show buildings from OpenStreetMap** |
| The address you type | OpenStreetMap's search | When you press Search |
| The area on the map | OpenStreetMap | When you see a map |
| Nothing but the request itself | The public libraries that supply the map program | When you pick the place, or mark the roof, on a map |
| Price zone and dates | ENTSO-E, and the European Central Bank for exchange rates | Only if you choose market prices |

Projects and meter files stay on your computer. A project file contains your coordinates and your electricity use, so think before you share it.

## What the tool does not count

- Charging the battery from the grid, unless you choose it under **Advanced settings**, **Battery**.
- Income from grid services with a battery.
- Tax relief on the interest of a loan.
- Changes in taxes and fees that have not been decided.
