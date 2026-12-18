# Blur Sharpen

A Mac app that makes reaction diffusion images and animations. Blur a picture, sharpen it, and do it again, hundreds of times. Patterns grow: spots, stripes, mazes, waves.

By Joe Lertola. Pictures made with it: [blursharpen.joelertola.com](https://blursharpen.joelertola.com)

![The app's window, with a pattern growing inside a star](docs/app.png)

## What it does

- **Newspaper look.** One click turns a photo into a drawing made of dots and lines, like the portraits some newspapers print, in black and white or color.
- **Recipes.** Build your own list of steps (blur, sharpen, median, twirl, emboss and more), or start from more than 25 presets. Change them while the pattern runs.
- **Photos as guides.** The pattern can follow the light and dark areas of a photo.
- **Shapes.** Grow the pattern inside a circle, a star, or any SVG shape of your own.
- **Timeline.** Set keys, play the movie, and export it as numbered PNG frames.
- **Settings files.** Every saved picture has a small file beside it that brings back all its settings.

## Run it

You need a Mac with Python 3.10 or later. In Terminal, in this folder:

```
pip3 install -r requirements.txt
python3 blur_sharpen.py
```

Press Run, and the pattern starts to grow. The [user guide](docs/guide.md), also in the Help menu, explains each part of the app. The "?" buttons explain the controls.

It is made and tested on a Mac (Apple silicon). It may run on Windows and Linux, but nobody has tried.

## Your files

- The first time you save, the app offers your Pictures folder. After that, it offers the folder you used last.
- Your own presets and shapes are in `~/Library/Application Support/Blur Sharpen`. To open it, choose Show Presets and Shapes Folder in the File menu. An SVG or a see-through PNG that you put in `shapes` appears in the Shape menu.

## In this folder

- `blur_sharpen.py` starts the app.
- `src/` is the code: `blur_sharpen_app.py` is the window, `engine.py` runs the recipe, `operations.py` has the steps, `presets.py` the built-in recipes. `headless.py` makes pictures from settings files without the window.
- `docs/guide.md` is the user guide, with its pictures in `docs/guide/`. The app shows it in the Help menu.
- `shapes/` and `assets/` are the shapes and the icon that come with the app.
- `tests/` checks that it all works: `python3 tests/run_all.py`

## License

Copyright 2026 Joe Lertola. Free to use, change and share under the GNU General Public License, version 3. See [LICENSE](LICENSE). The pictures you make are yours.
