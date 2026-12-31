# Settings and folders

## Folders

| What | Linux | Mac | Windows |
| --- | --- | --- | --- |
| Projects | `~/.local/share/pvviability/projects` | `~/Library/Application Support/pvviability/projects` | `%LOCALAPPDATA%\pvviability\projects` |
| Downloads | `~/.cache/pvviability` | `~/Library/Caches/pvviability` | `%LOCALAPPDATA%\pvviability` |

On Linux, `XDG_DATA_HOME` and `XDG_CACHE_HOME` are followed if they are set.

**Downloads** can be deleted at any time. They are then fetched again when they are needed. This is also the way to get newer data, because the tool never fetches the same data twice. The names of the files contain the coordinates of your place, so think before you share them.

The file `settings.json` beside the folder for projects remembers which folder you used last.

## Environment variables

| Variable | Effect |
| --- | --- |
| `PVVIABILITY_DATA` | Another folder for projects |
| `PVVIABILITY_CACHE` | Another folder for downloads |
| `ENTSOE_TOKEN` | Your own token for market prices from ENTSO-E. Without it, you can paste the token in the interface, which does not store it |

For example, to keep everything in one place on Linux or a Mac:

```
PVVIABILITY_DATA=~/solar/projects PVVIABILITY_CACHE=~/solar/downloads pvviability app
```
