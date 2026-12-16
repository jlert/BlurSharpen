"""The texts behind the "?" buttons, one per section of the control panel, and the Help window. Also the
starting point for the app's documentation, so keep them in step with the controls."""


def _help(title, intro, items):
    rows = "".join(f"<p style='margin-top:7px; margin-bottom:0px;'><b>{k}.</b> {v}</p>" for k, v in items)
    return f"<p style='margin:0px;'><b>{title}</b></p><p style='margin-top:4px; margin-bottom:0px;'>{intro}</p>{rows}"


HELP = {
    "newspaper": _help(
        "Newspaper look",
        "Turns a photo into a drawing made of dots and lines, like the portraits some newspapers print in "
        "place of photos. Choose Black and white or Color, then pick a photo. It runs for a few seconds and "
        "stops when it is ready. Also in the File menu.",
        [("The photo", "A face works best if it fills about half of the picture or more, in good light, in front "
                       "of a plain background. Crop the photo first if the face is small. Pets and buildings "
                       "work too."),
         ("Dot size", "Radius scale, in Recipe. 1.2 to start with. Lower gives finer dots and more detail, higher "
                      "gives bolder ones. Try 0.8 to 2."),
         ("Lighter or darker", "Black point and White point, in Photo and guide. They are set from your photo's own "
                               "tones. Lower both for a lighter picture, raise both for a darker one. Closer "
                               "together gives more contrast."),
         ("After a change", "Press Run again. It goes 300 more steps and stops.")]),
    "start": _help(
        "Start",
        "The picture at step 0, before the recipe runs. Changing anything here starts over.",
        [("Start from", "Random noise fills the whole picture at once. A dot grows outward. Photo starts from "
                        "the photo itself."),
         ("Color", "Runs the recipe on red, green and blue separately. About twice as slow. Color noise and "
                   "Color dot turn it on."),
         ("Size", "Width and height in pixels. With a photo, the two stay in the photo's shape."),
         ("Noise number", "Picks which random noise you get. The same number always gives the same picture, "
                          "so change it to try another version. It also sets the randomness of an Add Noise "
                          "step in the recipe."),
         ("Dot radius", "The size of the starting dot, in pixels."),
         ("Dot position", "In percent from the top left: 50 and 50 is the middle. Or drag the dot's ring "
                          "on the picture.")]),
    "shape": _help(
        "Shape",
        "The pattern grows only inside the shape. Changing it starts over.",
        [("Shape", "A circle, one of the app's shapes, or a mask image you load. To add a shape of your own to "
                   "this menu, put it in the shapes folder (SVG, or PNG with a see-through background). "
                   "Show Presets and Shapes Folder, in the File menu, takes you there."),
         ("Load mask", "In an SVG or see-through PNG, the filled part grows and keeps its proportions. In any "
                       "other image, the white part grows and the image is stretched to the picture size."),
         ("Circle size", "The circle's diameter. 1 reaches the edges of the picture's shorter side."),
         ("Black outside the shape", "Off: outside is white, and black lines tend to run into the edge. On: "
                                     "outside is black, and the pattern keeps a white gap from the edge.")]),
    "recipe": _help(
        "Recipe",
        "The list of steps, repeated over and over, top to bottom. Untick a step to leave it out. Click "
        "one to see its settings.",
        [("Presets", "Pick one from the menu on the left. The Presets button saves your recipe as a "
                     "preset, deletes one, or shows the folder they are in."),
         ("Radius scale", "Multiplies every radius in the recipe. 2 makes the same kind of pattern twice "
                          "as big. The recipe's own numbers don't change."),
         ("Blend from previous key", "Timeline only. The Radius scale changes gradually from the key before, "
                                     "so the pattern grows or shrinks smoothly. Off, it jumps."),
         ("Step size", "How far each step goes toward the recipe's result. 1 is all the way. 0.25 is a "
                       "quarter of the way: smoother animation, but about four times as many steps."),
         ("Steps per frame", "How many times the recipe runs between one frame and the next. More is faster "
                             "growth."),
         ("Tileable", "The pattern wraps around at the edges, so copies of the picture fit side by side.")]),
    "photo": _help(
        "Photo and guide",
        "Load a photo to start from, or to guide the pattern. The guide is an untouched copy of the photo. "
        "Steps such as Photo steer, Photo mix and the two photo fills read it every time, and the pattern never "
        "changes it. Adjust it so only the areas you want are near white or near black.",
        [("Show guide", "Shows the guide in place of the pattern, to see what you are adjusting."),
         ("Channel", "Which color of the photo to use. Not used in Color, where each color guides itself."),
         ("Invert", "Swaps light and dark."),
         ("Black point, White point", "Grays below the black point become black, grays above the white "
                                      "point become white."),
         ("Midtones", "Above 1 lightens the middle grays, below 1 darkens them."),
         ("Blur", "Softens the guide, to lose small detail.")]),
    "finish": _help(
        "Finish",
        "A last touch on the picture you see and save. The pattern itself is not changed, so it keeps "
        "growing as before. Only one of the two can be on.",
        [("Threshold (no photo needed)", "Crisp edges. Cuts the picture to black and white at one level. In "
                                         "Color, red, green and blue are each cut, which gives flat, solid "
                                         "colors."),
         ("Level", "Lower makes more white, higher makes more black."),
         ("Threshold by guide", "Needs a photo. Makes the dots smaller in the photo's light and dark areas "
                                "and leaves the middle grays alone."),
         ("Strength", "How much the dots shrink. Try 0.3 to 0.6."),
         ("Soften", "A blur before the cut, in pixels, for smoother outlines. Too much loses the smallest "
                    "dots. By guide, try about the radius of the dots.")]),
}

