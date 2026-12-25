/* Fotoğrafı ve bulunan satırları gösterme, tutar satırını kesip çıkarma. */

const DISPLAY_WIDTH = 900;

/** Fotoğrafı 90°'nin katı kadar döndürülmüş yeni bir tuvale çizer. */
export function turned(canvas, turns) {
  if (!turns) return canvas;
  const swap = turns % 2 === 1;
  const target = document.createElement('canvas');
  target.width = swap ? canvas.height : canvas.width;
  target.height = swap ? canvas.width : canvas.height;
  const context = target.getContext('2d');
  context.translate(target.width / 2, target.height / 2);
  context.rotate((turns * Math.PI) / 2);
  context.drawImage(canvas, -canvas.width / 2, -canvas.height / 2);
  return target;
}

/** Fotoğrafı ekranda gösterilecek boyda çizer. */
export function drawPhoto(target, photo) {
  const scale = Math.min(1, DISPLAY_WIDTH / photo.width);
  target.width = Math.round(photo.width * scale);
  target.height = Math.round(photo.height * scale);
  const context = target.getContext('2d');
  context.imageSmoothingQuality = 'high';
  context.drawImage(photo, 0, 0, target.width, target.height);
}

/** Eğik kutuların kenarlarını tek bir SVG yolu olarak verir. */
export function outlines(boxes) {
  return boxes
    .map(({ cx, cy, width, height, angle }) => {
      const cos = Math.cos(angle);
      const sin = Math.sin(angle);
      const corner = (x, y) => `${(cx + x * cos - y * sin).toFixed(1)} ${(cy + x * sin + y * cos).toFixed(1)}`;
      const w = width / 2;
      const h = height / 2;
      return `M${corner(-w, -h)}L${corner(w, -h)}L${corner(w, h)}L${corner(-w, h)}Z`;
    })
    .join('');
}

/** Tutarın yazdığı satırı düzleştirip çizer; kullanıcı rakamı fotoğraftan görür. */
export function drawProof(target, photo, boxes) {
  const angle = boxes.reduce((sum, box) => sum + box.angle * box.width, 0) /
    boxes.reduce((sum, box) => sum + box.width, 0);
  const cos = Math.cos(-angle);
  const sin = Math.sin(-angle);
  let left = Infinity;
  let right = -Infinity;
  let top = Infinity;
  let bottom = -Infinity;
  for (const box of boxes) {
    const x = box.cx * cos - box.cy * sin;
    const y = box.cx * sin + box.cy * cos;
    left = Math.min(left, x - box.width / 2);
    right = Math.max(right, x + box.width / 2);
    top = Math.min(top, y - box.height / 2);
    bottom = Math.max(bottom, y + box.height / 2);
  }
  const padding = (bottom - top) * 0.55;
  left -= padding;
  right += padding;
  top -= padding * 0.7;
  bottom += padding * 0.7;
  const scale = Math.min(3, 1000 / (right - left));
  target.width = Math.round((right - left) * scale);
  target.height = Math.round((bottom - top) * scale);
  const context = target.getContext('2d');
  context.imageSmoothingQuality = 'high';
  context.scale(scale, scale);
  context.translate(-left, -top);
  context.rotate(-angle);
  context.drawImage(photo, 0, 0);
}
