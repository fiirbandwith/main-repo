/**
 * BackgroundScene
 * Randează pe un <canvas> un apus Vaporwave/Outrun la malul Mării Negre:
 * - cer nocturn-violet spre orizont;
 * - soare cu gradient (#d4ff50 -> #ff5ce1 -> #f12aff) și dungi orizontale;
 * - reflexii animate pe apă și silueta digului din Costinești;
 * - 3D perspective Sun Grid verde neon / fuchsia cu paralaxă la scroll.
 */
export class BackgroundScene {
  private canvas: HTMLCanvasElement;
  private ctx: CanvasRenderingContext2D;
  private time = 0;
  private scrollOffset = 0;
  private width = 0;
  private height = 0;
  private rafId = 0;

  constructor(canvas: HTMLCanvasElement, ctx: CanvasRenderingContext2D) {
    this.canvas = canvas;
    this.ctx = ctx;
  }

  start(): void {
    this.resize();
    this.onScroll();
    window.addEventListener("resize", this.resize, { passive: true });
    window.addEventListener("scroll", this.onScroll, { passive: true });
    this.rafId = requestAnimationFrame(this.render);
  }

  destroy(): void {
    cancelAnimationFrame(this.rafId);
    window.removeEventListener("resize", this.resize);
    window.removeEventListener("scroll", this.onScroll);
  }

  private onScroll = (): void => {
    this.scrollOffset = window.scrollY || document.documentElement.scrollTop || 0;
  };

  private resize = (): void => {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.width = window.innerWidth;
    this.height = window.innerHeight;
    this.canvas.width = Math.floor(this.width * dpr);
    this.canvas.height = Math.floor(this.height * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };

  private drawSky(horizonY: number): void {
    const { ctx, width } = this;
    const skyGrad = ctx.createLinearGradient(0, 0, 0, horizonY);
    skyGrad.addColorStop(0, "#07050a");
    skyGrad.addColorStop(0.55, "#150824");
    skyGrad.addColorStop(1, "#2c0d42");
    ctx.fillStyle = skyGrad;
    ctx.fillRect(0, 0, width, horizonY);
  }

  private drawSunset(centerX: number, horizonY: number): void {
    const { ctx, width, height } = this;
    const isMobile = width < 768;
    const radius = isMobile
      ? Math.min(width * 0.36, 155)
      : Math.min(width * 0.18, height * 0.29, 230);
    const sunY = horizonY - radius * 0.34;

    // Halou luminos în jurul soarelui
    const halo = ctx.createRadialGradient(centerX, sunY, radius * 0.25, centerX, sunY, radius * 1.9);
    halo.addColorStop(0, "rgba(241, 42, 255, 0.45)");
    halo.addColorStop(0.5, "rgba(255, 92, 225, 0.16)");
    halo.addColorStop(1, "rgba(7, 5, 10, 0)");
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(centerX, sunY, radius * 1.9, 0, Math.PI * 2);
    ctx.fill();

    // Discul solar cu gradient și dungi specifice apusului Outrun
    ctx.save();
    ctx.beginPath();
    ctx.arc(centerX, sunY, radius, 0, Math.PI * 2);
    ctx.clip();

    const sunGrad = ctx.createLinearGradient(0, sunY - radius, 0, sunY + radius);
    sunGrad.addColorStop(0, "#d4ff50");
    sunGrad.addColorStop(0.5, "#ff5ce1");
    sunGrad.addColorStop(1, "#f12aff");
    ctx.fillStyle = sunGrad;
    ctx.fillRect(centerX - radius, sunY - radius, radius * 2, radius * 2);

    ctx.fillStyle = "#2c0d42";
    const stripes = 6;
    for (let i = 0; i < stripes; i++) {
      const ratio = i / stripes;
      const stripeY = sunY + radius * (0.06 + ratio * 0.86);
      const stripeH = 2 + i * 2.3;
      ctx.fillRect(centerX - radius, stripeY, radius * 2, stripeH);
    }
    ctx.restore();
  }

  private drawSeaAndSunGrid(centerX: number, horizonY: number): void {
    const { ctx, width, height, time } = this;
    const seaH = height - horizonY;

    // Baza mării întunecate
    const seaGrad = ctx.createLinearGradient(0, horizonY, 0, height);
    seaGrad.addColorStop(0, "#120720");
    seaGrad.addColorStop(1, "#07050a");
    ctx.fillStyle = seaGrad;
    ctx.fillRect(0, horizonY, width, seaH);

    // Reflexii sclipitoare ale apusului pe valuri
    const reflWidth = Math.min(width * 0.34, 300);
    for (let i = 0; i < 20; i++) {
      const t = i / 20;
      const y = horizonY + 4 + t * seaH * 0.85;
      const sway = Math.sin(time * 2.1 + i * 0.85) * (8 + t * 24);
      const w = reflWidth * (1 - t * 0.72);
      ctx.fillStyle = i % 2 === 0 ? "#ff5ce1" : "#d4ff50";
      ctx.globalAlpha = 0.25 * (1 - t * 0.65);
      ctx.fillRect(centerX - w / 2 + sway, y, w, 2 + t * 2.2);
    }
    ctx.globalAlpha = 1;

    // Silueta subtilă a digului din Costinești la orizont
    ctx.fillStyle = "rgba(7, 5, 10, 0.88)";
    ctx.beginPath();
    ctx.moveTo(0, horizonY);
    ctx.lineTo(width * 0.24, horizonY);
    ctx.lineTo(width * 0.31, horizonY - 7);
    ctx.lineTo(width * 0.35, horizonY - 7);
    ctx.lineTo(width * 0.38, horizonY);
    ctx.lineTo(width, horizonY);
    ctx.lineTo(width, horizonY + 4);
    ctx.lineTo(0, horizonY + 4);
    ctx.closePath();
    ctx.fill();

    // Linia orizontului iluminată fuchsia
    ctx.strokeStyle = "#f12aff";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, horizonY);
    ctx.lineTo(width, horizonY);
    ctx.stroke();

    // 3D Perspective Sun Grid pe suprafața mării
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, horizonY, width, seaH);
    ctx.clip();

