import json
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest
from conftest import clear_sky

from pvviability.cli import default_cache_dir, default_data_dir, main
from pvviability.project import Project
from pvviability.weather import HorizonData, WeatherData, WeatherError

LAST = Project.price_year  # changes every January
EXAMPLE = str(Path(__file__).parents[1] / "examples" / "stockholm.json")
RUN = ["run", EXAMPLE, "--years", "2023"]


class FakeSource:
    def fetch(self, location, start_year, end_year):
        frame = pd.concat([clear_sky(location, y) for y in range(start_year, end_year + 1)])
        return WeatherData(frame, "PVGIS 5.3", "PVGIS-SARAH3", "2026-12-29T12:00:00+00:00")

    def fetch_horizon(self, location, reach_km=60):
        return HorizonData((0.0, 0.0, 15.0, 0.0), "PVGIS 5.3", "2026-12-29T12:00:00+00:00")


class GappySource(FakeSource):
    def __init__(self, hours):
        self.hours = hours

    def fetch(self, *args):
        data = super().fetch(*args)
        frame = data.frame.drop(data.frame.index[100:100 + self.hours])
        return WeatherData(frame, data.source, data.database, data.downloaded_at)


class OfflineSource:
    def fetch(self, *args):
        raise WeatherError("PVGIS could not be reached")

    fetch_horizon = fetch


def test_report(capsys):
    assert main([*RUN, "--no-horizon"], source=FakeSource()) == 0
    out = capsys.readouterr().out
    for text in ("kWh per year", "kWh per kWp", "January", "December",
                 "reflection", "PVGIS", "estimate", "No shading included",
                 "440.0 W (default)", "59.33° (user)", "PVGIS-SARAH3", "No gaps"):
        assert text in out


def test_report_with_shading(capsys):
    shaded = str(Path(EXAMPLE).with_name("stockholm_shaded.json"))
    assert main(["run", shaded, "--years", "2023", "--no-horizon"], source=FakeSource()) == 0
    out = capsys.readouterr().out
    for text in ("Shading included: 2 obstacles", "Hills are not included", "per panel",
                 'Tree "Oak"', "crown diameter", "after shading",
                 "60/60/60/60/20/20/20/20/20/20/60/60% from January to December (default)"):
        assert text in out
    assert "No shading included" not in out


def test_roof_fit_is_reported(capsys, tmp_path):
    main(RUN, source=FakeSource())
    assert "Not checked, because the roof size is missing" in capsys.readouterr().out
    f = tmp_path / "roof.json"
    text = Path(EXAMPLE).read_text(encoding="utf-8")
    for width, answer in ((30, "Yes."), (10, "No, see the warning above.")):
        f.write_text(text.replace('"tilt_deg"', f'"roof_width_m": {width}, "roof_length_m": 6, '
                                  '"tilt_deg"'), encoding="utf-8")
        assert main(["run", str(f), "--years", "2023"], source=FakeSource()) == 0
        assert answer in capsys.readouterr().out


def test_terrain_is_included_automatically(capsys):
    assert main(RUN, source=FakeSource()) == 0
    out = capsys.readouterr().out
    assert "Shading included: the terrain horizon" in out
    assert "0.0° to 15.0° (data service)" in out


def test_own_horizon_replaces_the_download(capsys, tmp_path):
    f = tmp_path / "own.json"
    text = Path(EXAMPLE).read_text(encoding="utf-8")
    f.write_text(text.replace('"surfaces"', '"horizon_deg": [3, 7], "surfaces"'), encoding="utf-8")
    assert main(["run", str(f), "--years", "2023"], source=FakeSource()) == 0
    assert "3° to 7° (user)" in capsys.readouterr().out


def test_terrain_source_can_be_chosen(tmp_path):
    from pvviability.cli import _parser, _sources
    from pvviability.elevation import CopernicusSource
    from pvviability.weather import PvgisSource

    def horizon(*options):
        args = _parser().parse_args([*RUN, "--cache", str(tmp_path), *options])
        return _sources(args, None).horizon

    assert isinstance(horizon(), CopernicusSource)
    assert isinstance(horizon("--weather", "open-meteo"), CopernicusSource)
    assert isinstance(horizon("--terrain", "pvgis"), PvgisSource)
    assert horizon("--terrain", "none") is None and horizon("--no-horizon") is None


def test_missing_horizon_is_explained(capsys):
    class NoHorizon(FakeSource):
        def fetch_horizon(self, location, reach_km=60):
            raise WeatherError("PVGIS could not be reached.")

    assert main(RUN, source=NoHorizon()) == 1
    said = capsys.readouterr().err
    assert "--no-horizon" in said and "--terrain pvgis" in said


def test_year_to_year_spread_needs_two_years(capsys):
    main(RUN, source=FakeSource())
    assert "needs at least two years" in capsys.readouterr().out
    main(["run", EXAMPLE, "--years", "2022-2023"], source=FakeSource())
    out = capsys.readouterr().out
    assert "standard deviation" in out and "nan" not in out


