# Install and start

You need a computer with Windows, macOS or Linux, and an internet connection. You do not need to know anything about programming.

1. Open the [page of the project on GitHub](https://github.com/slevasse/solar_planner_project), press **Code** and then **Download ZIP**. Unpack the file.
2. Open the folder `start`, and start the file for your computer:
   - **Windows:** double-click `start-windows.bat`. If Windows warns about an unknown program, choose "More info" and "Run anyway".
   - **Mac:** right-click `start-mac.command` and choose "Open". If the Mac refuses, allow the file in System Settings, under Privacy & Security.
   - **Linux:** run `./start-linux.sh` in a terminal.
3. The first start downloads what the tool needs, which takes a few minutes. Everything ends up in the same folder, except Python itself and a cache of downloads, which go into your user folder.
4. The tool opens in your browser. **Keep the black window open** while you use the tool, and close it when you are done.

Next time, only step 2 is needed, and it takes a few seconds.

Swedish and English are available. The tool starts in Swedish if your browser is in Swedish. You can change it at the bottom of the menu on the left, under **Language**.

## Other ways

**With Python 3.12 or later:**

```
git clone https://github.com/slevasse/solar_planner_project.git
cd solar_planner_project
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install ".[app]"
pvviability app
```

This also gives you the [command line](command-line.md).

**In a container:**

```
docker build -t pvviability .
docker run -p 127.0.0.1:8501:8501 -v pvviability:/data pvviability
```

Then open http://localhost:8501. The tool has no accounts, so do not open it to a network that you do not trust.

## Update or remove it

**To update,** download the project again and use the new folder. Your saved projects are in [another folder](settings.md), and the new version finds them.

**To remove it,** delete the folder. Then delete the folders for projects and downloads that are listed under [Settings and folders](settings.md).

**Next:** [Your first result](first-result.md).
