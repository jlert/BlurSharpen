# Blur Sharpen User Guide

This application can be used to create a variety of interesting graphic images that grow from an initial condition. That initial condition can be a photograph, random noise, or even a single dot on a field of white. This process can result in surprising and striking images and animations.

The most basic process in this application is to first blur an image, and then sharpen it. When this process is repeated over and over on the same image, the blur mixes black and white, and the sharpening then forces any middle gray areas to become either black or white. The image organizes itself into an evenly spaced pattern, of the kind called reaction diffusion.

![Random noise on the left turning into an even pattern of black and white lines in three stages](guide/noise_to_pattern.webp)

*Random noise, and the same noise after 3, 12 and 200 rounds of blur and sharpen.*

The blur radius and the sharpening radius determine the spacing between the lines and dots. I found that if the sharpening radius is twice as large as the blur radius, this process works well. By watching these patterns develop, you get a good sense of how this process forces the black and white lines to organize themselves.

For color images, the three channels, red, green and blue, are run separately, resulting in a colored pattern.

## The newspaper look

The newspaper look controls provide an easy way to get started using a photo. The **Black and white...** and **Color...** buttons ask you for a photo and then apply a recipe that converts it into an image made of this reaction diffusion pattern, guided by the photograph itself. The image is similar to a halftone used in offset printing, but instead of a regular series of dots, the dots and lines organize themselves around the shapes in the image.

![A photo of a cat, the same photo in black and white dots and lines, and again in color](guide/newspaper_look.webp)

*The photo, then the newspaper look in black and white and in color.*

### Make one

1. At the top right of the window, beside **Newspaper look**, click **Black and white...** or **Color...**
2. Choose a photo.
3. Wait while the pattern grows. The program runs the recipe 300 times to form the pattern.

### Change the dot size

**Radius scale**, in the Recipe section, sets the size of the dots. It starts at 1. Lower gives finer dots and more detail. Higher gives bolder ones. Change it, then press **Run**. It goes 300 more steps and stops.

