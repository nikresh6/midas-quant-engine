"use client";
import {useEffect, useId, useLayoutEffect, useMemo, useRef, useState} from "react";
import {createChart, CandlestickSeries, HistogramSeries, LineSeries, LineStyle, createSeriesMarkers} from "lightweight-charts";
import {REGIMES, SLEEVES, bp, day, edgeCurve, finite, num, pct, share, usd} from "../../lib/v5.mjs";
import {useApp} from "./ui";

export function useWidth(initial = 640) {
  const ref = useRef(null), [width, set] = useState(initial);
  useLayoutEffect(() => {
    if (!ref.current) return;
    const o = new ResizeObserver(([e]) => set(Math.max(120, Math.round(e.contentRect.width))));
    o.observe(ref.current);
    return () => o.disconnect();
  }, []);
  return [ref, width];
}
export function ticks(low, high, count = 4) {
  const span = high - low || 1, raw = span / count, power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * power).find(s => span / s <= count) || raw;
  const out = [];
  for (let v = Math.ceil(low / step) * step; v <= high + 1e-9; v += step) out.push(Math.abs(v) < 1e-12 ? 0 : v);
  return out;
}
/** SVG path that breaks at missing values instead of bridging them. */
export function path(values, x, y) {
  let d = "", pen = false;
  values.forEach((v, i) => { if (!finite(v)) { pen = false; return; } d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; pen = true; });
  return d;
}

