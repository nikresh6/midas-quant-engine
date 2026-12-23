"use client";
import {useEffect, useImperativeHandle, useRef} from "react";
import {day, finite} from "../../lib/v5.mjs";
import {useApp} from "./ui";

const FONT = '"Geist Variable", system-ui, sans-serif', MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** Phones show fewer days, so candles stay readable. Drag for the rest. */
export const narrow = () => typeof innerWidth === "number" && innerWidth < 700;
export const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
export function ease(ms, step, done) {
  if (still()) { step(1); done?.(); return () => {}; }
  const start = performance.now(); let on = true;
  const go = now => { if (!on) return; const t = Math.min(1, (now - start) / ms); step(1 - (1 - t) ** 3); t < 1 ? requestAnimationFrame(go) : done?.(); };
  requestAnimationFrame(go);
  return () => { on = false; };
}
const NAMES = {bg: "--deck", ink: "--ivory", dim: "--ivory-2", faint: "--ivory-3", line: "--line", raised: "--raised-2", gold: "--gold", violet: "--violet", up: "--up", down: "--down", spy: "--spy", edge: "--edge", goldInk: "--gold-ink"};
const colours = () => { const s = getComputedStyle(document.documentElement); return Object.fromEntries(Object.entries(NAMES).map(([k, v]) => [k, s.getPropertyValue(v).trim()])); };
export const fade = (hex, a) => { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${n >> 8 & 255},${n & 255},${a})`; };

/** One canvas for every story chart. Drag moves through time, pinch or buttons zoom, hover or arrow keys read a day. */
class Chart {
  constructor(el) {
    this.el = el; this.cv = el.querySelector("canvas"); this.g = this.cv.getContext("2d"); this.hover = null; this.cut = null; this.reveal = 1; this.o = {}; this.c = colours();
    this.ro = new ResizeObserver(() => this.draw()); this.ro.observe(el);
    let drag = null; const c = this.cv;
    c.onpointerdown = e => { drag = {x: e.clientX, a: this.a, b: this.b, moved: false}; c.setPointerCapture(e.pointerId); };
    c.onpointermove = e => {
      const r = c.getBoundingClientRect();
      if (drag && this.o.pan) { const dx = e.clientX - drag.x; if (Math.abs(dx) > 4) drag.moved = true; const s = Math.round(-dx / (this.W / (drag.b - drag.a + 1))); if (drag.moved) this.view(drag.a + s, drag.b + s); }
      this.mx = e.clientX - r.left; this.my = e.clientY - r.top; this.point(Math.round(this.a + this.mx / this.step));
    };
    c.onpointerup = () => { const d = drag; drag = null; if (d && !d.moved) this.o.onClick?.(this.hover, this); };
    c.onpointercancel = () => { drag = null; };
    c.onpointerleave = () => { this.mx = null; this.point(null); };
    this.wheel = e => { if (!this.o.pan) return; if (e.ctrlKey) { e.preventDefault(); this.zoom(e.deltaY > 0 ? 1.12 : .89); } else if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) { e.preventDefault(); const s = Math.sign(e.deltaX) * 2; this.view(this.a + s, this.b + s); } };
    c.addEventListener("wheel", this.wheel, {passive: false});
    el.onkeydown = e => {
      const s = {ArrowLeft: -1, ArrowRight: 1}[e.key];
      if (s) { e.preventDefault(); this.mx = null; const i = (this.hover ?? this.last()) + s; if (this.o.pan && i < this.a) this.view(this.a - 5, this.b - 5); this.point(i); }
      if (e.key === "Enter" && this.hover !== null) this.o.onClick?.(this.hover, this);
      if (e.key === "Escape") this.point(null);
    };
    el.onblur = () => this.point(null);
  }
  destroy() { this.ro.disconnect(); this.cv.removeEventListener("wheel", this.wheel); this.gone = true; }
  end() { return this.o.dates.length - 1; }
  last() { return Math.min(this.end(), this.b); }
  point(i) { this.hover = i === null ? null : Math.max(Math.ceil(this.a), Math.min(this.last(), i)); this.o.onHover?.(this.hover, this); this.draw(); }
  view(a, b) { const n = b - a, min = this.o.min || 0, max = this.end() + (this.o.future || 0); if (a < min) { a = min; b = a + n; } if (b > max) { b = max; a = b - n; } this.a = Math.max(min, a); this.b = b; this.draw(); }
  zoom(k) { const n = Math.max(24, Math.min(420, Math.round((this.b - this.a) * k))); this.view(this.b - n, this.b); }
  X(i) { return (i - this.a) * this.step; }
  Y(v) { return this.top + (this.hi - v) / (this.hi - this.lo) * (this.H - this.top - this.bot); }
  line(v, color, width = 2, dash = [], {from = this.a, to = this.b, glow = 0} = {}) {
    const g = this.g; g.save(); g.beginPath(); let on = false;
    for (let i = Math.max(0, Math.floor(from)); i <= Math.min(v.length - 1, to); i++) { if (!finite(v[i])) { on = false; continue; } on ? g.lineTo(this.X(i), this.Y(v[i])) : g.moveTo(this.X(i), this.Y(v[i])); on = true; }
    g.strokeStyle = color; g.lineWidth = width; g.lineJoin = g.lineCap = "round"; g.setLineDash(dash); if (glow) { g.shadowColor = fade(color, .55); g.shadowBlur = glow; } g.stroke(); g.restore();
  }
  text(s, x, y, color = this.c.faint, align = "left", size = 13, weight = 400) { const g = this.g; g.font = `${weight} ${size}px ${FONT}`; g.fillStyle = color; g.textAlign = align; g.textBaseline = "middle"; g.fillText(s, x, y); }
  tag(s, x, y, bg, fg) { const g = this.g; g.font = `500 13px ${FONT}`; const w = g.measureText(s).width + 14; g.fillStyle = bg; g.beginPath(); g.roundRect(x, y - 11, w, 22, 6); g.fill(); this.text(s, x + 7, y + 1, fg, "left", 13, 500); return w; }
  draw() {
    if (this.gone || !this.o.dates) return;
    const r = this.el.getBoundingClientRect(); if (!r.width || !r.height) return;
    const k = devicePixelRatio || 1, g = this.g, w = Math.round(r.width * k), h = Math.round(r.height * k);
    if (this.cv.width !== w || this.cv.height !== h) { this.cv.width = w; this.cv.height = h; }
    g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, r.width, r.height);
    this.H = r.height; this.top = this.o.top ?? 24; this.bot = 30; this.W = r.width - (this.o.right ?? 62); this.step = this.W / Math.max(1, this.b - this.a);
    let lo = Infinity, hi = -Infinity; for (const v of this.o.range(Math.max(0, Math.floor(this.a)), this.last(), this)) { if (!finite(v)) continue; if (v < lo) lo = v; if (v > hi) hi = v; }
    if (!finite(lo)) return;
    const m = (hi - lo || Math.abs(hi) * .02 || 1) * .06; this.lo = lo - m; this.hi = hi + m;
    const raw = (this.hi - this.lo) / 4, p = 10 ** Math.floor(Math.log10(raw)), st = [1, 2, 5, 10].map(x => x * p).find(x => x >= raw);
    if (!this.o.bare) for (let v = Math.ceil(this.lo / st) * st; v < this.hi; v += st) { const y = Math.round(this.Y(v)) + .5; g.strokeStyle = this.c.line; g.lineWidth = 1; g.beginPath(); g.moveTo(0, y); g.lineTo(this.W, y); g.stroke(); this.text(this.o.format ? this.o.format(v) : v.toFixed(st < 1 ? 1 : 0), this.W + 10, y); }
    const D = this.o.dates; let px = -99;
    if (this.o.months !== false) for (let i = Math.max(1, Math.ceil(this.a)); i <= this.last(); i++) if (D[i].slice(0, 7) !== D[i - 1].slice(0, 7)) { const x = this.X(i); if (x - px > 64 && x < this.W - 20) { this.text(MONTHS[+D[i].slice(5, 7) - 1] + (D[i].slice(5, 7) === "01" ? " " + D[i].slice(0, 4) : ""), x, this.H - 12); px = x; } }
    g.save(); g.beginPath(); g.rect(0, 0, (this.W + (this.o.bleed || 0)) * this.reveal, this.H - this.bot + 4); g.clip(); this.o.paint(this, g, this.c); g.restore();
    if (this.hover !== null) {
      const x = this.X(this.hover); g.strokeStyle = fade(this.c.ink, .35); g.lineWidth = 1; g.setLineDash([3, 4]); g.beginPath(); g.moveTo(x, 0); g.lineTo(x, this.H - this.bot); g.stroke(); g.setLineDash([]);
      const s = day(D[this.hover]); g.font = `500 13px ${FONT}`; const tw = g.measureText(s).width + 14; this.tag(s, Math.max(0, Math.min(this.W - tw, x - tw / 2)), this.H - 13, this.c.raised, this.c.ink);
    }
    this.o.after?.(this, g, this.c);
  }
  candles(m, cut = Infinity) {
    const g = this.g, w = Math.max(1.5, Math.min(13, this.step * .64));
    for (let i = Math.max(0, Math.floor(this.a)); i <= this.last(); i++) {
      if (![m.open[i], m.high[i], m.low[i], m.close[i]].every(finite)) continue;
      const x = this.X(i), up = m.close[i] >= m.open[i]; g.globalAlpha = i > cut ? .13 : 1; g.fillStyle = g.strokeStyle = up ? this.c.up : this.c.down; g.lineWidth = 1.2; g.beginPath(); g.moveTo(x, this.Y(m.high[i])); g.lineTo(x, this.Y(m.low[i])); g.stroke();
      g.beginPath(); g.roundRect(x - w / 2, this.Y(Math.max(m.open[i], m.close[i])), w, Math.max(1.5, Math.abs(this.Y(m.open[i]) - this.Y(m.close[i]))), Math.min(2, w / 3)); g.fill();
    }
    g.globalAlpha = 1;
  }
  arrow(i, v, up, label, color) {
    const g = this.g, x = this.X(i), y = this.Y(v) + (up ? 12 : -12), d = up ? 1 : -1; g.fillStyle = color; g.beginPath(); g.moveTo(x, y); g.lineTo(x - 7, y + 12 * d); g.lineTo(x + 7, y + 12 * d); g.closePath(); g.fill();
    if (label) { g.font = `500 13px ${FONT}`; const w = g.measureText(label).width + 14; this.tag(label, Math.max(0, Math.min(this.W - w, x - w / 2)), y + 25 * d, color, color === this.c.gold ? this.c.goldInk : this.c.bg); }
  }
}

/** `options` is read on every draw. Change `from` to move the view. The chart instance is exposed through `handle`. */
export default function Stage({options, from, height, label, handle, className = "", reveal}) {
  const el = useRef(null), chart = useRef(null), {theme} = useApp();
  useImperativeHandle(handle, () => chart.current, []);
  useEffect(() => { const c = chart.current = new Chart(el.current); return () => c.destroy(); }, []);
  useEffect(() => {
    const c = chart.current; c.o = options; c.c = colours();
    const end = options.dates.length - 1 + (options.future || 0), start = Math.max(options.min || 0, from);
    if (c.b === undefined) { c.a = start; c.b = end; c.from = from; c.dates = options.dates; if (reveal) { c.reveal = 0; return ease(1100, t => { c.reveal = t; c.draw(); }); } }
    else if (c.from !== from || c.dates !== options.dates) { const a = c.dates === options.dates ? c.a : start; c.b = end; c.from = from; c.dates = options.dates; c.reveal = 1; return ease(420, t => { c.a = a + (start - a) * t; c.draw(); }); }
    c.from = from; c.dates = options.dates; c.reveal = 1; c.draw();
  });
  useEffect(() => { document.fonts?.ready.then(() => chart.current?.draw()); }, []);
  useEffect(() => { const c = chart.current; c.c = colours(); c.draw(); }, [theme]);
  return <div ref={el} className={`stage-chart ${className}`} style={{height}} tabIndex={0} role="img" aria-label={`${label} Use left and right arrow keys to read each day.`}><canvas aria-hidden="true" /></div>;
}
