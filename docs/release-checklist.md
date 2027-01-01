# Before the first release

## Must be done

- [ ] **Validation.** When PVGIS answers again, run the three commands under "Against PVGIS" in [Tests and tools](develop/testing.md#against-pvgis). VA-1 to VA-3, VA-7 and VA-9 must pass. If one fails, find the cause. Do not change the limit.
- [ ] Remove the "not yet checked" notice (`not_validated`) from both text files, the README, the [front page](index.md) of the documentation and [calculations.md](calculations.md). Search the pages in `docs` for "PVGIS yet".
- [ ] **Test with five people (UX-6).** See below. Wait until the owner has accepted steps 5 to 7 (D106).
- [x] Name a maintainer for the Swedish rule file (EC-12, D103 in the [logbook](../LOGBOOK.md)).
- [ ] Check that the tax rules are still right on the release date.
- [ ] Confirm that the typical price pattern from Ember may be included (D53).
- [ ] Check the placeholder values against datasheets and price lists: free space along roof edges (D35), battery ageing (D61), inverter price (D62) and supplier fee (D60).
- [ ] Push to GitHub. All automatic checks must pass on Windows, macOS and Linux, start scripts included.
- [ ] Switch on GitHub Pages: on GitHub under **Settings**, **Pages**, choose **GitHub Actions** as the source. Open the site, and put its address in `DOCUMENTATION` in `src/pvviability/app/help.py` and in the README.
- [ ] Let a programmer who does not know the code follow [Your first change](develop/first-change.md), and fix where they stop.
- [ ] Double-click the start script on a real Windows computer and a real Mac.
- [ ] Press **Save as…** and **Choose folder…** on Linux, Windows and Mac. The window must open in front of the browser.
- [ ] Compare the four steps for an ENTSO-E token with the [official instructions](https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188), and try **Check the token** and market prices once with a real token. This is less urgent now that Swedish prices need no token.
- [ ] Go through the owner's six requests of 30 December 2026, and the later ones about mountains, buildings, forests, prices and panels, with the owner in a real browser. Fix what the owner does not like.
- [ ] Compare the shadow of a real forest edge with the map, on a known day and time. The satellite heights contain a part of the trees (F15), and how fast light fades in a forest is an assumption (D246).

## Test with five people

The goal: at least four of five people who are new to solar reach a verdict within 15 minutes.

1. Give each person a computer with the tool started, a Swedish electricity bill and a quote. Use invented papers if they do not want to use their own.
2. Say only: "Find out whether these panels are worth it for this house." Start the clock.
3. Do not help. Write down where they stop, and what they say.
4. Stop the clock when they can tell you the verdict in their own words, or after 15 minutes.
5. Ask: What does the result mean? How sure is it? What was hardest?

| Person | Minutes | Verdict reached | Understood it | What was hard |
| --- | --- | --- | --- | --- |
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |

## Accessibility (UX-7)

Checked on 30 December 2026 with axe-core 4.14.1 against WCAG 2.2 A and AA, on every page of the interface in English, with the light theme, in Chromium. The pages that step 6 changed were checked again, also in Firefox, with 206 buildings and 15 forests, and gave the same single finding.

- **Open:** the month and day parts of Streamlit's date field are smaller than the 24 pixels that the standard asks for. This has to be fixed in Streamlit.
- **With the keyboard only:** in the step Roof, a house can be drawn, selected, moved, resized and removed. A test in a real browser repeats this. The 3D view cannot be turned with the keyboard.
- **Not checked:** use with a screen reader, and the other steps with the keyboard only. The tables for obstacles and peak-power fees are drawn as pictures by Streamlit, so test those first. An automatic check finds only part of all problems.
