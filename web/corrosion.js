// Deterministic material texture used in the scene and the synthetic mask example.
function grain(x, y) {
  const hash = Math.imul(x + 37, 374761393) + Math.imul(y + 17, 668265263);
  return ((Math.imul(hash ^ (hash >>> 13), 1274126177) >>> 0) % 1024) / 1024;
}

function noise(x, y, scale) {
  const u = x / scale;
  const v = y / scale;
  const i = Math.floor(u);
  const j = Math.floor(v);
  const smooth = (fraction) => fraction * fraction * (3 - 2 * fraction);
  const a = smooth(u - i);
  const b = smooth(v - j);
  const top = grain(i, j) * (1 - a) + grain(i + 1, j) * a;
  const bottom = grain(i, j + 1) * (1 - a) + grain(i + 1, j + 1) * a;
  return top * (1 - b) + bottom * b;
}

export function paintSurface(canvas, { overlay = false, transparent = false } = {}) {
  const { width, height } = canvas;
  const context = canvas.getContext("2d");
  const image = context.createImageData(width, height);
  const pixel = image.data;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const u = x / width;
      const v = y / height;
      const fine = grain(x, y);
      const mottle = noise(u * 200, v * 170, 15);
      const texture = noise(u * 200, v * 170, 3.4);
      const horizontal = (u - .52) / .42;
      const vertical = (v - .52) / .44;
      const rust = 1 - horizontal ** 2 - vertical ** 2 + 1.1 * (mottle - .55) + .25 * (texture - .5);
      const roughness = (fine - .5) * 31 + (texture - .5) * 32;
      const light = 13 * Math.cos(v * 6.5 + .4) + 10 * mottle;
      const metal = 113 + light + roughness * .27 + 6 * Math.sin(y * 2.4);
      const orange = rust > 0;
      const tone = 23 * mottle + roughness + light;
      const color = orange ? [91 + tone * 1.8, 41 + tone, 24 + tone * .48] :
        [metal * .86, metal, metal * 1.04];
      const index = (y * width + x) * 4;
      const coverage = orange ? Math.min(1, rust * 35) : 0;
      const alpha = overlay ? .42 * coverage : 0;
      pixel[index] = color[0] * (1 - alpha) + 255 * alpha;
      pixel[index + 1] = color[1] * (1 - alpha) + 148 * alpha;
      pixel[index + 2] = color[2] * (1 - alpha) + 62 * alpha;
      pixel[index + 3] = transparent ? 255 * coverage : 255;
    }
  }
  context.putImageData(image, 0, 0);
}
