# How it calculates

Every page answers one question, and has the same order: the idea, the formula, an example with numbers, what is assumed, how it is checked, and where it is in the code.

The examples are Python. Each one first works out the answer step by step, as you could do by hand, and then asks the tool. The tests of the project run all of them, so a page cannot say something that the tool no longer does. You can try them yourself with `python` in the [environment for contributors](../../../CONTRIBUTING.md).

**Where everything is**

- [Places and directions](places.md): how is a place on the map, on the ground or on a roof described with numbers?
- [The house and its roofs](house.md): what shape does the house have, and where do panels fit?
- [The ground](ground.md): how high is the ground, and how high does each building stand?

**From the sun to the panel**

- [The sun](sun.md): where is it at any moment?
- [Light on a panel](light.md): how much light reaches a tilted panel without shade?
- [Shade on the panels](shade.md): how much of it is taken away by houses, trees and other panels?
- [Hills and mountains](mountains.md): when is the sun hidden behind the land?
- [Light through forests](forests.md): how much light comes through many trees?
- [Shadows in the drawings](shadows.md): where does the shadow of a house or a tree fall?
- [Buildings and forests from the map](map-data.md): how do they become objects that give shade?

**From the panel to the household**

- [From light to electricity](electricity.md): how much electricity does the light give, and what is lost?
- [Shaded strings](strings.md): what happens to the others when one panel is in shade?
- [Electricity use](use.md): how much does the household use in every hour?
- [The battery](battery.md): where does the power go in every hour?

**From the household to the verdict**

- [Prices and the value of a year](prices.md): how much money does the installation save?
- [Money over 25 years](money.md): is it a good use of the money?
- [Uncertainty and the verdict](verdict.md): how sure is that?

All numbers that the calculation starts from are in [one list](../assumptions.md).

```{toctree}
:hidden:

places
house
ground
sun
light
shade
mountains
forests
shadows
map-data
electricity
strings
use
battery
prices
money
verdict
```
