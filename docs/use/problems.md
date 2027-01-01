# Common problems

## The tool does not start

- **Windows or the Mac warns about an unknown program.** The tool is not signed. [Install and start](install.md) says how to allow it.
- **The first start stops with an error.** It needs the internet. Try again, and check that a firewall or a company network does not block it.
- **The browser shows nothing.** Look in the black window. The last lines have an address, such as `http://localhost:8501`. Copy it into the browser.
- **The page stopped answering.** The black window was closed, or the computer slept. Start the tool again. What you did not save is lost.

## Calculate cannot be pressed

The line below the button says what is still needed, such as "the installation cost". Each is asked for in one of the steps at the top.

## A download fails

The tool never uses other data without asking. The page **Result** says what is missing, and has a button for each way around it.

| Message | What to do |
| --- | --- |
| "PVGIS could not be reached." | **Use Open-Meteo instead of PVGIS**. It has the same satellite record |
| "The weather data has long gaps." | **Fill the gaps with estimates**. Some hundred hours in 19 years change little |
| "The terrain heights from Copernicus could not be downloaded." | Try again later, or **Take the terrain from PVGIS instead**. With **Continue without hills and mountains**, the result is too high if there are any |
| "There is no sunlight for the years that are compared with the prices." | **Continue without a recent year**, or use the year before. In January, the last year is not complete yet |
| "elprisetjustnu.se could not be reached." | **Use the price on my bill instead**, or try again later. It can take some minutes until this message comes |
| "OpenStreetMap's server for buildings is busy." | Try again in a minute, or draw the buildings yourself |

Data that has been downloaded once is kept. Later calculations for the same place work without internet.

## The result looks wrong

- **The production is very low.** Look at the direction of the panels: the orange arrow has to point away from the ridge, to the side where they lie. Then look at the losses. If **Shade** is large, open **Site and shade** and find what stands there.
- **The production is zero for some panels.** They are inside a building, a forest or another part of the house. The step **Size** says so.
- **Own use is high in summer.** You heat with electricity, and have not said so in the step **Electricity**.
- **The verdict is worse than the seller's.** Sellers often count with a high growth of prices, no interest, and sometimes with the tax reduction for sold power, which ended with the year 2025. Compare the assumptions, line by line.
- **The verdict changed after an update.** The notes of the new version say which results changed. A project that you saved keeps its own values.

## The drawing

- **The shadows do not match what I see.** Check the direction of the house first, then the heights. The time above the map is the time on your clock, with summer time.
- **An object is half in the ground.** Press **Set heights from the terrain**.
- **A forest stands too high.** The satellite measured the tops of the trees. Lower its height until the shadow on the map is as long as the real one.
- **The 3D view is empty.** The browser needs 3D graphics (WebGL). Try another browser. Everything can also be done on the map and with the fields.
- **It is slow.** Hundreds of buildings, or a very large roof, take time. Remove the created buildings, and fetch those within a shorter distance.

## Something else

Write an [issue on GitHub](https://github.com/slevasse/solar_planner_project/issues). Say what you did and what you saw. **Do not attach your project** without thinking: it contains your coordinates. A drawing with the same shape at another place is just as useful.
