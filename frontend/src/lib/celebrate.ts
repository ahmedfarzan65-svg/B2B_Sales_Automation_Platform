/** A short burst of paper in the brand colours, for real milestones only (a deal won). */
import { motionAllowed } from "./motion";

export function celebrate() {
  if (!motionAllowed()) return;
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;
  canvas.setAttribute("aria-hidden", "true");
  canvas.style.cssText = "position:fixed;inset:0;pointer-events:none;z-index:100";
  document.body.appendChild(canvas);
  const colors = ["#0E6A70", "#3E9AA0", "#A86A0F", "#1D7A4C", "#8FA3CF"];
  const bits = Array.from({ length: 140 }, (_, i) => {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * 1.7;
    const speed = 7 + Math.random() * 11;
    return {
      x: canvas.width / 2, y: canvas.height * 0.72, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed,
      size: 5 + Math.random() * 6, spin: Math.random() * Math.PI, color: colors[i % colors.length]!,
    };
  });
  const began = performance.now();
  requestAnimationFrame(function draw(now) {
    const age = now - began;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.globalAlpha = Math.max(1 - age / 1600, 0);
    for (const b of bits) {
      b.x += b.vx;
      b.y += b.vy;
      b.vy += 0.34;
      b.vx *= 0.99;
      b.spin += 0.18;
      ctx.save();
      ctx.translate(b.x, b.y);
      ctx.rotate(b.spin);
      ctx.fillStyle = b.color;
      ctx.fillRect(-b.size / 2, -b.size / 4, b.size, b.size / 2);
      ctx.restore();
    }
    if (age < 1600) requestAnimationFrame(draw);
    else canvas.remove();
  });
}
