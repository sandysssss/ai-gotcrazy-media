# "How a GPU is made" — free code (send when someone comments GPU)
Files: gpu.html (the whole animation, three.js), icons.js, render.js (exports frames with Playwright), audio.py (sound).
Run: `npm i three@0.170.0` in this folder, then open gpu.html with a local server (e.g. `npx serve`) and call renderFrame(t) in the console, or run `node render.js full` to export 30 fps frames, then `ffmpeg -framerate 30 -i frames/f%04d.jpg out.mp4`.
Facts: IEEE Spectrum "The Long Strange Trip from Silica to Smartphone" (2025), ASML "6 crucial steps in semiconductor manufacturing", TechPowerUp RTX 5090 specs.