![The cat's face with fine, medium and bold dots](guide/dot_size.webp)

*Radius scale 0.7, 1 and 1.7.*

Bold dots suit a picture that will be shown small. Fine dots suit a large print.

With fine dots, the lightest areas can turn plain white. To bring the dots back, open the Finish section and lower **Strength** to about 0.5. You don't need to press Run for that.

### Make it lighter or darker

Use **Black point** and **White point**, in the Photo and guide section. The app sets them from the tones in your photo. Change them, then press **Run**.

![The cat's face lighter, as the app made it, and darker](guide/lighter_darker.webp)

*Both points 30 lower, as the app set them, and 30 higher.*

- **Lighter:** lower both by about 30.
- **Darker:** raise both by about 30.
- **More contrast:** move them closer together.

If you liked it better before, press Cmd Z. Undo brings back the picture as it was, so you can compare.

## Start

The Start section sets the picture at step 0, before the recipe runs. Changing anything here starts over.

![The same recipe started from random noise, from a single dot and from a color dot](guide/start.webp)

*The same recipe after 600 steps, started from random noise, a single dot and a color dot.*

### Start from

- **Random noise** fills the whole picture, so the pattern forms everywhere at once.
- **Color noise** is a different noise in red, green and blue.
- **Single dot** is one black dot on white. The pattern grows outward from it.
- **Color dot** is three dots close together, one each in red, green and blue.
- **Photo** starts from the photo itself. Load one in the Photo and guide section.

### Color

Runs the recipe on red, green and blue separately, which takes about twice as long. Color noise and Color dot turn it on. Random noise and Single dot start the same in all three colors, so the picture stays black and white unless it follows a photo.

### Size

The width and height in pixels. The **Sizes** menu has common ones. With a photo, the picture keeps the photo's shape. The radius in a recipe is also in pixels, so a larger picture has more lines and dots, not larger ones.

### Noise number

Picks which random noise you start from. The same number always gives the same noise, so you can get the same picture again. Another number gives another version of it.

### Dot radius and dot position

The size of the starting dot in pixels, and where it is, in percent from the top left. 50 and 50 is the middle. You can also drag the dot's ring on the picture. The ring shows at step 0, while the program is stopped.

### Run, Step and Reset

These buttons are at the top, above the sections.

- **Run** repeats the recipe until you press **Pause**. You can change the recipe while it runs.
- **Step** moves forward once and stops.
- **Reset** goes back to step 0.

## Shape

The pattern can grow inside a shape in place of the whole picture. Changing the shape starts over.

![Patterns inside a circle, a star and a rounded triangle](guide/shapes.webp)

*A circle, a star, and a rounded triangle with Black outside the shape turned on.*

### Shape

Pick a circle or one of the shapes that come with the program. A **Circle size** of 1 fits the picture's shorter side.

### Load mask

Uses a shape of your own. In an SVG file, or a PNG with a see-through background, the pattern grows in the filled part. In any other image it grows in the white part, and the image is stretched to the size of the picture.

To keep a shape in the Shape menu, put its file in your shapes folder. **Show Presets and Shapes Folder**, in the File menu, opens it.

### Black outside the shape

Off, the outside is white, and black lines tend to run into the edge. On, the outside is black, and the pattern keeps a white gap from the edge.

## Recipe

A recipe is a list of steps that the program repeats, from top to bottom. The basic one has two steps, Gaussian Blur and Unsharp Mask.

![Three patterns, with fine, medium and wide lines](guide/radius.webp)

*A blur radius of 2, 4 and 8, each with a sharpening radius twice as large.*

### Presets

The menu at the top of the section has 30 recipes to start from. The numbers in a name, such as 3 / 6, are the blur radius and the sharpening radius. Recipes marked "needs photo" follow the photo you load.

The **Presets** button saves your recipe as a preset of your own. A preset holds only the list of steps. A settings file holds everything (see Saving and settings files).

### Change the recipe

Untick a step to leave it out. Click a step to see its settings. **Add step** has 28 kinds of steps, and the other buttons remove, copy or move the step you clicked. Each step you add changes the character of the pattern.

![A net of thin white lines, a pattern in relief, and colored lines streaming into a vortex](guide/steps.webp)

*Blur and sharpen with other steps added: Minimum on the left, Emboss and Twirl in the middle, Zoom and rotate on the right.*

### The steps

Many of these work like the Photoshop filter with the same name.

Blur and sharpen:

- **Gaussian Blur** softens the picture.
- **Unsharp Mask** pushes gray toward black or white. Amount is how hard it pushes.
- **Median** rounds off corners and removes specks.
- **High Pass** keeps edges and detail, and turns flat areas gray.

Black and white:

- **Maximum** makes the white areas grow. **Minimum** makes the black areas grow.
- **Balance** adds a little white or black every time, for thinner or thicker lines.
- **Levels** sets the black point, white point and midtones. **Auto Levels** stretches the darkest gray to black and the lightest to white.
- **Threshold** makes every pixel pure black or pure white.
- **Posterize** leaves only a few grays.
- **Invert** swaps black and white. **Solarize** inverts only the light tones.

Edges:

- **Emboss** gives a raised look.
- **Find Edges** draws dark lines where the picture changes. **Glowing Edges** draws bright lines on black.

Movement, a little every time:

- **Twirl** turns the middle of the picture.
- **Pinch** pulls the picture toward the center, or pushes it out.
- **Zoom and rotate** zooms and turns the whole picture.
- **Offset** slides the picture, so the pattern drifts.

To keep the pattern changing:

- **Add Noise** adds random specks.
- **Ghost** lightens the areas that have been black for a long time, so the pattern never settles. It makes waves, rings and spirals.

The other six steps follow a photo. They are in the next chapter.

### Radius scale

Multiplies every radius in the recipe, so one number changes the size of the whole pattern. At 2, the pattern is twice as big. The recipe's own numbers stay as they are.

### Step size and Steps per frame

**Step size** is how far each step goes toward the recipe's result. 1 is all the way. 0.25 is a quarter of the way, for smoother animation, and takes about four times as many steps.

**Steps per frame** is how many times the recipe runs before the picture on the screen changes. More is faster growth.

### Tileable

The pattern wraps around at the edges, so copies of the picture fit side by side without a seam.

## Photo and guide

A photo can be the picture you start from, or a guide that the pattern follows while it grows, or both. The guide is a copy of the photo that the pattern never changes. Loading a photo sets the picture to the photo's own size. You can change that in the Start section.

![A photo of two towers, a gray version with more contrast, and a picture of the towers in dots and lines](guide/guide.webp)

*The photo, the guide made from it, and the picture.*

### Adjust the guide

- **Show guide** shows the guide in place of the pattern.
- **Channel** picks which color of the photo to use. Gray uses all three. With Color turned on, each color has its own guide, so this is not used.
- **Invert** swaps light and dark.
- **Black point** and **White point**: grays below the black point become black, and grays above the white point become white.
- **Midtones** above 1 lightens the middle grays, and below 1 darkens them.
- **Blur** softens the guide, so small details are lost.

### Steps that follow the guide

The guide does nothing until the recipe has a step that uses it.

![Part of the photo with lines, with dots, and with small dots](guide/photo_steps.webp)

*Photo steer on the left, the two fill steps in the middle, and the two fill steps with blur and sharpen by guide on the right.*

- **Photo steer** adds a little white where the photo is light, and a little black where it is dark.
- **Photo mix** blends a little of the photo itself into the pattern. The result is softer and grayer.
- **Fill white through photo** and **Fill black through photo** fill the light areas with white and the dark areas with black, so only dots are left there.
- **Gaussian Blur by guide** and **Unsharp Mask by guide** use a smaller radius in the light and dark areas, so the dots there are smaller.

The newspaper look uses the two fill steps, Gaussian Blur by guide and Unsharp Mask.

## Finish

Finish is a last change to the picture you see and save. The pattern underneath is not changed, so you can turn it on or off at any time. Only one of the two can be on.

### Threshold

![A soft colored pattern, then the same one with crisp edges, then with more black](guide/threshold.webp)

*Close up: without Threshold, and with it at Level 0.5 and 0.8.*

Cuts the picture to black and white at one level, so the edges are crisp. With Color turned on, red, green and blue are each cut, which gives flat, solid colors.

- **Level:** lower makes more white, higher makes more black.
- **Soften** blurs the picture before the cut, for smoother outlines.

### Threshold by guide

![The cat's eyes and nose with large, medium and small dots](guide/threshold_by_guide.webp)

*Close up: without Threshold by guide, and with it at Strength 0.4 and 0.84.*

Also cuts the picture to black and white, but makes the dots smaller in the photo's light and dark areas. Where the photo is middle gray, they keep their size. It needs a photo. The newspaper look uses it at 0.84.

- **Strength** is how much the dots shrink.
- **Soften** blurs the picture before the cut, for smoother outlines.

## Timeline

The Timeline checkbox is at the bottom left of the window. Off, the pattern just runs and nothing is recorded. On, you make a movie that you can play, change and export.

![The timeline's ruler with three orange diamonds, a blue line and a green strip](guide/timeline.webp)

*A movie of 150 frames with three keys, the orange diamonds. The blue line is the current frame. The green strip shows the frames that are ready to play.*

### Frames

Frame 0 is the starting picture. **End** is the last frame, where Run stops. Click or drag on the ruler to go to another frame. Going back is instant.

### Keys

A key holds the settings in Recipe, Photo and guide, and Finish. They stay in effect until the next key. When you change one of these settings, the program makes a key at the current frame. Press Return to make a key that changes nothing yet.

Drag a key to move it. Right click it to delete it. The Start and Shape settings belong to the whole movie, so they have no keys.

### Blend from previous key

This checkbox is beside Radius scale, in the Recipe section. On, the Radius scale changes gradually from the key before, and a line joins the two keys. Off, it jumps. All other settings change at once when their key arrives.

![A pattern with fine lines that grow wider in three stages](guide/blend.webp)

*Frames 50, 100 and 150 of the movie above.*

To make this movie:

1. Turn on **Timeline** and set **End** to 150.
2. Go to frame 50 and press Return. This key keeps the Radius scale at 1.
3. Go to frame 150 and set **Radius scale** to 3.
4. Press **Run**.

### Export animation

Saves every frame, from 0 to End, as a numbered PNG file in a new folder, with a settings file. Programs such as QuickTime Player, After Effects and Blender can turn the frames into a movie file.

## Saving and settings files

### Save image

Saves the picture as a PNG file. Beside it goes a small settings file with the same name, ending in .json. **Save Images as 16-bit PNG**, in the File menu, keeps more grays.

**Copy Image**, in the Edit menu, copies the picture so you can paste it into another program.

### Settings files

A settings file holds every control. **Load Settings**, in the File menu, opens one, or the saved picture beside it. The program sets all the controls and runs to the step where the picture was saved.

With the timeline off, the file holds only the settings you ended with. If you changed a setting along the way, the picture can come out a little different. With the timeline on, every change is in a key, so you get the same movie again.

Someone else's settings file may use a photo that is not on your Mac. The program then asks for one of yours, and sets the black and white points to suit it.

**Save Settings**, in the File menu, saves the settings file without a picture.

### Undo

Undo, in the Edit menu, goes back to just before your last change. With the timeline off, that includes the picture as it was. It also brings back a picture you lost with Reset. The last 100 changes are kept until you quit.