    // Raze longitudinale (convergente spre punctul de fugă)
    const numCols = 22;
    const spread = width * 1.5;
    for (let i = -numCols; i <= numCols; i++) {
      const ratio = i / numCols;
      const topX = centerX + ratio * (width * 0.16);
      const bottomX = centerX + ratio * spread;
      ctx.strokeStyle = i % 4 === 0 ? "rgba(241, 42, 255, 0.45)" : "rgba(86, 255, 80, 0.38)";
      ctx.lineWidth = i % 4 === 0 ? 1.4 : 1.1;
      ctx.beginPath();
      ctx.moveTo(topX, horizonY);
      ctx.lineTo(bottomX, height);
      ctx.stroke();
    }

    // Linii orizontale în perspectivă animată spre privitor
    const numRows = 14;
    const speed = (time * 0.32) % 1;
    for (let r = 0; r < numRows; r++) {
      const progress = (r + speed) / numRows;
      const eased = Math.pow(progress, 2.25);
      const y = horizonY + eased * seaH;
      ctx.strokeStyle = "rgba(86, 255, 80, 0.42)";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(width, y);
      ctx.stroke();
    }

    ctx.restore();
  }

  private render = (): void => {
    this.time += 0.016;
    const { ctx, width, height, scrollOffset } = this;
    ctx.clearRect(0, 0, width, height);

    const horizonY = Math.round(height * 0.56);
    const parallaxX = Math.max(-width * 0.12, Math.min(width * 0.12, -scrollOffset * 0.035));
    const sidebarOffset = width >= 1024 ? 130 : 0;
    const centerX = width * 0.5 + sidebarOffset + parallaxX;

    this.drawSky(horizonY);
    this.drawSunset(centerX, horizonY);
    this.drawSeaAndSunGrid(centerX, horizonY);

    this.rafId = requestAnimationFrame(this.render);
  };
}