/** Multi-series line chart with crosshair, keyboard reading and a table of the same data. */
export function Lines({dates, series, height = 260, format = v => num(v, 1), baseline, floor, ceiling, label, tableFormat}) {
  const [ref, width] = useWidth(), [at, setAt] = useState(null), clip = useId().replaceAll(":", "");
  const all = series.flatMap(s => s.values).filter(finite);
  if (all.length < 2) return <div ref={ref} className="chart-empty">The line starts once two closes are recorded.</div>;
  let low = Math.min(...all, baseline ?? Infinity), high = Math.max(...all, baseline ?? -Infinity);
  const least = Math.abs(high) * .02 || 1; if (high - low < least) { const middle = (high + low) / 2; low = middle - least / 2; high = middle + least / 2; }
  const room = (high - low) * .08; low -= room; high += room;
  if (finite(floor)) low = floor; if (finite(ceiling)) high = Math.max(high, ceiling);
  const years = new Date(dates.at(-1)) - new Date(dates[0]) > 300 * 864e5;
  const right = 56, bottom = 24, top = 8, w = width - right, h = height - bottom;
  const x = i => dates.length < 2 ? 0 : i / (dates.length - 1) * (w - 6) + 2, y = v => top + (high - v) / (high - low) * (h - top);
  const move = e => { const box = e.currentTarget.getBoundingClientRect(); setAt(Math.max(0, Math.min(dates.length - 1, Math.round((e.clientX - box.left - 2) / (w - 6) * (dates.length - 1))))); };
  const key = e => { const step = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (step) { e.preventDefault(); setAt(i => Math.max(0, Math.min(dates.length - 1, (i ?? dates.length - 1) + step))); } if (e.key === "Escape") setAt(null); };
  const shown = at ?? dates.length - 1;
  const marks = dates.length > 8 ? [0, .33, .66].map(f => Math.round(f * (dates.length - 1))) : [0];
  return <figure className="lines" ref={ref}>
    <figcaption>
      <span className="lines-date">{day(dates[shown], true)}</span>
      {series.map(s => <span key={s.key} className="key"><svg viewBox="0 0 18 4" aria-hidden="true"><line x1="1" x2="17" y1="2" y2="2" stroke={`var(${s.token})`} strokeWidth="2.4" strokeLinecap="round" strokeDasharray={s.dashed ? "3 4" : undefined} /></svg>{s.label}<b>{finite(s.values[shown]) ? format(s.values[shown]) : "no value"}</b></span>)}
    </figcaption>
    <svg width={width} height={height} role="img" aria-label={`${label}. Use left and right arrow keys to read values.`} tabIndex={0} onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)} onKeyDown={key} onBlur={() => setAt(null)}>
      <defs><clipPath id={clip}><rect className="reveal" width={w + 4} height={height} /></clipPath></defs>
      {ticks(low, high).map(v => <g key={v}><line className="grid" x1="0" x2={w} y1={y(v)} y2={y(v)} /><text className="axis" x={w + 8} y={y(v) + 4}>{format(v)}</text></g>)}
      {finite(baseline) && <line className="baseline" x1="0" x2={w} y1={y(baseline)} y2={y(baseline)} />}
      {marks.map((i, k) => <text key={k} className="axis" x={x(i)} y={height - 5}>{day(dates[i], years)}</text>)}
      <text className="axis" x={w} y={height - 5} textAnchor="end">{day(dates.at(-1), years)}</text>
      <g clipPath={`url(#${clip})`}>{[...series].reverse().map(s => <path key={s.key} className="series" d={path(s.values, x, y)} stroke={`var(${s.token})`} strokeDasharray={s.dashed ? "3 5" : undefined} />)}</g>
      {at !== null && <g className="cross"><line x1={x(at)} x2={x(at)} y1={top} y2={h} />{series.map(s => finite(s.values[at]) && <circle key={s.key} cx={x(at)} cy={y(s.values[at])} r="4.5" fill={`var(${s.token})`} />)}</g>}
    </svg>
    <details className="as-table"><summary>Show as table</summary><div className="table"><table><thead><tr><th>Date</th>{series.map(s => <th key={s.key} className="n">{s.label}</th>)}</tr></thead><tbody>{dates.map((d, i) => i).reverse().slice(0, 120).map(i => <tr key={dates[i]}><td>{day(dates[i], true)}</td>{series.map(s => <td className="n" key={s.key}>{finite(s.values[i]) ? (tableFormat || format)(s.values[i]) : "No value"}</td>)}</tr>)}</tbody></table>{dates.length > 120 && <p className="note">Latest 120 of {dates.length} points.</p>}</div></details>
  </figure>;
}
export function Spark({values, token = "--c1", width = 120, height = 34}) {
  const v = (values || []).filter(finite);
  if (v.length < 2) return <span className="faint">No prices</span>;
  const low = Math.min(...v), high = Math.max(...v), x = i => i / (values.length - 1) * (width - 6) + 2, y = a => 3 + (high - a) / (high - low || 1) * (height - 6);
  return <svg className="spark" width={width} height={height} aria-hidden="true"><path d={path(values, x, y)} stroke={`var(${token})`} /><circle cx={x(values.length - 1)} cy={y(values.at(-1))} r="2.6" fill={`var(${token})`} /></svg>;
}
/** Estimate with its uncertainty on a shared zero line. */
export function Interval({low, value, high, scale, prior, token = "--c1"}) {
  const x = v => 50 + Math.max(-1, Math.min(1, v / scale)) * 48;
  return <svg className="interval" viewBox="0 0 100 20" preserveAspectRatio="none" aria-hidden="true">
    <line className="zero" x1="50" x2="50" y1="1" y2="19" /><line x1={x(low)} x2={x(high)} y1="10" y2="10" stroke={`var(${token})`} className="range" />
    {finite(prior) && <line className="prior" x1={x(prior)} x2={x(prior)} y1="4" y2="16" />}<line x1={x(value)} x2={x(value)} y1="4.5" y2="15.5" stroke={`var(${token})`} className="point" /></svg>;
}
/** The decision rule itself: the belief about edge, the cost it must beat, and the area that decides. */
export function EdgeDistribution({edge, sd, cost, probability, needed}) {
  const [ref, width] = useWidth(), id = useId().replaceAll(":", "");
  const points = edgeCurve(edge, sd, cost);
  if (!points.length) return null;
  const height = 168, base = height - 30, low = points[0].x, high = points.at(-1).x;
  const x = v => 6 + (v - low) / (high - low) * (width - 12), y = v => base - v * (base - 26);
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(p.x).toFixed(1)},${y(p.y).toFixed(1)}`).join("");
  return <div ref={ref} className="edge"><svg width={width} height={height} role="img" aria-label={`Estimated edge ${bp(edge)}, give or take ${sd.toFixed(0)}. ${share(probability)} of the belief lies above the ${cost} basis point cost. ${share(needed)} is needed.`}>
    <defs><clipPath id={id}><rect x={x(cost)} y="0" width={Math.max(0, width - x(cost))} height={base} /></clipPath></defs>
    <path className="edge-all" d={`${d}L${x(high)},${base}L${x(low)},${base}Z`} /><path className="edge-win" clipPath={`url(#${id})`} d={`${d}L${x(high)},${base}L${x(low)},${base}Z`} /><path className="edge-line" d={d} />
    <line className="edge-axis" x1="0" x2={width} y1={base} y2={base} />
    <line className="edge-cost" x1={x(cost)} x2={x(cost)} y1="22" y2={base} /><text x={x(cost)} y="14" textAnchor="middle">Cost {cost} bp</text>
    <line className="edge-mean" x1={x(edge)} x2={x(edge)} y1={y(1)} y2={base} /><text x={Math.max(60, Math.min(width - 60, x(edge)))} y={height - 10} textAnchor="middle">Best estimate {bp(edge)}</text>
  </svg></div>;
}