def test_csv(tmp_path):
    f = tmp_path / "o.csv"
    assert main([*RUN, "--csv", str(f)], source=FakeSource()) == 0
    lines = f.read_text().splitlines()
    assert lines[0] == ("time_utc,time_local,production_kwh,"
                        "sunlight_open_kwh,sunlight_kwh")
    assert len(lines) == 8761
    assert lines[1] == "2023-01-01T00:10:00Z,2023-01-01T01:10:00+01:00,0.0000,0.0000,0.0000"
    assert any(line.startswith("2023-07-01T10:10:00Z,2023-07-01T12:10:00+02:00,")
               for line in lines)


def test_errors_are_plain(capsys, tmp_path):
    assert main(["run", str(tmp_path / "none.json")], source=FakeSource()) == 1
    assert main(RUN, source=OfflineSource()) == 1
    assert main([*RUN, "--csv", str(tmp_path / "no" / "o.csv")], source=FakeSource()) == 1
    err = capsys.readouterr().err
    assert "PVGIS could not be reached" in err and "Traceback" not in err
    assert "none.json" in err and "o.csv" in err


def test_warnings_are_shown(capsys, tmp_path):
    f = tmp_path / "north.json"
    text = Path(EXAMPLE).read_text(encoding="utf-8")
    f.write_text(text.replace('"azimuth_deg": 180', '"azimuth_deg": 0'), encoding="utf-8")
    assert main(["run", str(f), "--years", "2023"], source=FakeSource()) == 0
    assert "faces north" in capsys.readouterr().out


def test_long_gap_is_explained(capsys):
    assert main(RUN, source=GappySource(5)) == 1
    err = capsys.readouterr().err
    assert "5 hours from 2023-01-05 05:10" in err and "--accept-gaps" in err  # local time


def test_scene(capsys, tmp_path):
    pytest.importorskip("plotly")
    out = tmp_path / "scene.html"
    args = ["scene", EXAMPLE, "--date", "2023-12-21", "--out", str(out)]
    assert main(args, source=FakeSource()) == 0
    assert "21 December 2023" in out.read_text(encoding="utf-8")
    assert str(out) in capsys.readouterr().out
    assert main(args, source=OfflineSource()) == 1
    assert "--no-horizon" in capsys.readouterr().err
    assert main([*args, "--no-horizon"], source=OfflineSource()) == 0
    assert '"showSendToCloud": false' in out.read_text(encoding="utf-8")  # QU-7


def test_filled_gaps_are_reported(capsys):
    assert main(RUN, source=GappySource(2)) == 0
    assert "2 missing hours" in capsys.readouterr().out
    args = ["run", EXAMPLE, "--years", "2022-2023", "--accept-gaps"]
    assert main(args, source=GappySource(5)) == 0
    assert "5 missing hours" in capsys.readouterr().out


@pytest.mark.parametrize("years", ["abc", "2023-", "2020-2021-2022"])
def test_malformed_years(capsys, years):
    with pytest.raises(SystemExit):
        main(["run", EXAMPLE, "--years", years], source=FakeSource())
    assert "2005-2023" in capsys.readouterr().err


@pytest.mark.parametrize("platform, env, expected", [
    ("win32", {"LOCALAPPDATA": "/local"}, Path("/local/pvviability/downloads")),
    ("linux", {"XDG_CACHE_HOME": "/xdg"}, Path("/xdg/pvviability")),
    ("linux", {}, Path.home() / ".cache" / "pvviability"),
    ("darwin", {}, Path.home() / "Library" / "Caches" / "pvviability")])
def test_default_cache_folder(platform, env, expected):
    assert default_cache_dir(platform, env) == expected


@pytest.mark.parametrize("platform", ["win32", "darwin", "linux"])
def test_deleting_the_downloads_leaves_the_projects(platform):
    """The guide says that downloads can be deleted at any time."""
    downloads, projects = default_cache_dir(platform, {}), default_data_dir(platform, {})
    assert downloads not in projects.parents and downloads != projects
    assert downloads not in (projects.parent / "settings.json").parents


VERDICT = ["verdict", str(Path(EXAMPLE).with_name("stockholm_verdict.json")), "--years", "2023",
           "--no-horizon"]


def test_verdict(capsys, tmp_path):
    f = tmp_path / "hours.csv"
    assert main([*VERDICT, "--csv", str(f)], source=FakeSource(), recent=FakeSource()) == 0
    out = capsys.readouterr().out
    for text in ("Verdict: ", "1,000 simulated futures", "not financial advice", "Payback",
                 "Internal rate of return", "The battery on its own", "are an estimate",
                 "yearly                        14000 kWh (user)", "solar deduction pct",
                 "Mervärdesskattelag", "Sunlight lost to shade", "Ember"):
        assert text in out, text
    lines = f.read_text().splitlines()
    assert lines[0].startswith("time_utc,time_local,production_kwh,use_kwh,import_kwh")
    assert len(lines) == 8761


