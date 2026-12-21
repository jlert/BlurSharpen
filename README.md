# Blur Sharpen

A Mac app that makes reaction diffusion images and animations. Blur a picture, sharpen it, and do it again, hundreds of times. Patterns grow: spots, stripes, mazes, waves.

By Joe Lertola.

![The app's window, with a pattern growing inside a star](docs/app.png)

**[Download for Mac](https://github.com/jlert/BlurSharpen/releases/latest)** (Apple silicon, M1 or later) · [Gallery of pictures made with it](https://blursharpen.joelertola.com)

## How it came about

In 2013, while playing around in Photoshop, I blurred an image, sharpened it, and did it again and again. To my surprise, a black and white striped pattern began to form. I spent many hours after that making Photoshop actions that used the idea in different ways, just to see what patterns and images would come out.

After a few dozen rounds, even random noise or a single dot organizes itself into stripes, dots and mazes. Start from a photo and you get something like a halftone, but with a wandering pattern that gently follows the lines of the picture. Add one more filter to each round and the pattern changes character.

Recently I came back to the project and, with help from Claude Code, made this application to explore these images further.

## What it does

- **Newspaper look.** One click turns a photo into a drawing made of dots and lines, like the portraits some newspapers print, in black and white or color.
- **Recipes.** Build your own list of steps (blur, sharpen, median, twirl, emboss and more), or start from more than 25 presets. Change them while the pattern runs.
- **Photos as guides.** The pattern can follow the light and dark areas of a photo.
- **Shapes.** Grow the pattern inside a circle, a star, or any SVG shape of your own.
- **Timeline.** Set keys, play the movie, and export it as numbered PNG frames.
- **Settings files.** Every saved picture has a small file beside it that brings back all its settings. Many pictures in the [gallery](https://blursharpen.joelertola.com) have one too: open a picture there and click Settings, then open the file with File > Load Settings.

## Install on a Mac

1. Download `BlurSharpen-4.5.dmg` from the [latest release](https://github.com/jlert/BlurSharpen/releases/latest), open it, and drag Blur Sharpen to the Applications folder.
2. Double-click it. The first time, the Mac says it can't check the app for malware, because it isn't signed by Apple. Click Done.
3. Open System Settings, Privacy & Security. Near the bottom it says "Blur Sharpen" was blocked. Click Open Anyway, then Open Anyway again, and enter your Mac's password.

After that it opens like any other app. It needs a Mac with Apple silicon (M1 or later) and macOS 12 or later.

To start, press Run, and the pattern grows. For a photo, try File > Newspaper Look. The [user guide](docs/guide.md), also in the Help menu, explains each part of the app, and the "?" buttons explain the controls.

## Not on a Mac with Apple silicon?

Run it from the source code. It is plain Python 3.10 or later, so on an Intel Mac this works as it is:

```
git clone https://github.com/jlert/BlurSharpen.git
cd BlurSharpen
pip3 install -r requirements.txt
python3 blur_sharpen.py
```

It is made and tested on a Mac. It may well run on Windows or Linux too, untested; if it doesn't, your friendly AI partner can doubtless brew up a version that does.

## Your files

- The first time you save, the app offers your Pictures folder. After that, it offers the folder you used last.
- Your own presets and shapes are in `~/Library/Application Support/Blur Sharpen`. To open it, choose Show Presets and Shapes Folder in the File menu. An SVG or a see-through PNG that you put in `shapes` appears in the Shape menu.

## In this folder

- `blur_sharpen.py` starts the app.
- `src/` is the code: `blur_sharpen_app.py` is the window, `engine.py` runs the recipe, `operations.py` has the steps, `presets.py` the built-in recipes. `headless.py` makes pictures from settings files without the window.
- `docs/guide.md` is the user guide, with its pictures in `docs/guide/`. The app shows it in the Help menu.
- `shapes/` and `assets/` are the shapes and the icon that come with the app.
- `tests/` checks that it all works: `python3 tests/run_all.py`. A quicker check, without the window: `python3 blur_sharpen.py --check`
- `packaging/` makes the Mac download, `dist/BlurSharpen-<version>.dmg`: `python3 packaging/build_mac.py` (needs `pip3 install pyinstaller`). It checks the built app before it makes the disk image.

## License

Copyright 2026 Joe Lertola. Free to use, change and share under the GNU General Public License, version 3. See [LICENSE](LICENSE). The pictures you make are yours.
