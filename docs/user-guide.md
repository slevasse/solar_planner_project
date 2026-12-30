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
- Which way the roof faces, and roughly how steep it is.
- The number of panels and the price, from the quote.
- Your electricity use per year and the price per kWh, from the bill.

## Your home

The five steps under **Your home** ask for what the tool cannot know. **Calculate** becomes available when everything is filled in. Until then, the line below it says what is missing.

- **Place:** search for the address, click the map or type coordinates.
- **Roof:** choose a direction and a pitch. You can also mark the roof on a map to get its direction and size.
- **Size:** enter the number of panels. With the size of the roof and the main fuse, the tool also checks that everything fits.
- **Electricity:** enter the yearly use from the bill, or load a file with measured values from your grid company. If you heat with electricity, say so: it matters a lot, because heating is needed when the sun is weak. If you do not know your contract type, the tool uses the monthly average price.
- **Cost:** enter prices with VAT and before deductions. The tool subtracts the Swedish green technology deduction itself. Remember costs outside the quote, such as roof repairs.

## Read the result

The verdict is based on a thousand possible futures, with different prices, weather, costs and electricity use:

| Verdict | Meaning |
| --- | --- |
| Worth it | The installation pays off in at least 80% of them |
| Marginal | It pays off in 50 to 80% |
| Not worth it | It pays off in fewer than 50% |

"Pays off" means that it earns more than the same money would at 4% yearly interest. You can change that rate under **Advanced settings**, **Money**. This is why an installation can pay back its price and still be called not worth it.

Below the verdict are four tabs with key numbers and plots. "Show the numbers" under a plot gives the same content as a table. **Download the report** saves everything, with every input and source, as a page that you can print or save as PDF.

## Shade

Open **Site and shade** to see the house in 3D and follow the shadows through a day. To add a tree or a building, click an empty row in the table, fill it in and press **Apply**. Positions are in metres from the middle of the roof's lowest edge, unless you moved the roof: east and north are positive, west and south negative.

To measure a height, use the length of a shadow: the tool turns it into metres under "Measure a height from its shadow".

Hills and mountains are fetched automatically from PVGIS.

## Compare designs

Save the project, press **Duplicate**, change something, such as the battery, and save again. Then choose up to four projects under **Compare**.

## When a download fails

The tool needs sunlight data from PVGIS and Open-Meteo. If one of them does not answer, the result page offers a way around, and says what is left out. Data that has been downloaded once is kept, so later calculations for the same place work without internet.

## Your data

Everything is calculated on your computer. Only these things are sent:

| What | To whom | When |
| --- | --- | --- |
| Coordinates | PVGIS, Open-Meteo | When you calculate |
| Coordinates, as the names of map tiles | Copernicus data on Amazon's servers | When you draw the house, open Site and shade, or calculate |
| Coordinates | OpenStreetMap (Overpass) | Only when you press **Show buildings from OpenStreetMap** |
| The address you type | OpenStreetMap's search | When you press Search |
| The area on the map | OpenStreetMap, and the public libraries that supply the map program | When you open a map |
| Price zone and dates | ENTSO-E, and the European Central Bank for exchange rates | Only if you choose market prices |

Projects and meter files stay on your computer. A project file contains your coordinates and your electricity use, so think before you share it.

## What the tool does not count

- Charging the battery from the grid, unless you choose it under **Advanced settings**, **Battery**.
- Income from grid services with a battery.
- Tax relief on the interest of a loan.
- Changes in taxes and fees that have not been decided.