def test_verdict_with_a_price_file(capsys, tmp_path):
    f = tmp_path / "prices.csv"
    index = pd.date_range(f"{LAST}-01-01", f"{LAST + 1}-01-01", freq="h", tz="Europe/Stockholm")
    f.write_text("time,price\n" + "\n".join(f"{t.isoformat()},50" for t in index))
    assert main([*VERDICT, "--price-file", str(f), "--price-unit", "öre/kWh"],
                source=FakeSource(), recent=FakeSource()) == 0
    out = capsys.readouterr().out
    assert "your own file" in out and "are an estimate" not in out


def test_verdict_errors(capsys, monkeypatch):
    monkeypatch.delenv("ENTSOE_TOKEN", raising=False)
    assert main(["verdict", EXAMPLE, "--no-horizon"], source=FakeSource()) == 1
    assert "household is missing" in capsys.readouterr().err
    assert main([*VERDICT, "--market-prices", "--price-source", "entsoe"], source=FakeSource(),
                recent=FakeSource()) == 1
    assert "ENTSOE_TOKEN" in capsys.readouterr().err


def test_meter_file_goes_into_the_project(capsys, tmp_path):
    csv, out = tmp_path / "m.csv", tmp_path / "p.json"
    index = pd.date_range("2025-01-01", "2026-01-01", freq="h", tz="Europe/Stockholm",
                          inclusive="left")
    csv.write_text("Tid;kWh\n" + "\n".join(f"{t:%Y-%m-%d %H:%M};0,5" for t in index))
    assert main(["meter", VERDICT[1], str(csv), "--out", str(out)]) == 0
    assert "Read 4,380 kWh over 365 days" in capsys.readouterr().out
    assert main(["verdict", str(out), *VERDICT[2:]], source=FakeSource(),
                recent=FakeSource()) == 0
    assert "4,380 kWh over 365 days" in capsys.readouterr().out


def test_run_tells_how_much_sunlight_arrives(capsys):
    assert main([*RUN, "--no-horizon"], source=FakeSource()) == 0
    out = capsys.readouterr().out
    for part in ("Sunlight on the panels:", "kWh per m2", "Turned into electricity:",
                 "at rated power"):
        assert part in out


def test_verdict_on_an_energy_only_project(capsys, tmp_path):
    raw = json.loads(Path(EXAMPLE).with_name("stockholm_verdict.json").read_text("utf-8"))
    file = tmp_path / "energy.json"
    file.write_text(json.dumps(raw | {"goal": "energy"}), "utf-8")
    assert main(["verdict", str(file), "--years", "2022-2023", "--no-horizon",
                 "--no-recent-year"], source=FakeSource()) == 0
    assert "Verdict:" in capsys.readouterr().out


def test_verdict_uses_the_prices_of_the_saved_project(capsys, tmp_path, monkeypatch):
    """The same project must give the same verdict on the command line as in the interface."""
    from test_matching_and_value import Market

    from pvviability import cli

    monkeypatch.setattr(cli, "ElprisetPrices", lambda cache, currency: Market())
    file = tmp_path / "p.json"
    project = replace(cli.load_project(VERDICT[1]), price_source="elprisetjustnu")
    cli.save_project(project, file)
    run = [*VERDICT[2:]]
    assert main(["verdict", str(file), *run], source=FakeSource(), recent=FakeSource()) == 0
    assert "are an estimate" not in capsys.readouterr().out
    assert main(["verdict", str(file), *run, "--bill-price"], source=FakeSource(),
                recent=FakeSource()) == 0
    assert "are an estimate" in capsys.readouterr().out
    cli.save_project(replace(project, price_source="file"), file)
    assert main(["verdict", str(file), *run], source=FakeSource(), recent=FakeSource()) == 1
    assert "--price-file" in capsys.readouterr().err


def test_gaps_in_the_compared_year(capsys, tmp_path):
    """Short gaps are filled on request, but a year that is not over is not made up."""
    class Hole(GappySource):
        def fetch(self, *args):
            data = FakeSource.fetch(self, *args)
            first = data.frame.index.searchsorted(pd.Timestamp(f"{LAST}-01-05 06:00", tz="UTC"))
            return replace(data, frame=data.frame.drop(
                data.frame.index[first:first + self.hours]))

    short = main([*VERDICT, "--accept-gaps"], source=FakeSource(), recent=Hole(8))
    out = capsys.readouterr()
    assert short == 0 and "8 hours" in out.out
    assert main(VERDICT, source=FakeSource(), recent=Hole(8)) == 1
    assert "--accept-gaps" in capsys.readouterr().err
    assert main([*VERDICT, "--accept-gaps"], source=FakeSource(), recent=Hole(200)) == 1
    err = capsys.readouterr().err
    assert "--accept-gaps" not in err and f"{LAST}-01-05" in err


def test_every_value_of_the_equipment_is_listed():
    from dataclasses import fields

    from pvviability.cli import INPUTS
    from pvviability.project import Inverter, Losses, Panel

    for section, cls in (("panel", Panel), ("inverter", Inverter), ("losses", Losses)):
        assert {f"{section}.{f.name}" for f in fields(cls)} <= set(INPUTS), "INPUTS in cli.py"
