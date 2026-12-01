Here's the prompt I start with. Paste it into Claude (free plan works), swap [TOPIC], save the reply as explainer.html and open it in Chrome.

---
Build ONE self-contained HTML file with three.js (import from https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js) that shows how [TOPIC, e.g. a GPU] is made, step by step, in 3D.
- Portrait canvas 1080x1920. Expose window.renderFrame(t) that draws the exact frame for time t (seconds), so every frame can be exported. Also autoplay in real time.
- 5-7 steps, about 5 s each, in one continuous camera move that flies INSIDE each step (no hard cuts). The object in one step should turn into the next.
- Real-looking materials: MeshPhysicalMaterial, brushed metal, glowing hot parts with PointLights, light haze, depth of field and bloom (EffectComposer + UnrealBloomPass + BokehPass).
- Never a black void: give every step a set (floor, walls, machines) and soft studio light.
- Each step gets ONE label with a real number (temperature, size, count). Tell me the source for each number.
- Captions at the bottom, max 8 words, synced to a NARR array of [startSeconds, text].
- Build all objects from three.js primitives (no external models or images).
---

Then ask for fixes in rounds ("camera closer", "add sparks", "warmer light"). My GPU reel took 4 rounds of fixes.

To export: run `node render.js full` with Playwright to save 30 fps frames, then
`ffmpeg -framerate 30 -i frames/f%04d.jpg -pix_fmt yuv420p out.mp4`.