TIMELINE = _help(
    "Timeline",
    "Off, the pattern just runs and changes apply as it goes. On, you make a movie that you can play, "
    "go back in and change.",
    [("Keys", "A change to the Recipe, guide or Finish makes a key, a diamond, at the current frame. It holds "
              "until the next key. Return makes a key that changes nothing yet."),
     ("Move or delete a key", "Drag it along the ruler, or right click it."),
     ("Frame, End", "The current frame, and the last one, where Run stops."),
     ("Export animation", "Saves every frame from 0 to End as a numbered PNG file in a new folder, with the "
                          "settings beside them.")])

UNDO = _help(
    "Undo",
    "Undo goes back to just before your last change. With the timeline off, that includes the picture as it "
    "was then, so you can try something, let it run, and come back. It also brings back a picture you lost "
    "with Reset. The last 100 changes are kept until you quit. On very large pictures only the settings "
    "come back for older changes.",
    [])

FILES = _help(
    "Saving and settings files",
    "Save image writes the picture and, beside it, a small settings file with the same name (.json) that holds "
    "every control. Load Settings brings it all back, from your own files or someone else's.",
    [("Someone else's settings", "If they use a photo that isn't on this Mac, you are asked for one of your own, and "
                                 "it takes the other photo's place. Black point and White point are set from your "
                                 "photo's own tones, unless the file left them at 0 and 255. The other settings stay "
                                 "as they were. If it comes out too light or too dark, change those two. Without a "
                                 "photo, the pattern starts from noise.")])

LOOK = _help(
    "Light or dark",
    "In the View menu, under Appearance: Light, Dark, or Match Mac, which follows the Mac's own setting. "
    "It changes only the app, never your picture.",
    [])

KEYS = "<p style='margin:0px;'><b>Keys</b></p><table cellspacing='0' cellpadding='3'>" + "".join(
    f"<tr><td><b>{k}</b>&nbsp;&nbsp;&nbsp;</td><td>{v}</td></tr>" for k, v in (
        ("Right arrow or space", "Run or pause"), ("Up arrow", "One step"), ("Left arrow", "Reset"),
        ("Return", "Make a key (timeline on)"), ("Cmd Z, Shift Cmd Z", "Undo, Redo"),
        ("Shift Cmd C", "Copy the picture, to paste into Photoshop"), ("Cmd S", "Save the image and its settings"),
        ("Shift Cmd S", "Save only the settings"), ("Cmd O", "Load settings"), ("Shift Cmd O", "Load a photo"),
        ("Cmd E", "Export the animation (timeline on)"), ("Cmd +, Cmd \u2212", "Zoom in, zoom out"),
        ("Cmd 0, Cmd 1", "Fit in the window, actual pixels"), ("Cmd G", "Show the guide"),
        ("Cmd T", "Timeline on or off"))) + "</table>"

INTRO = _help(
    "Blur Sharpen",
    "Blur a picture, sharpen it, and do it again, hundreds of times. Patterns grow: spots, stripes, mazes, "
    "waves. Press Run and watch, then change the recipe while it runs.",
    [])

HELP_WINDOW = "<hr>".join([INTRO, HELP["newspaper"], HELP["start"], HELP["shape"], HELP["recipe"], HELP["photo"], HELP["finish"],
                           TIMELINE, FILES, UNDO, LOOK, KEYS])
