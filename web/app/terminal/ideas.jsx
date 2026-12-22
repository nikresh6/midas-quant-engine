"use client";
import {useMemo, useState} from "react";
import {bp, day, finite, num, pct, plural, share, usd} from "../../lib/v5.mjs";
import {safeSourceURL} from "../../lib/fund-workspace.mjs";
import {EdgeDistribution} from "./charts";
import {MarketChart} from "./markets";
import {Change, Check, Depth, Evidence, Quiet, Section, Segments, useApp, useResource} from "./ui";

const STATUS = {open: "Holding", ordered: "Buying next open", closed: "Closed", candidate: "Qualified, not bought", watching: "Watching"};
const DECISION = {already_held: "It already holds this company.", position_limit: "The book already holds its maximum number of positions.", group_limit: "Too much of the book would sit in one sector, or the sector is unknown.", size_too_small: "The justified size was too small to bother with."};
const label = c => c.verdict === "rejected" ? "Passed" : STATUS[c.status] || "Watching";
const FILTERS = {all: () => true, acted: c => ["open", "ordered", "closed"].includes(c.status), passed: c => c.verdict === "rejected" || c.status === "candidate", watching: c => c.verdict === "watching"};

function Contributions({rows, edge}) {
  const scale = Math.max(40, ...rows.map(r => Math.abs(r.contribution_bp || 0)));
  return <ul className="contributions">{rows.map((r, i) => <li key={r.key}><span>{r.label}</span><span className="bar" aria-hidden="true">{finite(r.contribution_bp) && <i className={r.contribution_bp < 0 ? "neg" : ""} style={{"--w": Math.abs(r.contribution_bp) / scale, "--delay": `${i * 45}ms`}} />}</span><b>{finite(r.contribution_bp) ? bp(r.contribution_bp) : "Not measured"}</b>
    <Depth from="analyst"><small>{r.meaning}</small></Depth><Depth from="math"><small className="formula">{finite(r.value) ? `${num(r.value)} × ${bp(r.belief_bp)}` : `unknown × ${bp(r.belief_bp)}`}</small></Depth></li>)}
    <li className="total"><span>Best estimate over 20 sessions, against SPY</span><span /><b>{bp(edge)}</b></li></ul>;
}
function Thesis({id}) {
  const {go} = useApp(), {data: t, error, loading} = useResource(`/api/v5/thesis/${encodeURIComponent(id)}`);
  if (!t) return <div className="thesis-empty">{loading ? <span className="pulse">Opening the idea</span> : <Quiet>{error === "Not recorded yet" ? "This idea is not in the record." : `The idea could not be loaded. ${error}.`}</Quiet>}</div>;
  const a = t.assessment, url = safeSourceURL(t.url), outcomes = Object.entries(t.outcomes || {}).sort((x, y) => x[0] - y[0]);
  return <article className="thesis" key={t.id}>
    <p className="thesis-meta"><button className="symbol" onClick={() => go("markets", t.symbol)}>{t.symbol}</button><span>{t.source}</span><span>{day(t.session, true)}</span><b>{label(t)}</b></p>
    <h2 className="thesis-title">{t.title}</h2>
    <p className="thesis-verdict">{t.verdict === "candidate" ? t.decision && t.decision !== "buy_planned" ? `The evidence cleared the bar, but MiDAS did not buy. ${DECISION[t.decision] || ""}` : `MiDAS sees a ${share(a.probability)} chance that this covers its costs, enough for a ${share(a.size, 1)} position.` : t.verdict === "watching" ? "MiDAS records this kind of event to learn from it, but does not trade on it." : `MiDAS passed. ${t.why_not[0] || ""}`}</p>
    {t.owners?.length > 0 && <p className="note">Filed by {t.owners.join(", ")}.</p>}
    {t.excerpt && <blockquote className="excerpt"><p>{t.excerpt}</p><cite>The owner’s stated purpose, from the filing</cite></blockquote>}
    <h3>Does the likely gain cover the cost?</h3><EdgeDistribution edge={a.edge_bp} sd={a.uncertainty_bp} cost={a.cost_bp} probability={a.probability} needed={.7} />
    <p className="note">The shaded area is the chance of beating costs, {share(a.probability)}. It must reach 70%. 100 bp is 1%.</p>
    <h3>Where the estimate comes from</h3><Contributions rows={a.contributions} edge={a.edge_bp} />
    <h3>Is it already in the price?</h3><p>{t.pricing}</p>
    <div className="for-against"><div><h3>For</h3><ul className="plain">{t.support.length ? t.support.map(s => <li key={s}>{s}</li>) : <li>Nothing measured supports buying.</li>}</ul></div><div><h3>Against</h3><ul className="plain">{t.against.map(s => <li key={s}>{s}</li>)}</ul></div></div>
    <h3>Every test it had to pass</h3><ul className="conditions">{a.gates.map((g, i) => <li key={g.key}><Check passed={g.passed} delay={i * 70} /><span>{g.text}</span></li>)}</ul>
    {t.source !== "SEC 8-K" && t.verdict !== "watching" && <><h3>{t.verdict === "candidate" ? "What would prove it wrong" : "What would have ended it"}</h3><ul className="plain">{t.invalidation.map(r => <li key={r.key}>{r.text}</li>)}</ul></>}
    <h3>Timeline</h3><ol className="timeline">{t.timeline.map((e, i) => <li key={i}><time>{day(e.date)}</time><span>{e.label}</span></li>)}{outcomes.map(([h, v]) => <li key={h} className="outcome"><time>{plural(Number(h), "session")} later</time><span>Against SPY: <Change value={v}>{pct(v, 1)}</Change></span></li>)}{["1", "5", "10", "20", "60"].filter(h => !(h in (t.outcomes || {}))).slice(0, 1).map(h => <li key={h} className="future"><time>Next review</time><span>After {plural(Number(h), "session")}</span></li>)}</ol>
    {t.closed_because && <p><b>Closed.</b> {t.closed_because}</p>}
    {t.has_chart && <><h3>Price and trades</h3><MarketChart symbol={t.symbol} compact /></>}
    <Depth from="math"><h3>Record</h3><p className="formula">P(edge &gt; cost) = Φ(({num(a.edge_bp, 1)} − {a.cost_bp}) / {num(a.uncertainty_bp, 1)}) = {num(a.probability, 3)}</p><p className="note">Version {t.version}, digest {t.digest}. Written once and never edited.</p></Depth>
    {url && <p><a href={url} target="_blank" rel="noreferrer">Read the original filing</a></p>}
  </article>;
}
export default function Ideas({id, v5}) {
  const {go} = useApp(), [filter, setFilter] = useState("all"), [query, setQuery] = useState(""), [limit, setLimit] = useState(30);
  const recent = v5?.thesis?.recent || [];
  const shown = useMemo(() => recent.filter(FILTERS[filter]).filter(c => `${c.symbol} ${c.title} ${c.source}`.toLowerCase().includes(query.trim().toLowerCase())), [recent, filter, query]);
  const current = id || shown.find(c => c.status === "open")?.id || shown[0]?.id;
  return <><div className="page-head"><div><h1>Ideas</h1><p>Every company event MiDAS judged, including the ones it passed on.</p></div><Evidence kind="live" /></div>
    {recent.length === 0 ? <Section title="Nothing judged yet"><Quiet>Ideas appear after the first daily session of the company fund following release.</Quiet></Section> : <div className={`ideas ${id ? "has-choice" : ""}`}>
      <div className="ideas-list"><Segments small label="Show" value={filter} onChange={setFilter} options={[["all", "All"], ["acted", "Acted on"], ["passed", "Passed"], ["watching", "Watching"]].map(([value, l]) => ({value, label: l}))} />
        <label className="search"><span className="sr">Search ideas</span><input type="search" placeholder="Company, source or event" value={query} onChange={e => setQuery(e.target.value)} /></label>
        <ul>{shown.slice(0, limit).map(c => <li key={c.id}><button aria-current={c.id === current ? "true" : undefined} onClick={() => go("ideas", c.id)}><span className="idea-top"><b>{c.symbol}</b><span className={`status ${c.status} ${c.verdict}`}>{label(c)}</span><time>{day(c.session)}</time></span><span className="idea-title">{c.title}</span><span className="idea-odds" title={`${share(c.probability)} chance of covering costs`}><i><i style={{width: share(c.probability)}} /></i>{share(c.probability)}</span></button></li>)}</ul>
        {shown.length === 0 && <Quiet>No idea matches. Try another company or filter.</Quiet>}{shown.length > limit && <button className="text-button" onClick={() => setLimit(limit + 30)}>Show more</button>}
      </div>
      <div className="ideas-detail">{id && <button className="text-button back" onClick={() => go("ideas")}>All ideas</button>}{current && <Thesis key={current} id={current} />}</div></div>}</>;
}