const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const alpha = (hex, a) => { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${n >> 8 & 255},${n & 255},${a})`; };
const LANE = 22, WEIGHT = 66;

/** Candles from recorded bars, the engine's own thresholds, recorded fills, and one lane per rule. */
export function PriceChart({market, overlays, markers, range, onMarker, onHover}) {
  const {theme} = useApp();
  const host = useRef(null), canvas = useRef(null), live = useRef({});
  const hasLanes = Boolean(market.sleeves);
  const lanes = useMemo(() => hasLanes ? [["regime", "Market state"], ...Object.entries(SLEEVES)] : [], [hasLanes]);
  const laneHeight = lanes.length * LANE + WEIGHT + 8;
  live.current.onMarker = onMarker; live.current.onHover = onHover; live.current.markers = markers;

  useEffect(() => {
    const line = css("--line"), text = css("--ivory-3");
    const chart = createChart(host.current, {autoSize: true, layout: {background: {color: "transparent"}, textColor: text, fontFamily: '"Geist Variable", system-ui, sans-serif', fontSize: 12, panes: {separatorColor: line}},
      grid: {vertLines: {visible: false}, horzLines: {color: alpha(line, .6)}}, rightPriceScale: {borderVisible: false, scaleMargins: {top: .08, bottom: .2}}, timeScale: {borderVisible: false, rightOffset: 4, minBarSpacing: 1.2},
      crosshair: {mode: 0, vertLine: {color: css("--ivory-3"), width: 1, style: LineStyle.Solid, labelBackgroundColor: css("--raised-2")}, horzLine: {color: css("--ivory-3"), style: LineStyle.Dotted, labelBackgroundColor: css("--raised-2")}},
      handleScroll: {vertTouchDrag: false}});
    const up = css("--candle-up"), down = css("--candle-down");
    const candles = chart.addSeries(CandlestickSeries, {upColor: up, borderUpColor: up, wickUpColor: up, downColor: down, borderDownColor: down, wickDownColor: down, priceLineVisible: false});
    candles.setData(market.dates.map((time, i) => ({time, open: market.open[i], high: market.high[i], low: market.low[i], close: market.close[i]})));
    const volume = chart.addSeries(HistogramSeries, {priceScaleId: "volume", priceFormat: {type: "volume"}, lastValueVisible: false, priceLineVisible: false});
    volume.priceScale().applyOptions({scaleMargins: {top: .86, bottom: 0}});
    volume.setData(market.dates.flatMap((time, i) => finite(market.volume?.[i]) ? [{time, value: market.volume[i], color: alpha(market.close[i] >= market.open[i] ? up : down, .28)}] : []));
    const plugin = createSeriesMarkers(candles, []);
    chart.subscribeClick(p => { const m = live.current.markers.find(f => f.id === p.hoveredObjectId); if (m) live.current.onMarker(m); });
    chart.subscribeCrosshairMove(p => { live.current.index = p.logical != null && p.point ? Math.max(0, Math.min(market.dates.length - 1, Math.round(p.logical))) : null; live.current.onHover(live.current.index); live.current.draw?.(); });
    Object.assign(live.current, {chart, candles, plugin, lines: []});
    return () => { live.current.chart = null; chart.remove(); };
  }, [market, theme]);

  useEffect(() => {
    const {chart} = live.current;
    if (!chart) return;
    live.current.lines.forEach(s => chart.removeSeries(s));
    const make = (key, token, options = {}) => { const s = chart.addSeries(LineSeries, {color: css(token), lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, ...options}); s.setData(market.dates.map((time, i) => finite(market.indicators[key][i]) ? {time, value: market.indicators[key][i]} : {time})); return s; };
    const want = market.indicators ? overlays : [];
    live.current.lines = [...want.includes("averages") ? [make("sma_fast", "--c3"), make("sma_slow", "--c2")] : [], ...want.includes("channel") ? [make("channel_high", "--ivory-2", {lineWidth: 1, lineStyle: LineStyle.Dashed}), make("channel_low", "--ivory-2", {lineWidth: 1, lineStyle: LineStyle.Dashed})] : [], ...want.includes("pullback") ? [make("sma_pullback", "--c4", {lineWidth: 1})] : []];
  }, [market, overlays, theme]);

  useEffect(() => {
    live.current.plugin?.setMarkers(markers.map(m => ({id: m.id, time: m.session, position: m.side === "buy" ? "belowBar" : "aboveBar", shape: m.side === "buy" ? "arrowUp" : "arrowDown", color: css(m.side === "buy" ? "--gold" : "--down"), size: 1.4})));
  }, [markers, market, theme]);

  useEffect(() => {
    const n = market.dates.length;
    live.current.chart?.timeScale().setVisibleLogicalRange({from: Math.max(-1, n - (range || n)), to: n + 3});
  }, [range, market, theme]);

  useEffect(() => {
    if (!hasLanes) return;
    const {chart} = live.current, el = canvas.current;
    const palette = Object.fromEntries(Object.entries(REGIMES).map(([k, r]) => [k, css(r.token)])), emerald = css("--c1"), dim = css("--ivory-3"), ink = css("--ivory"), line = css("--line");
    const best = market.dates.map((_, i) => Object.keys(REGIMES).reduce((a, b) => (market.regimes[b][i] ?? 0) > (market.regimes[a][i] ?? 0) ? b : a));
    const top = Math.max(.05, ...market.base_weight.filter(finite), ...market.model_weight.filter(finite)) * 1.1;
    const draw = () => {
      const scale = chart.timeScale(), ratio = devicePixelRatio || 1, width = el.clientWidth, plot = scale.width();
      if (el.width !== Math.round(width * ratio)) { el.width = Math.round(width * ratio); el.height = Math.round(laneHeight * ratio); }
      const g = el.getContext("2d");
      g.setTransform(ratio, 0, 0, ratio, 0, 0); g.clearRect(0, 0, width, laneHeight);
      const span = scale.getVisibleLogicalRange();
      if (!span || !plot) return;
      const from = Math.max(0, Math.floor(span.from)), to = Math.min(market.dates.length - 1, Math.ceil(span.to)), size = plot / (span.to - span.from || 1);
      g.save(); g.beginPath(); g.rect(0, 0, plot, laneHeight); g.clip();
      lanes.forEach(([key], row) => {
        const y = row * LANE;
        g.fillStyle = alpha(line, .5); g.fillRect(0, y + 3, plot, LANE - 6);
        for (let i = from; i <= to; i++) {
          const value = key === "regime" ? 1 : market.sleeves[key][i];
          if (!value) continue;
          const x = scale.logicalToCoordinate(i);
          g.fillStyle = key === "regime" ? palette[best[i]] : alpha(emerald, .18 + .82 * value);
          g.fillRect(x - size / 2, y + 3, size + .6, LANE - 6);
        }
      });
      const y0 = lanes.length * LANE + 24, yOf = v => y0 + WEIGHT - 24 - v / top * (WEIGHT - 28);
      for (const [key, color, dash, w] of [["base_weight", dim, [3, 3], 1.5], ["model_weight", ink, [], 2]]) {
        g.beginPath(); g.strokeStyle = color; g.lineWidth = w; g.setLineDash(dash);
        for (let i = from; i <= to; i++) { const v = market[key][i], x = scale.logicalToCoordinate(i); if (finite(v)) i === from ? g.moveTo(x, yOf(v)) : g.lineTo(x, yOf(v)); }
        g.stroke();
      }
      g.setLineDash([]);
      if (live.current.index != null) { const x = scale.logicalToCoordinate(live.current.index); g.fillStyle = dim; g.fillRect(x, 0, 1, laneHeight); }
      g.restore();
    };
    live.current.draw = draw;
    const scale = chart.timeScale();
    scale.subscribeVisibleLogicalRangeChange(draw); scale.subscribeSizeChange(draw);
    const frame = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(frame); live.current.draw = null; if (live.current.chart) { scale.unsubscribeVisibleLogicalRangeChange(draw); scale.unsubscribeSizeChange(draw); } };
  }, [market, theme, hasLanes, lanes, laneHeight]);

  const last = market.dates.length - 1;
  return <div className="price">
    <div ref={host} className="price-host" role="img" aria-label={`${market.symbol} daily candles from ${day(market.dates[0], true)} to ${day(market.dates[last], true)}, last close ${usd(market.close[last])}, ${plural(markers.length)}`} />
    {hasLanes && <div className="lanes" style={{height: laneHeight}}><canvas ref={canvas} style={{height: laneHeight}} aria-hidden="true" />
      {lanes.map(([k, label], i) => <span key={k} style={{top: i * LANE + 3}}>{label}</span>)}<span style={{top: lanes.length * LANE + 4}}>Weight in the model, dashed without timing</span></div>}
  </div>;
}
const plural = n => `${n} recorded simulated fill${n === 1 ? "" : "s"}`;

/** What followed the nearest past states, with today's lead-in. Context, not a forecast. */
export function AnaloguePaths({data}) {
  const [ref, width] = useWidth(), [active, setActive] = useState(null);
  const height = 250, right = 52, w = width - right, h = height - 26;
  const before = i => -63 + 7 * i, after = i => 3 * i;
  const all = [...data.current_path, ...data.matches.flatMap(m => [...m.before, ...m.path]), 0];
  const low = Math.min(...all), high = Math.max(...all);
  const x = s => (s + 63) / (63 + data.horizon) * (w - 4) + 2, y = v => 10 + (high - v) / (high - low || 1) * (h - 18);
  const make = m => [...m.before.map((v, i) => [before(i), v]), ...m.path.map((v, i) => [after(i), v])].map(([s, v], i) => `${i ? "L" : "M"}${x(s).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const now = [...data.current_path.map((v, i) => [before(i), v]), [0, 0]].map(([s, v], i) => `${i ? "L" : "M"}${x(s).toFixed(1)},${y(v).toFixed(1)}`).join("");
  return <div className="analogue" ref={ref}><svg width={width} height={height} role="img" aria-label={`${data.matches.length} similar past periods for ${data.symbol}. One month later the middle outcome was ${pct(data.summary?.median)}, the worst ${pct(data.summary?.worst)}, the best ${pct(data.summary?.best)}.`}>
    <rect className="future" x={x(0)} y="0" width={w - x(0)} height={h} />
    {ticks(low, high).map(v => <g key={v}><line className="grid" x1="0" x2={w} y1={y(v)} y2={y(v)} /><text className="axis" x={w + 7} y={y(v) + 4}>{pct(v, 0)}</text></g>)}
    {data.matches.map(m => <path key={m.date} className={`past ${active === m.date ? "active" : ""}`} d={make(m)} onPointerEnter={() => setActive(m.date)} onPointerLeave={() => setActive(null)} />)}
    <path className="present" d={now} /><circle cx={x(0)} cy={y(0)} r="4" className="present-dot" />
    <text className="axis" x="2" y={height - 6}>Three months before</text><text className="axis" x={x(0)} y={height - 6} textAnchor="middle">Today</text><text className="axis" x={w} y={height - 6} textAnchor="end">+1 month</text>
  </svg><ul className="analogue-list">{data.matches.map(m => <li key={m.date} className={active === m.date ? "active" : ""} onPointerEnter={() => setActive(m.date)} onPointerLeave={() => setActive(null)}><span>{day(m.date, true)}</span><b className={m.forward_return > 0 ? "up" : "down"}>{pct(m.forward_return, 1)}</b></li>)}</ul></div>;
}
