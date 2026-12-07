"use client";
import { useState, useEffect, useCallback, useRef } from "react";
import { strategyRows } from "../lib/strategy-data.mjs";
import { provenanceForStrategy } from "../lib/strategy-provenance.mjs";
import { scoreBreakdown } from "../lib/score-breakdown.mjs";
import {
  FUNDS,
  NAMES,
  finite,
  number,
  pct,
  date,
  title,
  ranked,
  winners,
  latest,
  stateClass,
  dataCoverage,
} from "../lib/research-v3.mjs";
const NAV = [
  "Overview",
  "Strategies",
  "Research lab",
  "Market conditions",
  "Paper funds",
  "System",
];
function Tag({ children, state }) {
  return (
    <span className={`tag ${stateClass(state || children)}`}>{children}</span>
  );
}
function Empty({ children = "No verified observations are available yet." }) {
  return (
    <div className="empty">
      <span className="empty-mark">∅</span>
      <p>{children}</p>
    </div>
  );
}
function Panel({ kicker, heading, action, children, className = "" }) {
  return (
    <section className={`panel ${className}`}>
      <header className="panel-head">
        <div>
          <p className="eyebrow">{kicker}</p>
          <h2>{heading}</h2>
        </div>
        {action}
      </header>
      {children}
    </section>
  );
}
function Metric({ label, value, note }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
      {note && <small>{note}</small>}
    </div>
  );
}
function Score({ value }) {
  return (
    <span className="score">
      {number(value, 1)}
      <small> /100</small>
    </span>
  );
}
function ResearchScoreBreakdown({ quality }) {
  const dialogRef = useRef(null);
  const [selected, setSelected] = useState(null);
  const breakdown = scoreBreakdown(quality);
  const showExplanation = (part) => {
    setSelected(part);
    dialogRef.current?.showModal();
  };
  return (
    <section className="score-breakdown" aria-label="Research score component breakdown">
      <div className="score-breakdown-heading">
        <div>
          <h3>Where the research score comes from</h3>
          <p>Earned points from this strategy's saved evidence. Select a category to see its exact scoring rule.</p>
        </div>
      </div>
      {!breakdown.available ? (
        <p className="score-breakdown-unavailable">{breakdown.reason}</p>
      ) : (
        <>
          <div className="score-breakdown-grid">
            {breakdown.rows.map((part) => (
              <button
                type="button"
                key={part.key}
                className="score-component"
                onClick={() => showExplanation(part)}
                aria-label={`${part.label}: ${part.points.toFixed(1)} out of ${part.maximum.toFixed(1)} points. View scoring explanation`}
              >
                <span className="score-component-heading">
                  <span>{part.label}</span>
                  <strong>{part.points.toFixed(1)} <small>/ {part.maximum.toFixed(1)}</small></strong>
                </span>
                <span className="score-component-track" aria-hidden="true">
                  <span style={{ width: `${part.fraction * 100}%` }} />
                </span>
                <span className="score-component-action">How is this calculated? <span aria-hidden="true">↗</span></span>
              </button>
            ))}
          </div>
          <div className="score-breakdown-total">
            <div><span>Weighted component subtotal</span><strong>{breakdown.rawScore.toFixed(1)} / 100</strong></div>
            <div><span>Reported research score</span><strong>{breakdown.score === null ? "Unavailable" : `${breakdown.score.toFixed(1)} / 100`}</strong></div>
            {breakdown.capped && (
              <p>Score cap applied: {breakdown.adjustment.toFixed(1)} points below the component subtotal. The backend limits overall scores when minimum evidence or benchmark requirements are not met. A cap is not a separate negative component.</p>
            )}
          </div>
          <dialog
            ref={dialogRef}
            className="score-explanation-dialog"
            aria-labelledby="score-explanation-title"
            onClose={() => setSelected(null)}
          >
            {selected && (
              <div>
                <div className="score-explanation-top">
                  <span className="eyebrow">SCORING METHODOLOGY</span>
                  <button type="button" className="text-button" onClick={() => dialogRef.current?.close()} aria-label="Close scoring explanation">Close ×</button>
                </div>
                <h3 id="score-explanation-title">{selected.label}</h3>
                <p className="score-explanation-points">{selected.points.toFixed(1)} / {selected.maximum.toFixed(1)} points earned</p>
                <p><strong>Calculation.</strong> {selected.explanation.rule}</p>
                <p><strong>What it rewards.</strong> {selected.explanation.meaning}</p>
                <p><strong>Limitation.</strong> {selected.explanation.limitation}</p>
                <p className="score-explanation-footnote">Saved normalized component: {(selected.fraction * 100).toFixed(1)}%. Category weight: {selected.maximum.toFixed(1)}% of the total. Historical research scores are not probabilities of profitability, independent forward validation, or paper-order authorization.</p>
              </div>
            )}
          </dialog>
        </>
      )}
    </section>
  );
}

function Tabs({ items, value, onChange, label }) {
  return (
    <div className="tabs" role="tablist" aria-label={label}>
      {items.map((x) => (
        <button
          key={x}
          role="tab"
          aria-selected={value === x}
          className={value === x ? "selected" : ""}
          onClick={() => onChange(x)}
        >
          {x}
        </button>
      ))}
    </div>
  );
}
function Feed({ jobs = [] }) {
  return jobs.length ? (
    <ol className="feed">
      {jobs.map((j) => (
        <li key={j.key}>
          <span className={`feed-dot ${stateClass(j.status)}`} />
          <div>
            <div className="feed-top">
              <b>{j.key.split(":").slice(1).join(" · ")}</b>
              <Tag>{j.status}</Tag>
            </div>
            {j.result?.context && <p>{j.result.context}</p>}
            <p>
              {date(j.started_at, true)} CT · Attempt {j.attempts ?? "—"}
              {j.result?.scored != null
                ? ` · ${j.result.scored} ETFs scored`
                : ""}
              {j.result?.variants_evaluated != null
                ? ` · ${j.result.variants_evaluated} variants`
                : ""}
            </p>
            {j.result?.error && <p className="negative">{j.result.error}</p>}
            {j.result?.errors?.map((e, i) => (
              <p className="negative" key={i}>
                {e}
              </p>
            ))}
          </div>
        </li>
      ))}
    </ol>
  ) : (
    <Empty>
      No jobs have been returned. Scheduled activity is not counted as completed
      research.
    </Empty>
  );
}
function Improvements({ data }) {
  const a = data?.adaptive_learning,
    accepted = a?.accepted;
  return !a ? (
    <Empty>No verified improvement run has been recorded.</Empty>
  ) : (
    <>
      <p className="body-note">
        {date(a.date)} · {String(a.status).replaceAll("_", " ")}.{" "}
        {number(a.proposals_screened)} controlled proposals screened on training
        data.
      </p>
      {accepted ? (
        <>
          <h3>
            {accepted.family} · {accepted.fast}/{accepted.slow}
          </h3>
          <p>
            Parent {accepted.parent?.join(" / ")} → challenger. Registered for
            research; forward evidence starts at admission.
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Fund</th>
                  <th>Parent training score</th>
                  <th>Challenger score</th>
                  <th>Change</th>
                </tr>
              </thead>
              <tbody>
                {accepted.evidence?.asset_evidence?.map((x) => (
                  <tr key={x.symbol}>
                    <td>{x.symbol}</td>
                    <td>{number(x.parent_train_score, 2)}</td>
                    <td>{number(x.challenger_train_score, 2)}</td>
                    <td>{number(x.delta, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <p>
          {a.proposals_screened > 0
            ? "No challenger passed this run's training-only requirements. Screening decisions remain in the audit record."
            : "No parameter challengers were screened in this run. This does not mean no new coded hypotheses were tested."}
        </p>
      )}
      {a.reason && <p className="body-note">{a.reason}</p>}
      <p className="footnote">
        Training-score changes are not improved forward returns or paper
        authorization.
      </p>
    </>
  );
}
function Paper({ data }) {
  const ledger = data?.paper_reconciliation,
    active = data?.paper_execution_enabled && ledger?.status === "reconciled";
  return (
    <section className={`paper-card ${active ? "expanded" : ""}`}>
      <div>
        <p className="eyebrow">ALPACA / PAPER ONLY</p>
        <h2>
          {active ? "Paper portfolio" : "Research first. Orders stay disabled."}
        </h2>
        <p>
          {active
            ? "Reconciled broker fills and owned cash flows."
            : "Activation requires verified reconciliation, qualification, 60 genuine forward sessions, and explicit authorization."}
        </p>
      </div>
      <Tag state={active ? "connected" : "blocked"}>
        {active ? "Execution authorized" : "Execution disabled"}
      </Tag>
      {active && (
        <>
          <div className="metrics">
            <Metric
              label="Sleeve return"
              value={pct(ledger.equity / ledger.capital_cap - 1)}
            />
            <Metric label="Drawdown" value={pct(ledger.drawdown)} />
            <Metric label="Owned orders" value={number(ledger.order_count)} />
            <Metric
              label="SPY comparison"
              value="Unavailable"
              note="Needs a matched portfolio start snapshot"
            />
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Owned fund</th>
                  <th>Quantity</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(ledger.positions || {}).map(([s, q]) => (
                  <tr key={s}>
                    <td>{s}</td>
                    <td>{number(q, 4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
function ResearchPulse({ data }) {
  const progress = data?.research_progress;
  if (!progress) return (
    <Panel kicker="RESEARCH PROGRESS" heading="What changed this week">
      <Empty>Research progress data is unavailable. Historical leaders alone cannot establish new learning.</Empty>
    </Panel>
  );
  const maxForward = Math.max(0, ...(progress.leaders || []).map((x) => x.forward_sessions || 0));
  return (
    <Panel
      kicker="RESEARCH PROGRESS / LAST 7 CALENDAR DAYS"
      heading="New ideas and evidence, separately."
      action={<span className="footnote">Registration is not qualification</span>}
    >
      <div className="metrics pulse-metrics">
        <Metric label="New coded hypotheses" value={number(progress.registered_ideas_7d)}
          note="Code-reviewed registrations, regardless of results" />
        <Metric label="Adaptive proposals screened" value={number(progress.adaptive_7d?.proposals_screened)}
          note={number(progress.adaptive_7d?.challengers_accepted) + " accepted on training evidence"} />
        <Metric label="Most forward outcomes among these leaders" value={number(maxForward) + " / 60"}
          note="Genuine recorded observations, not backtests" />
      </div>
      <div className="pulse-columns">
        <div>
          <h3>Recent researched hypotheses</h3>
          <div className="pulse-list">
            {(progress.latest_ideas || []).slice(0, 5).map((idea) => (
              <div className="pulse-item" key={idea.date + ":" + idea.family}>
                <div>
                  <strong>{idea.family.replaceAll("_", " ")}</strong>
                  <small>{date(idea.date)}</small>
                </div>
                <p>
                  Daily audit: {number(idea.funds_with_daily_evidence)} / 5 funds.
                  {" "}Historical trades: {number(idea.funds_with_holdout_trades)} / 5 funds.
                </p>
              </div>
            ))}
          </div>
        </div>
        <div>
          <h3>Historical leader score movement</h3>
          <p className="pulse-subtitle">
            {progress.historical_score_comparison_day
              ? "Against " + date(progress.historical_score_comparison_day) + " saved snapshot, matched by exact strategy."
              : "Comparisons begin after the next completed after-close research snapshot."}
          </p>
          <div className="pulse-list">
            {(progress.leaders || []).map((leader) => (
              <div className="pulse-item pulse-score-row" key={leader.symbol}>
                <strong>{leader.symbol}</strong>
                <span>{number(leader.historical_score, 1)} / 100</span>
                <span className={finite(leader.score_delta) ? (leader.score_delta > 0 ? "positive" : leader.score_delta < 0 ? "negative" : "muted") : "muted"}>
                  {finite(leader.score_delta)
                    ? (leader.score_delta > 0 ? "+" : "") + number(leader.score_delta, 1) + " pts"
                    : "No baseline yet"}
                </span>
                <p className="pulse-forward">
                  Forward: {number(leader.forward_sessions)} / 60 sessions.
                  {" "}Observed return: {pct(leader.forward_return)}.
                  {" "}Excess vs fund: {pct(leader.forward_excess_etf)}.
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
      <p className="footnote pulse-footnote">
        Research-only metrics. Historical scores reuse prior evaluation periods.
        Forward outcomes are recorded by exact strategy and are not broker fills.
      </p>
    </Panel>
  );
}

function EvidencePriorities({ data, rows, open }) {
  const evaluated = rows.filter(r => finite(r.research_quality?.score));
  const alpha = r => r.research_quality?.benchmark?.etf?.annualized_excess_return;
  const comparable = evaluated.filter(r => finite(alpha(r)));
  const positive = comparable.filter(r => alpha(r) > 0);
  const observed = rows.filter(r => (r.forward?.observations || 0) > 0);
  const zero = observed.filter(r => r.forward?.return === 0);
  const audited = observed.filter(r => finite(r.forward?.active_sessions) && finite(r.forward?.cash_sessions));
  const inconsistent = audited.filter(r => r.forward.active_sessions + r.forward.cash_sessions !== r.forward.observations);
  const cashOnly = audited.filter(r => r.forward.active_sessions === 0);
  const promising = [...positive].filter(r => r.research_quality?.status !== "Retired")
    .sort((a,b) => b.research_quality.score - a.research_quality.score).slice(0,5);
  const rejected = data?.adaptive_learning?.screened_summary || [];
  const failures = {};
  for (const item of rejected) {
    if (!item.passed) for (const reason of item.failure_reasons || []) failures[reason] = (failures[reason] || 0) + 1;
  }
  return (
    <Panel kicker="EVIDENCE FIRST / RESEARCH TRIAGE" heading="What deserves more research?">
      <div className="metrics">
        <Metric label="Missing daily scores" value={number(rows.length - evaluated.length)} note="Registered pairs without saved historical scores" />
        <Metric label="Positive historical ETF excess" value={comparable.length ? number(positive.length) + " / " + number(comparable.length) : "Unavailable"} note="Reused holdout, descriptive only; not statistical alpha" />
        <Metric label="Exactly zero forward return" value={observed.length ? number(zero.length) + " / " + number(observed.length) : "Unavailable"} note={audited.length ? number(cashOnly.length) + " all-cash among " + number(audited.length) + " exposure-audited pairs" : "Exposure breakdown awaiting updated engine"} />
      </div>
      {inconsistent.length > 0 && <p className="negative">Forward exposure counts do not reconcile for {number(inconsistent.length)} pairs. Investigate before relying on them.</p>}
      <p className="body-note">Broker reconciliation: {data?.paper_reconciliation?.status || "Unavailable"}. Long-history adjustment validation and independent qualification remain separate prerequisites.</p>
      <h3>Positive-excess research candidates</h3>
      <p className="footnote">Descriptive triage only. Do not use this reused holdout shortlist for parameter selection, independent validation or orders.</p>
      {promising.length ? <div className="table-wrap"><table><thead><tr><th>Strategy</th><th>ETF excess / year</th><th>Forward sessions</th><th>Active / cash</th></tr></thead><tbody>
        {promising.map(r => <tr key={r.key}><td><button className="text-button" onClick={() => open(r)}>{r.symbol} · {title(r)}</button></td><td>{pct(alpha(r))}</td><td>{number(r.forward?.observations)}</td><td>{number(r.forward?.active_sessions)} / {number(r.forward?.cash_sessions)}</td></tr>)}
      </tbody></table></div> : <Empty>No comparable positive historical excess candidates.</Empty>}
      <h3>Fixed multi-ETF prospective control</h3>
      {data?.portfolio_control ? <>
        <div className="metrics">
          <Metric label="Matched forward sessions" value={number(data.portfolio_control.sessions)} note={"Decisions from " + date(data.portfolio_control.start)} />
          <Metric label="Hypothetical portfolio return" value={pct(data.portfolio_control.return)} />
          <Metric label="Equal-weight passive excess" value={pct(data.portfolio_control.excess_return)} />
        </div>
        <p className="footnote">Fixed trend 20/80 on all five ETFs. {number(data.portfolio_control.unmatched_decision_dates)} unmatched resolved dates excluded. {data.portfolio_control.method} Research only; no broker orders or portfolio qualification.</p>
      </> : <Empty>Fixed prospective control awaits updated backend telemetry.</Empty>}
      <h3>Latest training rejection reasons</h3>
      {Object.keys(failures).length ? <p className="body-note">{Object.entries(failures).map(([reason,count]) => reason.replaceAll("_"," ") + ": " + count).join(" · ")}</p> : <p className="body-note">No detailed new rejection reasons available in the latest training report.</p>}
      <p className="footnote">Zero return alone does not establish zero exposure. Counts describe the stored recent forward window; no observations are created by this panel.</p>
    </Panel>
  );
}

function EventScore({assessment,onClick}) {
  const value=assessment?.score;
  const valid=Number.isFinite(value);
  const tone=!valid?"unrated":assessment.decision==="buy"?"strong":assessment.decision==="watch"?"watch":"pass";
  const label=!valid?"Not scored":assessment.decision==="buy"?"Buy candidate":assessment.decision==="watch"?"Watch":"Pass";
  const content=<><span className="event-score-dot"/><b>{valid?value:"N/A"}</b>{valid&&<small>/100</small>}</>;
  return onClick?<button type="button" className={"event-score "+tone} title={label+" · click for breakdown"} onClick={onClick}>{content}</button>:<span className={"event-score "+tone} title={label}>{content}</span>;
}
function EventBreakdown({assessment}) {
  if(!assessment)return <p className="footnote">No score was recorded at the time of this decision. Older records are not rescored.</p>;
  return <div className="event-breakdown">
    <div className="event-breakdown-head"><div><p className="eyebrow">SCORE AT DECISION</p><EventScore assessment={assessment}/></div><div><b>{assessment.coverage}%</b><p>Evidence available</p></div></div>
    <p>{assessment.decision==="buy"?"Passed the score requirement.":assessment.decision==="watch"?"Worth watching, but not approved by the scoring rules.":"Below the watch threshold."} Buy threshold: {assessment.buy_threshold}/100.</p>{assessment.blockers?.map(b=><p className="footnote" key={b}>{b}</p>)}{assessment.amount_to_annual_revenue!=null&&<p className="footnote">Contract obligation / annual revenue: {pct(assessment.amount_to_annual_revenue)}</p>}
    {assessment.parts?.map(p=><div className="event-factor" key={p.key}><div><b>{p.label}</b><span>{p.weight}% weight · {p.value==null?"Missing":p.value+"/100"}</span></div><div className="event-factor-track"><i style={{width:(p.value??0)+"%"}}/></div><p>{p.note}{p.proxy?" (estimate)":""}</p></div>)}
    <p className="footnote">Experimental score, not a chance of profit. At least {assessment.minimum_coverage}% of the evidence weight must be available. Missing factors are not given invented values.</p>
  </div>;
}
function FundChart({history,capital,benchmark=[]}) {
  const [range,setRange]=useState("all"),[hover,setHover]=useState(null);
  const rows=range==="all"?history:history.slice(-Number(range));
  const selected=rows.find(r=>r.session===hover)||rows.at(-1);
  const benchByDate=new Map(benchmark.filter(r=>Number.isFinite(r.equity)).map(r=>[r.session,r.equity]));
  const matched=rows.map(r=>benchByDate.get(r.session)).filter(Number.isFinite);
  const min=Math.min(capital,...rows.map(x=>x.equity),...matched),max=Math.max(capital,...rows.map(x=>x.equity),...matched),pad=Math.max((max-min)*.12,capital*.001);
  const y=v=>150-(v-min+pad)/(max-min+2*pad)*128;
  const x=i=>46+i*514/Math.max(1,rows.length-1);
  const points=rows.map((r,i)=>x(i)+","+y(r.equity)).join(" ");
  const idx=rows.findIndex(r=>r.session===selected?.session);
  const benchPoints=rows.map((r,i)=>benchByDate.has(r.session)?x(i)+","+y(benchByDate.get(r.session)):null);
  const benchSegments=[];let segment=[];for(const p of benchPoints){if(p)segment.push(p);else if(segment.length){benchSegments.push(segment);segment=[];}}if(segment.length)benchSegments.push(segment);
  return <div className="interactive-chart"><div className="chart-toolbar"><div><strong>{selected?selected.equity.toLocaleString("en-US",{style:"currency",currency:"USD"}):"No prices yet"}</strong><small>{selected?.session||"Waiting for daily checks"}</small>{benchByDate.has(selected?.session)&&<small>SPY: {benchByDate.get(selected.session).toLocaleString("en-US",{style:"currency",currency:"USD"})}</small>}</div><div className="chart-ranges">{[["5","1W"],["21","1M"],["all","All"]].map(([v,l])=><button key={v} onClick={()=>{setRange(v);setHover(null)}} aria-pressed={range===v}>{l}</button>)}</div></div>
  {rows.length>1?<svg viewBox="0 0 580 175" role="img" aria-label="Fund value by trading day" onPointerLeave={()=>setHover(null)}>
  {[0,1,2,3].map(i=>{const v=min-pad+(max-min+2*pad)*i/3;return <g key={i}><line x1="46" x2="560" y1={y(v)} y2={y(v)} stroke="var(--line)" strokeDasharray="3 5"/><text x="39" y={y(v)+4} textAnchor="end" fontSize="9" fill="var(--muted)">{(v/1000).toFixed(2)}k</text></g>})}
  <polygon points={x(0)+",150 "+points+" "+x(rows.length-1)+",150"} fill="var(--green)" opacity=".07"/><polyline points={points} fill="none" stroke="var(--green)" strokeWidth="2.5" strokeLinejoin="round"/>{benchSegments.map((seg,i)=><polyline key={i} points={seg.join(" ")} fill="none" stroke="var(--muted)" strokeWidth="2" strokeDasharray="5 4"/>)}
  {idx>=0&&<g><line x1={x(idx)} x2={x(idx)} y1="17" y2="150" stroke="var(--green)" strokeDasharray="3 4" opacity=".45"/><circle cx={x(idx)} cy={y(selected.equity)} r="4" fill="var(--green)" stroke="white" strokeWidth="2"/></g>}
  {rows.map((r,i)=><rect key={r.session} x={Math.max(46,x(i)-257/Math.max(1,rows.length-1))} y="10" width={514/Math.max(1,rows.length-1)} height="145" fill="transparent" onPointerEnter={()=>setHover(r.session)}><title>{r.session}: {r.equity.toFixed(2)}</title></rect>)}
  <text x="46" y="169" fontSize="10" fill="var(--muted)">{rows[0].session.slice(5)}</text><text x="560" y="169" fontSize="10" textAnchor="end" fill="var(--muted)">{rows.at(-1).session.slice(5)}</text></svg>:<div className="fund-blank chart-empty">Chart starts after two daily price checks.</div>}</div>;
}
function OverviewVisuals({data,rows,open,navigate}) {
  const [mode,setMode]=useState("score");
  const leaders=winners(rows);
  const fund=data?.experimental_funds;
  const vals=leaders.map(({symbol,row})=>({symbol,row,value:mode==="score"?row?.research_quality?.score:row?.forward?.observations}));
  const max=mode==="score"?100:Math.max(60,...vals.map(v=>finite(v.value)?v.value:0));
  const usd=v=>finite(v)?v.toLocaleString("en-US",{style:"currency",currency:"USD",maximumFractionDigits:0}):"Not available";
  return <div className="home-visual-grid">
    <section className="panel home-chart-card"><div className="chart-toolbar"><div><p className="eyebrow">RESEARCH LEADERS</p><h2>How the five ETFs compare</h2></div><div className="chart-ranges"><button aria-pressed={mode==="score"} onClick={()=>setMode("score")}>Score</button><button aria-pressed={mode==="forward"} onClick={()=>setMode("forward")}>Forward days</button></div></div>
      <div className="home-bar-list">{vals.map(v=><button key={v.symbol} className="home-bar-row" disabled={!v.row} onClick={()=>open(v.row)}><b>{v.symbol}</b><span className="home-bar-track">{finite(v.value)&&<i style={{width:Math.max(0,Math.min(100,v.value/max*100))+"%"}}/>}</span><span>{finite(v.value)?number(v.value,mode==="score"?1:0):"N/A"}</span></button>)}</div><p className="footnote">{mode==="score"?"Historical research scores, not expected returns.":"Recorded forward observations for the historical leaders."} Click a row for details.</p>
    </section>
    <section className="panel home-chart-card"><div className="chart-toolbar"><div><p className="eyebrow">PAPER PORTFOLIOS</p><h2>Fund performance</h2></div><button className="text-button" onClick={()=>navigate("Paper funds")}>Open funds ↗</button></div>
      {["alternative","quant"].map(k=>{const f=fund?.[k];const h=(f?.history||[]).filter(x=>x.complete);const mn=Math.min(f?.capital||10000,...h.map(x=>x.equity)),mx=Math.max(f?.capital||10000,...h.map(x=>x.equity));return <button className="home-fund-row" key={k} onClick={()=>navigate("Paper funds")}><div><b>{k==="alternative"?"Alternative data":"ETF fund"}</b><strong>{usd(f?.equity)}</strong><small>{f?pct(f.equity/f.capital-1)+" since start":"Not initialized"}</small></div>{h.length>1?<svg viewBox="0 0 120 45" aria-label="Historical fund value"><polyline points={h.map((r,i)=>(4+i*112/(h.length-1))+","+(40-35*(r.equity-mn)/Math.max(1,mx-mn))).join(" ")} stroke="var(--green)" fill="none" strokeWidth="2"/></svg>:<small className="home-fund-wait">{f?"Awaiting more prices":"No history"}</small>}</button>})}
      <p className="footnote">Simulated money only. Actual broker execution remains separately gated.</p>
    </section>
  </div>;
}

function LearningStudio({data}) {
  const model=data?.experimental_funds?.learning;
  const weights=model?.weights||{impact:30,freshness:25,source:20,confirmation:15,reaction:10};
  const labels={impact:"Financial impact",freshness:"Freshness",source:"Source quality",confirmation:"Other reports",reaction:"Price reaction"};
  const review=model?.reviews?.at(-1),challenger=model?.challenger;
  const resolved=model?.resolved??0,pending=model?.pending??0,needed=model?.training_minimum??30;
  return <section className="lab-surface learning-studio"><div className="studio-title"><div><p className="eyebrow">ALTERNATIVE MODEL</p><h2>Learning engine</h2><p>{challenger?"Testing new weights on future events.":review?.accepted?"A new weighting has earned its place.":"Collecting results before changing weights."}</p></div><span className="lab-pill">{challenger?"Testing":model?"Learning":"Starting weights"}</span></div>
    <div className="learning-grid"><div className="learning-progress"><div className="learning-ring" style={{"--progress":Math.min(100,100*(challenger?model.test_events:resolved)/(challenger?model.validation_minimum:needed))+"%"}}><div><strong>{challenger?model.test_events:resolved}</strong><small>of {challenger?model.validation_minimum:needed} events</small></div></div><div><b>{challenger?"Forward validation":"Evidence collection"}</b><p>{pending} awaiting one or more forward horizons</p><p>{challenger?model.test_days+" / "+model.validation_days:model?.resolved_days??0} separate entry days</p></div></div><div className="learning-weights">{Object.entries(weights).map(([key,value])=><div key={key}><span>{labels[key]||key}</span><div><i style={{width:value+"%"}}/></div><b>{value}%</b>{challenger&&<small>{challenger.weights[key]===value?"":(challenger.weights[key]>value?"+":"")+(challenger.weights[key]-value)}</small>}</div>)}</div></div>
    {model?.horizons&&<div className="metrics">{Object.entries(model.horizons).map(([h,v])=><Metric key={h} label={h+" sessions · "+v.count+" observations"} value={v.mean_excess==null?"Pending":pct(v.mean_excess)}/>)}</div>}
    {model?.score_bins&&<details className="studio-details"><summary>Decision-score calibration (five-session excess)</summary>{Object.entries(model.score_bins).map(([bin,v])=><p key={bin}>{bin}: {v.count} observations · {v.mean_excess==null?"No evidence":pct(v.mean_excess)}</p>)}<p>Descriptive observations, not independent historical validation. {model.expired_pending||0} expired without complete data.</p></details>}
    <details className="studio-details"><summary>How it learns and previous weight changes</summary><p>Scored reports, including passes, are tracked from the next session open against SPY for 5, 10 and 28 trading sessions. Learning uses five-session outcomes from the current rubric and nonoverlapping entry cohorts only. A frozen challenger needs 30 observations across 15 training cohorts and 20 across 10 subsequent test cohorts. The 28-session label is not the fund’s 28-calendar-day exit rule. No past decisions are rescored.</p>{review&&<p>Last review: {review.date} · {review.accepted?"Accepted":"Rejected"} · challenger {pct(review.challenger_excess)} vs old weights {pct(review.baseline_excess)} in the test.</p>}</details></section>;
}
function ResearchStudio({data,rows,open,navigate}) {
  const progress=data?.research_progress;
  const leaders=winners(rows);
  const [mode,setMode]=useState("score");
  const [active,setActive]=useState("SPY");
  const [showAudit,setShowAudit]=useState(false);
  const metrics={score:{label:"Research score",get:r=>r?.research_quality?.score,format:v=>number(v,1),max:100},return:{label:"Historical return",get:r=>r?.research_quality?.historical?.total_return??latest(r,"daily")?.out_of_sample?.total_return,format:pct},sharpe:{label:"Sharpe",get:r=>r?.research_quality?.historical?.sharpe??latest(r,"daily")?.out_of_sample?.sharpe,format:v=>number(v,2)},forward:{label:"Forward return",get:r=>r?.forward?.return,format:pct}};
  const m=metrics[mode],values=leaders.map(x=>({...x,value:m.get(x.row)}));
  const scale=m.max||Math.max(.01,...values.filter(x=>finite(x.value)).map(x=>Math.abs(x.value)));
  const selected=leaders.find(x=>x.symbol===active)?.row;
  const q=selected?.research_quality, o=latest(selected||{},"daily")?.out_of_sample;
  return <section className="lab-surface research-studio"><div className="studio-title"><div><p className="eyebrow">STRATEGY RESEARCH</p><h2>Find the strongest strategy.</h2><p>Compare the current leaders and explore their results.</p></div><button className="lab-button" onClick={()=>navigate("Strategies")}>Explore strategies ↗</button></div>
    <div className="studio-grid"><div><div className="chart-ranges studio-toggle">{Object.entries(metrics).map(([k,v])=><button key={k} aria-pressed={mode===k} onClick={()=>setMode(k)}>{v.label}</button>)}</div><div className="research-bars">{values.map(x=><button key={x.symbol} onClick={()=>setActive(x.symbol)} aria-pressed={active===x.symbol} className="research-bar"><span><b>{x.symbol}</b><small>{x.row?title(x.row):"No score"}</small></span><span className="research-bar-track"><i className={x.value<0?"loss":""} style={{width:finite(x.value)?Math.min(100,Math.abs(x.value)/scale*100)+"%":"0%"}}/></span><strong>{finite(x.value)?m.format(x.value):"N/A"}</strong></button>)}</div></div><div className="selected-strategy"><span className="lab-pill">{active} · leader</span><h3>{selected?title(selected):"No saved leader"}</h3><div className="selected-metrics"><div><span>Score</span><b>{number(q?.score,1)}</b></div><div><span>Historical return</span><b>{pct(q?.historical?.total_return??o?.total_return)}</b></div><div><span>Sharpe</span><b>{number(q?.historical?.sharpe??o?.sharpe,2)}</b></div><div><span>Forward return</span><b>{pct(selected?.forward?.return)}</b></div></div><div className="validation-progress"><span>Forward observations</span><b>{number(selected?.forward?.observations)} / 60</b><div><i style={{width:Math.min(100,(selected?.forward?.observations||0)/60*100)+"%"}}/></div></div><button className="lab-button solid" disabled={!selected} onClick={()=>open(selected)}>Open strategy ↗</button></div></div>
    <div className="studio-bottom"><span>{number(progress?.registered_ideas_7d)} new ideas this week</span><span>{number(progress?.adaptive_7d?.challengers_accepted)} accepted changes</span><button className="text-button" onClick={()=>setShowAudit(!showAudit)}>{showAudit?"Hide research history":"View research history"} {showAudit?"↑":"↓"}</button></div>{showAudit&&<ResearchPulse data={data}/>}</section>;
}
function PaperPreview({data,navigate}) {
  const f=data?.experimental_funds;
  const usd=v=>finite(v)?v.toLocaleString("en-US",{style:"currency",currency:"USD",maximumFractionDigits:0}):"N/A";
  return <section className="lab-surface paper-preview"><div className="studio-title"><div><p className="eyebrow">PAPER TRADING</p><h2>Your research portfolios</h2></div><button className="lab-button" onClick={()=>navigate("Paper funds")}>Open portfolios ↗</button></div><div className="preview-grid">{["alternative","quant"].map(k=>{const p=f?.[k];return <div key={k} className="preview-fund"><div><span>{k==="alternative"?"Alternative data fund":"ETF fund"}</span><strong>{usd(p?.equity)}</strong><small>{p?pct(p.equity/p.capital-1)+" since start":"Waiting for first check"}</small></div><FundChart history={(p?.history||[]).filter(x=>x.complete)} capital={p?.capital||10000}/><button className="text-button" onClick={()=>navigate("Paper funds")}>{Object.keys(p?.positions||{}).length} holdings · {Object.keys(p?.pending||{}).length} planned trades ↗</button></div>})}</div></section>;
}

function Overview({data,rows,open,navigate}) {
  return <div className="premium-overview">
    <div className="lab-welcome"><div><p className="eyebrow">MiDAS INVESTMENT LAB</p><h2>Research. Test. Refine.</h2><p>Explore the evidence, track the portfolios, and see what the models learn.</p></div><div className="lab-welcome-status"><span className="live-dot"/><span>{data?.broker_status==="connected"?"Paper market connection":"Market connection unverified"}</span></div></div>
    <PaperPreview data={data} navigate={navigate}/>
    <ResearchStudio data={data} rows={rows} open={open} navigate={navigate}/>
    <LearningStudio data={data}/>
    <details className="studio-details lab-surface"><summary>Research evidence and system checks</summary><EvidencePriorities data={data} rows={rows} open={open}/><Improvements data={data}/><Feed jobs={(data?.jobs||[]).slice(0,4)}/><Paper data={data}/></details>
  </div>;
}

function HistoricalWindowEvidence({ evidence }) {
  if (!evidence) return (
    <Empty>Multi-period historical checks await a completed updated daily research run.</Empty>
  );
  const periods = [
    ["training", "Training prefix, used only for research diagnostics"],
    ["holdout", "Reused holdout, descriptive only"],
  ];
  return (
    <>
      <p className="footnote">
        Reproducible anchored and sampled historical periods test different
        horizons. Positive windows and benchmark wins are counts, not profit
        probabilities. The holdout has been inspected before and does not
        qualify as genuine forward evidence.
      </p>
      {periods.map(([key, label]) => {
        const part = evidence[key];
        return (
          <div key={key}>
            <h4>{label}</h4>
            <p className="footnote">
              {part?.sessions ?? 0} sessions, {part?.start || "unknown"} through{" "}
              {part?.end || "unknown"}. Disjoint counts below cover
              nonoverlapping chronological blocks, not independent market regimes.
            </p>
            {part?.horizons?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Horizon</th>
                      <th>Sampled</th>
                      <th>Profitable</th>
                      <th>Beat ETF</th>
                      <th>Beat SPY</th>
                      <th>Median return</th>
                      <th>Worst drawdown</th>
                      <th>Disjoint profitable</th>
                    </tr>
                  </thead>
                  <tbody>
                    {part.horizons.map((w) => (
                      <tr key={w.horizon_sessions}>
                        <td>{number(w.horizon_sessions)} sessions</td>
                        <td>{number(w.window_count)}</td>
                        <td>{number(w.profitable_count)}/{number(w.window_count)}</td>
                        <td>{number(w.beat_etf_count)}/{number(w.window_count)}</td>
                        <td>{finite(w.beat_spy_count)
                          ? `${number(w.beat_spy_count)}/${number(w.window_count)}`
                          : "Unavailable"}</td>
                        <td>{pct(w.median_return)}</td>
                        <td>{pct(w.worst_drawdown)}</td>
                        <td>{number(w.disjoint_positive_count)}/{number(w.disjoint_window_count)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="footnote">Not enough sessions for these horizons.</p>}
          </div>
        );
      })}
      <p className="footnote">
        Window samples can overlap and remain correlated. Historical returns
        include modeled turnover costs and a rebased entry charge for
        inherited positions. Passive benchmarks pay an entry cost.
        These checks do not select parameters, increase forward-session counts,
        or authorize orders. SPY comparisons require exactly aligned sessions.
      </p>
    </>
  );
}

function StrategyDetail({ row, onClose, period }) {
  const p = provenanceForStrategy(row),
    q = row.research_quality,
    e = latest(row, period),
    o = e?.out_of_sample || e?.result?.out_of_sample,
    f = row.forward;
  const regimes = q?.regimes || [];
  return (
    <section
      className="panel detail"
      aria-label="Strategy details"
      id="strategy-detail"
      tabIndex={-1}
    >
      <button className="text-button" onClick={onClose}>
        ← Back to leaderboard
      </button>
      <div className="detail-head">
        <div>
          <p className="eyebrow">{row.symbol} / STRATEGY RESEARCH</p>
          <h2>{title(row)}</h2>
        </div>
        <Tag>{q?.status || "Developing"}</Tag>
      </div>
      <p className="lead-copy">{p.mechanism}</p>
      <div className="metrics">
        <Metric label="Research score" value={<Score value={q?.score} />} />
        <Metric label="Holdout return" value={pct(o?.total_return)} />
        <Metric label="Sharpe ratio" value={number(o?.sharpe, 2)} />
        <Metric label="Maximum drawdown" value={pct(o?.max_drawdown)} />
        <Metric label="Annualized alpha vs ETF" value={pct(q?.benchmark?.etf?.annualized_excess_return)} />
        <Metric label="Annualized alpha vs SPY" value={pct(q?.benchmark?.spy?.annualized_excess_return)} />
      </div>
      <div className="two-col">
        <div>
          <h3>Trading rules & rationale</h3>
          <p>{p.mechanism}</p>
          <dl className="facts">
            <div>
              <dt>Short window</dt>
              <dd>
                {p.parameters ? p.parameters.fast.meaning + ': ' : ''}{row.fast}{!p.parameters && ' completed '}
                {p.parameters ? null : period === "hourly" ? "hours" : "sessions"}
              </dd>
            </div>
            <div>
              <dt>Long window</dt>
              <dd>
                {p.parameters ? p.parameters.slow.meaning + ': ' : ''}{row.slow}{!p.parameters && ' completed '}
                {p.parameters ? null : period === "hourly" ? "hours" : "sessions"}
              </dd>
            </div>
            <div>
              <dt>Execution model</dt>
              <dd>
                Next-bar position, turnover costs; shadow fills are separate.
              </dd>
            </div>
            <div>
              <dt>Failure conditions</dt>
              <dd>{p.risk}</dd>
            </div>
          </dl>
          <h3>Expected environments</h3>
          <p>
            {row.provenance?.expected_favorable_conditions || "Not documented"}.
            These are hypotheses; observed regime results appear below.
          </p>
          <p>
            Created {date(row.provenance?.created_on)}. {p.author ? p.author + ', ' + p.publication_date : 'External author and publication date: Not documented.'}
          </p>
          <h3>Where the idea came from</h3>
          <p className="footnote">Internal source links require access to the MiDAS GitHub repository.</p>
          <p>{p.source_title}</p>
          <p className="footnote">
            {p.source_status}. {p.variant_status}
          </p>
          {(p.source_url || row.provenance?.source_url) && (
            <a
              href={p.source_url || row.provenance?.source_url}
              target="_blank"
              rel="noopener noreferrer"
            >
              {p.source_url ? "Read documented source ↗" : "View internal registry history ↗"}
            </a>
          )}
        </div>
        <div>
          <h3>Evidence, without repetition</h3>
          <dl className="facts">
            <div>
              <dt>Confidence</dt>
              <dd>{q?.confidence || "Unavailable"}</dd>
            </div>
            <div>
              <dt>Effective historical observations</dt>
              <dd>{number(q?.effective_observations, 1)}</dd>
            </div>
            <div>
              <dt>Historical sessions</dt>
              <dd>{number(q?.historical_sessions)}</dd>
            </div>
            <div>
              <dt>Holdout entry trades</dt>
              <dd>{number(q?.trades ?? e?.trial?.holdout_entries)}</dd>
            </div>
            <div>
              <dt>Genuine forward sessions</dt>
              <dd>{number(f?.observations)}</dd>
            </div>
            <div>
              <dt>Observed forward return</dt>
              <dd>{pct(f?.return)}</dd>
            </div>
            <div>
              <dt>Forward active / cash sessions</dt>
              <dd>{number(f?.active_sessions)} / {number(f?.cash_sessions)}</dd>
            </div>
            <div>
              <dt>Pending forward outcomes</dt>
              <dd>{number(f?.pending_outcomes)}</dd>
            </div>
            <div>
              <dt>Forward excess vs ETF</dt>
              <dd>{pct(f?.excess_total_return)}</dd>
            </div>
            <div>
              <dt>Forward excess vs SPY</dt>
              <dd>{pct(f?.excess_spy_total_return)}</dd>
            </div>
            <div>
              <dt>Untouched qualification</dt>
              <dd>Not established. Displayed holdout has been reused.</dd>
            </div>
          </dl>
        </div>
      </div>
      <h3>Market-condition performance</h3>
      {regimes.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Environment</th>
                <th>Sessions</th>
                <th>Return</th>
                <th>Sharpe</th>
                <th>Drawdown</th>
              </tr>
            </thead>
            <tbody>
              {regimes.map((r) => (
                <tr key={r.name}>
                  <td>{r.name}</td>
                  <td>{r.bars}</td>
                  <td>{pct(r.metrics?.total_return)}</td>
                  <td>{number(r.metrics?.sharpe, 2)}</td>
                  <td>{pct(r.metrics?.max_drawdown)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>No condition-level evidence has been saved.</Empty>
      )}
      <p className="footnote">
        Nonconsecutive regime samples are descriptive slices. Repeating a
        historical run adds no independent observations.
      </p>
      <h3>Multi-period historical validation</h3>
      <HistoricalWindowEvidence evidence={q?.historical_windows} />
      <h3>Lineage & accepted improvements</h3>
      {row.lineage ? (
        <>
          <p>
            Created {date(row.lineage.created_on)} from{" "}
            {row.lineage.parent?.join(" / ")}. Internal controlled parameter
            search; no external attribution.
          </p>
          <pre>
            {JSON.stringify(row.lineage.evidence?.asset_evidence, null, 2)}
          </pre>
        </>
      ) : (
        <p>
          Seed registry variant. No accepted parameter improvement is recorded.
        </p>
      )}
      <ResearchScoreBreakdown quality={q} />
    </section>
  );
}
function Strategies({ rows, initial }) {
  const [fund, setFund] = useState(initial?.symbol || "All funds"),
    [status, setStatus] = useState("All statuses"),
    [query, setQuery] = useState(""),
    [period, setPeriod] = useState("daily"),
    [selection, setSelection] = useState(initial?.key || null),
    [page, setPage] = useState(0),[sortBy,setSortBy]=useState("score");
  const filtered = ranked(
    rows.filter(
      (r) =>
        (fund === "All funds" || r.symbol === fund) &&
        (status === "All statuses" ||
          (r.research_quality?.status || "Developing") === status) &&
        title(r).toLowerCase().includes(query.toLowerCase()),
    ),
  );
  const retired = rows.filter(
    (r) =>
      r.research_quality?.status === "Retired" &&
      (fund === "All funds" || r.symbol === fund) &&
      title(r).toLowerCase().includes(query.toLowerCase()),
  );
  const rawDisplay =
    status === "Retired"
      ? retired
      : status === "All statuses"
        ? [...filtered, ...retired]
        : filtered;
  const sortValue=r=>sortBy==="score"?r.research_quality?.score:sortBy==="forward"?r.forward?.return:sortBy==="sharpe"?latest(r,period)?.out_of_sample?.sharpe:latest(r,period)?.out_of_sample?.total_return;
  const display=[...rawDisplay].sort((a,b)=>(finite(sortValue(b))?sortValue(b):-Infinity)-(finite(sortValue(a))?sortValue(a):-Infinity)||a.key.localeCompare(b.key));
  const selected = rows.find((r) => r.key === selection);
  const condition = (r, strong) => {
    const a = (r.research_quality?.regimes || [])
      .filter((x) => finite(x.metrics?.sharpe))
      .sort((a, b) => b.metrics.sharpe - a.metrics.sharpe);
    return (strong ? a[0] : a.at(-1))?.name || "Unavailable";
  };
  return (
    <>
      <div className="intro-row">
        <div>
          <p className="eyebrow">THE STRATEGY REGISTER</p>
          <h2>Find your next strategy.</h2>
          <p>
            Sort by the metrics that matter. Open a strategy for its full research record.
          </p>
        </div>
        <span className="count-label">
          {number(rows.length)} fund–variant pairs
        </span>
      </div>
      {selected ? (
        <StrategyDetail
          row={selected}
          period={period}
          onClose={() => {
            setSelection(null);
            window.scrollTo(0, 0);
          }}
        />
      ) : (
        <Panel kicker="COMPARABLE EVALUATIONS" heading="Strategy leaderboard">
          <div className="filters">
            <label>
              Fund
              <select
                aria-label="Filter by fund"
                value={fund}
                onChange={(e) => {
                  setFund(e.target.value);
                  setPage(0);
                }}
              >
                {["All funds", ...FUNDS].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            <label>
              Status
              <select
                aria-label="Filter by strategy status"
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value);
                  setPage(0);
                }}
              >
                {[
                  "All statuses",
                  "Developing",
                  "Evaluating",
                  "Established",
                  "Retired",
                ].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            <label>
              Frequency
              <select
                value={period}
                onChange={(e) => {setPeriod(e.target.value);setPage(0);}}
              >
                <option value="daily">Daily</option>
                <option value="hourly">Hourly</option>
                <option value="midday">Midday experiment</option>
              </select>
            </label>
            <label>Sort by<select value={sortBy} onChange={e=>{setSortBy(e.target.value);setPage(0)}}><option value="score">Score</option><option value="return">Historical return</option><option value="sharpe">Sharpe</option><option value="forward">Forward return</option></select></label>
            <label className="search">
              Search
              <input
                type="search"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(0);
                }}
                placeholder="Strategy name…"
              />
            </label>
          </div>
          {display.length ? (
            <>
              <div className="table-wrap">
                <table className="leaderboard">
                  <thead>
                    <tr>
                      <th>Strategy / fund</th>
                      <th>Research score</th>
                      <th>Historical return</th>
                      <th>Sharpe</th>
                      <th>Forward return</th>
                      <th>Drawdown</th>
                    </tr>
                  </thead>
                  <tbody>
                    {display.slice(page * 15, page * 15 + 15).map((r) => (
                      <tr key={r.key}>
                        <td>
                          <button
                            className="row-link"
                            onClick={() => {
                              setSelection(r.key);
                              window.scrollTo(0, 0);
                            }}
                          >
                            {title(r)} ↗
                          </button>
                          <small>
                            {r.symbol} ·{" "}
                            {r.research_quality?.status || "Developing"}
                          </small>
                        </td>
                        <td>
                          <Score value={r.research_quality?.score} />
                        </td>
                        <td>{pct(latest(r,period)?.out_of_sample?.total_return)}</td>
                        <td>{number(latest(r,period)?.out_of_sample?.sharpe,2)}</td>
                        <td>{pct(r.forward?.return)}</td>
                        <td>{pct(latest(r,period)?.out_of_sample?.max_drawdown)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="pagination">
                <span>
                  {number(display.length)} matching pairs · {period} returns;
                  research score uses daily evidence
                </span>
                <button
                  onClick={() => setPage((p) => p - 1)}
                  disabled={page === 0}
                >
                  Previous
                </button>
                <button
                  onClick={() => setPage((p) => p + 1)}
                  disabled={(page + 1) * 15 >= display.length}
                >
                  Next
                </button>
              </div>
            </>
          ) : (
            <Empty>
              No strategies match these filters, or no registry has been
              returned.
            </Empty>
          )}
        </Panel>
      )}
    </>
  );
}
function Stress({ data }) {
  const s = data?.stress_review,
    counts = s
      ? { completed: 0, pending: 0, running: 0, failed: 0, ...s.counts }
      : {};
  return (
    <Panel
      kicker="DAILY ROBUSTNESS / RESEARCH ONLY"
      heading="10,000 dependent scenarios per queued strategy"
    >
      <div className="metrics">
        <Metric label="Completed" value={number(counts.completed)} />
        <Metric label="Pending" value={number(counts.pending)} />
        <Metric label="Running" value={number(counts.running)} />
        <Metric label="Failed" value={number(counts.failed)} />
      </div>
      <p className="body-note">
        A bounded queue uses frozen training research returns. Untouched
        out-of-sample qualification is separate. 10,000 simulations add zero
        independent market observations.
      </p>
      {s?.coverage?.length > 0 && (
        <details>
          <summary>{s.coverage.filter(x => x.eligible).length} eligible / {s.coverage.length} evaluated pairs — eligibility details</summary>
          <p>At least 90 training returns, five entries and 20 active training bars are required. Ineligible pairs remain in the research registry.</p>
          <ul>{s.coverage.filter(x => !x.eligible).map(x => <li key={x.strategy_key}>{x.strategy_key}: {x.reason}</li>)}</ul>
        </details>
      )}
      {s?.tasks?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Strategy</th>
                <th>Status</th>
                <th>Scenarios</th>
                <th>Sharpe 5th–95th</th>
                <th>Drawdown 5th</th>
                <th>P(negative)</th>
              </tr>
            </thead>
            <tbody>
              {s.tasks.slice(0, 30).map((t, i) => (
                <tr key={`${t.strategy_key}:${i}`}>
                  <td>{t.strategy_key}</td>
                  <td>
                    <Tag>{t.status}</Tag>
                  </td>
                  <td>{number(t.result?.simulations)}</td>
                  <td>
                    {number(t.result?.sharpe_p05, 2)} /{" "}
                    {number(t.result?.sharpe_p95, 2)}
                  </td>
                  <td>{pct(t.result?.drawdown_p05)}</td>
                  <td>{pct(t.result?.probability_negative)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>No daily stress tasks have been persisted.</Empty>
      )}
    </Panel>
  );
}
function Research({data,rows,open,navigate}) {
  return <div className="premium-overview"><ResearchStudio data={data} rows={rows} open={open} navigate={navigate}/><LearningStudio data={data}/><details className="lab-surface studio-details"><summary>Experiments, stress tests and job history</summary><ResearchAudit data={data} rows={rows}/></details></div>;
}
function ResearchAudit({ data, rows }) {
  const [tab, setTab] = useState("Activity");
  const jobs = data?.jobs || [];
  return (
    <>
      <div className="intro-row">
        <div>
          <p className="eyebrow">THE RESEARCH LAB</p>
          <h2>Progress you can trace.</h2>
          <p>
            Actual jobs, independent evidence, and controlled strategy changes.
          </p>
        </div>
        <Tag>{data?.research_health?.status || "Unverified"}</Tag>
      </div>
      <div className="metrics overview-metrics">
        <Metric
          label="Latest completed cycle"
          value={date(data?.research_health?.last_completed_at, true)}
        />
        <Metric
          label="Failed / missed signals"
          value={number(data?.research_health?.failed_periods?.length)}
          note={`${number(data?.research_health?.stalled_periods?.length)} stalled jobs`}
        />
        <Metric
          label="Variants with forward outcomes"
          value={number(
            rows.filter((r) => (r.forward?.observations || 0) > 0).length,
          )}
          note="Repeated backtests excluded"
        />
      </div>
      <Tabs
        items={["Activity", "Experiments", "Improvements"]}
        value={tab}
        onChange={setTab}
        label="Research lab views"
      />
      {tab === "Activity" ? (
        <div className="two-col">
          <Panel kicker="CHRONOLOGICAL LOG" heading="Job activity">
            <Feed jobs={jobs} />
          </Panel>
          <Panel kicker="SCHEDULER" heading="Expected next work">
            <p>
              Hourly research opportunities during the configured trading-day
              window; separate noon experiment and after-close review.
            </p>
            <dl className="facts">
              <div>
                <dt>Latest tick</dt>
                <dd>{date(data?.research_health?.last_tick, true)} CT</dd>
              </div>
              <div>
                <dt>Noon hypothesis</dt>
                <dd>{data?.noon_strategy?.title || "Unavailable"}</dd>
              </div>
              <div>
                <dt>Midday schedule</dt>
                <dd>12:00 CT, eligible trading days</dd>
              </div>
              <div>
                <dt>After-close review</dt>
                <dd>16:45 ET, completed sessions only</dd>
              </div>
            </dl>
            <p className="footnote">
              These are configured opportunities, not proof a job ran.
              Free-service sleep, holidays, early closes, failures and capacity
              can reduce completion.
            </p>
            {data?.research_health?.stalled_periods?.map((x) => (
              <p className="negative" key={x}>
                {x}
              </p>
            ))}
          </Panel>
        </div>
      ) : tab === "Improvements" ? (
        <Panel
          kicker="ACCEPTED CHALLENGERS"
          heading="Measured changes, preserved lineage"
        >
          <Improvements data={data} />
        </Panel>
      ) : (
        <>
          <Stress data={data} />
          <Panel
            kicker="BACKTEST EVIDENCE"
            heading="Latest comparable experiments"
          >
            {data?.experiments?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Fund</th>
                      <th>Frequency</th>
                      <th>As of</th>
                      <th>Variants evaluated</th>
                      <th>Validation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.experiments.map((e, i) => (
                      <tr key={i}>
                        <td>{e.symbol}</td>
                        <td>{e.period}</td>
                        <td>{date(e.asof, true)}</td>
                        <td>{number(e.trials?.length)}</td>
                        <td>Training selection / reused holdout reporting</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty />
            )}
          </Panel>
        </>
      )}
    </>
  );
}
function Market({ data }) {
  const [fund, setFund] = useState("SPY"),
    [selection, setSelection] = useState(0);
  const macro = data?.operations?.macro_analogues,
    report = data?.market_state?.[fund],
    matches = report?.matches || [],
    twin = matches[selection] || matches[0];
  return (
    <>
      <div className="intro-row">
        <div>
          <p className="eyebrow">MARKET CONDITIONS</p>
          <h2>Today, in historical context.</h2>
          <p>
            Similar environments help frame uncertainty. They do not predict the
            next return.
          </p>
        </div>
        <label>
          Fund
          <select
            aria-label="Historical twin fund"
            value={fund}
            onChange={(e) => {
              setFund(e.target.value);
              setSelection(0);
            }}
          >
            {FUNDS.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
      </div>
      <Panel
        kicker="THE MARKET FINGERPRINT"
        heading={`${fund} · ${report ? date(report.asof) : "Awaiting verified data"}`}
        action={<Tag>Research only</Tag>}
      >
        {report ? (
          <>
            <div className="fingerprint">
              {Object.entries(report.features)
                .filter(([name]) => report.included_features.includes(name))
                .map(([name, value]) => (
                  <div key={name}>
                    <span>{name}</span>
                    <strong>
                      {name.includes("correlation")
                        ? number(value, 2)
                        : pct(value)}
                    </strong>
                    <div className="meter">
                      <i
                        style={{
                          width: `${Math.min(100, Math.abs(value) * 100)}%`,
                        }}
                      />
                    </div>
                  </div>
                ))}
            </div>
            <p className="footnote">
              Unavailable: {report.unavailable_features.join(" · ")}. Only
              available, causally timestamped features enter distances.
            </p>
          </>
        ) : (
          <Empty>
            No market fingerprint has been recorded. Match scores and historical
            returns are never invented.
          </Empty>
        )}
      </Panel>
      <Panel
        kicker="MULTIVARIATE HISTORICAL MATCHING"
        heading="Today's Historical Twin"
        className="twin-panel"
      >
        {twin ? (
          <>
            <div className="twin-hero">
              <div>
                <p className="eyebrow">
                  {selection === 0
                    ? "CLOSEST HISTORICAL ENVIRONMENT"
                    : "SELECTED HISTORICAL ENVIRONMENT"}
                </p>
                <h3>{date(twin.date)}</h3>
                <p>
                  {twin.regime} · outcomes known by{" "}
                  {date(twin.outcome_known_by)}
                </p>
              </div>
              <div className="similarity">
                <strong>
                  {number(twin.similarity, 1)}
                  <small>/100</small>
                </strong>
                <span>Similarity index</span>
              </div>
            </div>
            <div
              className="twin-matches"
              role="group"
              aria-label="Choose historical twin"
            >
              {matches.map((m, i) => (
                <button
                  key={m.date}
                  className={i === selection ? "selected" : ""}
                  onClick={() => setSelection(i)}
                >
                  <small>
                    {i === 0 ? "01 / CLOSEST" : `0${i + 1} / ALTERNATIVE`}
                  </small>
                  <b>{date(m.date)}</b>
                  <span>{number(m.similarity, 1)} similarity</span>
                </button>
              ))}
            </div>
            <div className="two-col comparison-copy">
              <div>
                <h3>What matches</h3>
                <ul>
                  {twin.matching_characteristics.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h3>What differs</h3>
                <ul>
                  {twin.important_differences.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </div>
            </div>
            <h3>What happened afterward</h3>
            <div className="metrics">
              <Metric
                label="One week / 5 sessions"
                value={pct(twin.subsequent_market_returns["5"])}
              />
              <Metric
                label="One month / 21 sessions"
                value={pct(twin.subsequent_market_returns["21"])}
              />
              <Metric
                label="Three months / 63 sessions"
                value={pct(twin.subsequent_market_returns["63"])}
              />
            </div>
            <p className="footnote">
              Market returns use the following session close as entry. They
              exclude execution costs; strategy results below include modeled
              costs.
            </p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Historical strategy</th>
                    <th>Next 21 sessions, net</th>
                    <th>Evidence status</th>
                  </tr>
                </thead>
                <tbody>
                  {twin.strategies.map((s) => (
                    <tr key={s.name}>
                      <td>{s.name}</td>
                      <td>{pct(s.net_21_session_return)}</td>
                      <td>Descriptive episode · not qualified</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <details>
              <summary>Compare the full fingerprints</summary>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Feature</th>
                      <th>Current</th>
                      <th>Historical twin</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.keys(report.features)
                      .filter((k) => report.included_features.includes(k))
                      .map((k) => (
                        <tr key={k}>
                          <td>{k}</td>
                          <td>{number(report.features[k], 4)}</td>
                          <td>{number(twin.features[k], 4)}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </details>
            <p className="footnote">
              {twin.similarity_definition}. {report.notes}{" "}
              {report.validation_status}. Paper selection remains disabled.
            </p>
          </>
        ) : (
          <Empty>
            Five distinct, completed historical matches will appear after a
            successful market-state review.
          </Empty>
        )}
      </Panel>
      <details className="lab-surface studio-details compact-disclosure"><summary>Data history and provenance</summary><Panel
        kicker="DATA PROVENANCE"
        heading="Long history has different meanings"
      >
        <p>
          Actual ETF history begins with each fund's trading history. Macro and
          index proxies describe older regimes; they never become pre-inception
          ETF returns.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Series</th>
                <th>Coverage</th>
                <th>Observations</th>
                <th>Use</th>
              </tr>
            </thead>
            <tbody>
              {(data?.operations?.macro_coverage || []).map((x) => (
                <tr key={x.id}>
                  <td>
                    <a
                      href={x.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {x.title} ↗
                    </a>
                  </td>
                  <td>
                    {date(x.first)} – {date(x.last)}
                  </td>
                  <td>{number(x.observations)}</td>
                  <td>{x.status.replaceAll("_", " ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel></details>
      <details className="lab-surface studio-details compact-disclosure"><summary>Economic history and analogues</summary><Panel kicker="50+ YEAR MACRO CONTEXT" heading="Retrospective economic analogues">
        {macro?.status === "descriptive_only" ? (
          <>
            <div className="metrics">
              <Metric label="Macro history covered" value={`${number(macro.span_years, 1)} years`} />
              <Metric label="Latest CPI inflation, year over year" value={`${number(macro.current?.inflation_yoy_pct, 2)}%`} />
              <Metric label="Latest 10-year Treasury yield" value={`${number(macro.current?.treasury_10y_pct, 2)}%`} />
            </div>
            <p className="body-note">
              {macro.first} through {macro.last}. FRED observations are historical
              revised vintages, not what traders necessarily knew at the time.
              These analogues are descriptive only and cannot select strategies.
            </p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Historical month</th><th>CPI inflation</th><th>10-year yield</th><th>Distance</th></tr>
                </thead>
                <tbody>
                  {(macro.matches || []).map((x) => (
                    <tr key={x.month}>
                      <td>{date(`${x.month}-01`)}</td>
                      <td>{number(x.inflation_yoy_pct, 2)}%</td>
                      <td>{number(x.treasury_10y_pct, 2)}%</td>
                      <td>{number(x.distance, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="footnote">{macro.warning}</p>
          </>
        ) : (
          <Empty>Historical inflation and Treasury observations are still being verified and loaded.</Empty>
        )}
      </Panel></details>
      <details className="lab-surface studio-details compact-disclosure"><summary>Long-term ETF data</summary><Panel kicker="ACTUAL ETF HISTORY" heading="Inception to present, research staging">
        <p className="body-note">
          Only actual post-inception ETF trading histories are eligible. The staged
          vendor data below have not been independently adjustment-verified and
          do not replace the frozen Alpaca research or paper execution series.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Fund</th><th>First observed</th><th>Latest</th><th>Sessions</th><th>State</th></tr>
            </thead>
            <tbody>
              {(data?.operations?.etf_history_coverage || []).map((x) => (
                <tr key={x.symbol}>
                  <td>{x.symbol}</td>
                  <td>{date(x.first)}</td>
                  <td>{date(x.last)}</td>
                  <td>{number(x.observations)}</td>
                  <td>{String(x.status).replaceAll("_", " ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel></details>
      <Panel kicker="CONTROL COMPARISON" heading={`${fund} historical matching versus fixed rules`}>
        {data?.market_state_comparison?.results?.[fund] ? (
          <>
            <div className="metrics">
              <Metric label="Regime-match return" value={pct(data.market_state_comparison.results[fund].matching?.total_return)} />
              <Metric label="Fixed-rule return" value={pct(data.market_state_comparison.results[fund].fixed?.total_return)} />
              <Metric label="Buy-and-hold return" value={pct(data.market_state_comparison.results[fund].buy_hold?.total_return)} />
            </div>
            <p className="footnote">
              Same historical evaluation window, at most 60 decisions. Reused
              holdout is diagnostic only, not independent forward evidence.
              Historical matching cannot authorize a paper order.
            </p>
          </>
        ) : <Empty>Control comparison awaits a successful completed daily review.</Empty>}
      </Panel>

    </>
  );
}
function System({ data }) {
  const op = data?.operations,
    h = data?.research_health,
    p = op?.process,
    coverage = dataCoverage(data);
  return (
    <>
      <div className="intro-row">
        <div>
          <p className="eyebrow">SYSTEM OPERATIONS</p>
          <h2>Trust starts with observability.</h2>
          <p>
            Measured process values and verified connections. Missing provider
            metrics stay unavailable.
          </p>
        </div>
        <Tag>{h?.status || "Unverified"}</Tag>
      </div>
      <div className="two-col">
        <Panel kicker="CONNECTIONS" heading="Infrastructure">
          <dl className="facts">
            <div>
              <dt>Render backend</dt>
              <dd>{data?.connected ? "API responding" : "Unavailable"}</dd>
            </div>
            <div>
              <dt>Netlify frontend</dt>
              <dd>Page served · provider deployment status unavailable</dd>
            </div>
            <div>
              <dt>TiDB / research storage</dt>
              <dd>{data?.research_ready ? "Connected" : "Unverified"}</dd>
            </div>
            <div>
              <dt>Database size</dt>
              <dd>
                {finite(op?.database?.bytes)
                  ? `${number(op.database.bytes / 1048576, 2)} MB`
                  : "Unavailable"}
              </dd>
            </div>
            <div>
              <dt>Storage measurement</dt>
              <dd>{op?.database?.method || "Unavailable"}</dd>
            </div>
            {finite(op?.database?.estimated_bytes) && <div>
              <dt>SQL metadata estimate (unverified)</dt>
              <dd>{number(op.database.estimated_bytes / 1048576, 2)} MB</dd>
            </div>}
            <div>
              <dt>Provider quota</dt>
              <dd>Unavailable</dd>
            </div>
            <div>
              <dt>Broker</dt>
              <dd>{data?.broker_status || "Unverified"}</dd>
            </div>
            <div>
              <dt>Paper fill reconciliation</dt>
              <dd>{data?.paper_reconciliation?.status || "Not verified"}</dd>
            </div>
          </dl>
        </Panel>
        <details className="lab-surface studio-details compact-disclosure"><summary>Compute and workload</summary><Panel kicker="RESOURCE BUDGET" heading="Compute & workload">
          <div className="metrics">
            <Metric
              label="Peak process memory"
              value={p ? `${number(p.peak_memory_bytes / 1048576, 1)} MB` : "—"}
            />
            <Metric
              label="Cumulative process CPU"
              value={p ? `${number(p.cpu_seconds, 1)} s` : "—"}
            />
          </div>
          <dl className="facts">
            <div>
              <dt>Provider CPU utilization</dt>
              <dd>Unavailable</dd>
            </div>
            <div>
              <dt>Provider memory utilization</dt>
              <dd>Unavailable</dd>
            </div>
            <div>
              <dt>Scheduler</dt>
              <dd>{h?.status || "Unverified"}</dd>
            </div>
            <div>
              <dt>Last scheduler tick</dt>
              <dd>{date(h?.last_tick, true)} CT</dd>
            </div>
            <div>
              <dt>Last successful cycle</dt>
              <dd>{date(h?.last_completed_at, true)} CT</dd>
            </div>
            <div>
              <dt>Kill switch</dt>
              <dd>
                {op?.paper?.kill_switch === true
                  ? "Active"
                  : op?.paper?.kill_switch === false
                    ? "Inactive; approval gates still apply"
                    : "Unavailable"}
              </dd>
            </div>
            <div>
              <dt>Qualification</dt>
              <dd>
                60 genuine sessions + historical, reconciliation and explicit
                approval
              </dd>
            </div>
          </dl>
        </Panel></details>
      </div>
      <Stress data={data} />
      <details className="lab-surface studio-details compact-disclosure"><summary>Data coverage and freshness</summary><Panel
        kicker="DATA FRESHNESS & COVERAGE"
        heading="What the engine actually used"
      >
        {coverage.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Fund</th>
                  <th>Frequency</th>
                  <th>First bar</th>
                  <th>Latest completed bar</th>
                  <th>Bars</th>
                  <th>Source</th>
                </tr>
              </thead>
              <tbody>
                {coverage.map((r) => (
                  <tr key={`${r.symbol}:${r.period}`}>
                    <td>{r.symbol}</td>
                    <td>{r.period}</td>
                    <td>{date(r.data_coverage?.first_bar)}</td>
                    <td>{date(r.asof, r.period === "hourly")}</td>
                    <td>{number(r.bars)}</td>
                    <td>{r.source || "Unavailable"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty />
        )}
      </Panel></details>
      <Panel
        kicker="SAFETY CONTROLS"
        heading="Paper-only. Disabled by default."
      >
        <p>
          Live-money execution is unsupported. Explicit reviewed model/account
          approval, both opt-ins, fresh quotes, risk and position limits,
          pending-order protection, idempotent submission, fill reconciliation
          and emergency shutdown remain mandatory.
        </p>
        {data?.paper_reconciliation?.reason && (
          <p className="negative">{data.paper_reconciliation.reason}</p>
        )}
        {data?.errors?.map((e, i) => (
          <p className="negative" key={i}>
            {e}
          </p>
        ))}
      </Panel>
    </>
  );
}
function PaperFunds({data,onRefresh}) {
  const [kind,setKind]=useState("alternative"),[selected,setSelected]=useState(null),[checking,setChecking]=useState(false),[notice,setNotice]=useState(""),[signalFilter,setSignalFilter]=useState("all");
  const state=data?.experimental_funds, fund=state?.[kind];
  const money=(x)=>typeof x==="number"&&Number.isFinite(x)?x.toLocaleString("en-US",{style:"currency",currency:"USD",maximumFractionDigits:2}):"";
  const compact=(x)=>typeof x==="number"&&Number.isFinite(x)?new Intl.NumberFormat("en-US",{style:"currency",currency:"USD",notation:"compact",maximumFractionDigits:1}).format(x):"";
  const names={LMT:"Lockheed Martin",NOC:"Northrop Grumman",GD:"General Dynamics",RTX:"RTX",BA:"Boeing",LHX:"L3Harris",LDOS:"Leidos",HII:"Huntington Ingalls",PLTR:"Palantir"};
  const reason=(r,s)=>!r?"No reason recorded":r.source==="USAspending"?s+(r.amount_kind==="positive_transaction_obligation"?" reported "+compact(r.amount)+" in contract funding":" listed for a "+compact(r.amount)+" government contract"):r.source==="SEC Form 4"?"Company insider reported buying "+compact(r.amount)+" of "+s+" stock":r.source==="Fund policy"?"Sold after 28 days":r.source==="MiDAS quantitative research"?r.title.replace("Experimental matching model signal","MiDAS model signaled a trade"):r.title;
  const holdings=Object.entries(fund?.positions||{}).map(([symbol,p])=>({symbol,...p,value:p.qty*(p.mark??p.entry)})).sort((a,b)=>b.value-a.value);
  const pending=Object.entries(fund?.pending||{}).map(([symbol,p])=>({symbol,...p}));
  const total=fund?.equity,weight=v=>total>0?100*v/total:0;
  const colors=["#2d5844","#62816f","#a2aa7b","#bca47d","#778991","#a2b4aa","#9d8a73","#8f9ca2","#b8b2a2","#72816b"];
  const receivables=Object.values(fund?.dividend_receivables||{}).reduce((a,r)=>a+r.amount,0);
  const allocations=[...holdings.map((p,i)=>({label:p.symbol,value:p.value,color:colors[i%colors.length]})),...(receivables>0?[{label:"Dividend receivables",value:receivables,color:"#bca47d"}]:[]),...(fund?[{label:"Cash",value:fund.cash,color:"#d5d9ca"}]:[])];
  const history=(fund?.history||[]).filter(x=>x.complete);
  const findings=[...(state?.discovery_events||[]),...(state?.events||[])].filter(e=>signalFilter==="all"||e.assessment?.decision===signalFilter).slice(0,20);
  const detail=selected?.reason;
  const safeLink=u=>typeof u==="string"&&/^https:\/\/(www\.usaspending\.gov\/award\/|www\.sec\.gov\/Archives\/|quantengines\.com\/api-docs$|www\.capitolstockwatch\.com\/$)/.test(u);
  const latestJob=data?.fund_jobs?.[0];
  const statusLabels={ok:"Working",partial:"Limited coverage",unavailable:"Could not connect",setup_required:"Needs setup",rights_review:"Not connected",awaiting_run:"Not checked yet",stale:"Out of date"};
  const sources=state?.sources&&Object.keys(state.sources).length?state.sources:{"USAspending":{status:"awaiting_run",note:"Federal contract records have not been checked yet."},"SEC Form 4":{status:"setup_required",note:"Needs a real SEC contact email."},"Congressional disclosures":{status:"rights_review",note:"Not connected yet."}};
  async function check(){
    setChecking(true);setNotice("");
    try{
      const r=await fetch("/api/funds/check",{method:"POST",headers:{"X-Midas-Fund-Check":"1"},cache:"no-store"});
      if(!r.ok)throw Error("check");
      setNotice("Check requested. Source scans can run outside market hours; new trading decisions are made after market close. Refresh for results.");
      onRefresh?.();
    }catch{setNotice("Could not request a check. Try again or look at Data sources below.");}
    finally{setChecking(false);}
  }
  return <div className="fund-workspace">
    <div className="fund-hero"><div><h2>Paper portfolios</h2><p>Real market prices. Practice money only.</p></div><button className="fund-check" disabled={checking} onClick={check}>{checking?"Requesting…":"Check for new signals"}</button></div>
    {notice&&<p role="status" className="fund-notice">{notice}</p>}
    <div className="fund-tabs">{[["alternative","Alternative data fund"],["quant","ETF fund"]].map(([id,label])=><button className={kind===id?"selected":""} key={id} onClick={()=>{setKind(id);setSelected(null)}}>{label}</button>)}</div>
    <section className="fund-summary">
      <div><p className="eyebrow">{kind==="alternative"?"ALTERNATIVE DATA FUND":"ETF FUND"}</p><div className="fund-value">{fund?money(total):"$10,000"}</div><p className={fund&&total<fund.capital?"negative":"positive"}>{fund?pct(total/fund.capital-1):"Starting budget"}{fund?" since inception": " · not initialized yet"}</p></div>
      <div className="fund-mini"><div><span>Cash available</span><b>{fund?money(fund.cash):"Not set up"}</b></div><div><span>{kind==="alternative"?"Stocks owned":"ETFs owned"}</span><b>{fund?holdings.length:"Not set up"}</b></div><div><span>Planned trades</span><b>{pending.length}</b></div></div>
      <div className="fund-update">{(state?.discovery_checked_at||state?.updated_at)?"Last source check: "+date(state.discovery_checked_at||state.updated_at,true)+" CT":fund?"Cash is ready. First market check has not finished.":"Setting up the fund's starting cash."}{latestJob?.status==="failed"?" · Last check failed.":latestJob?.status==="running"?" · Checking now.":""}</div>
    </section>
    {fund?.valuation_complete===false&&<p className="fund-notice">{fund?.accounting_blocker?"Accounting review required: "+fund.accounting_blocker+". Simulated fills and NAV are paused for this fund.":"Some stock prices are out of date. The fund value may change when new prices arrive."}</p>}
    <div className="fund-overview-grid">
      <section className="panel fund-panel"><h2>Performance</h2><FundChart key={kind} history={history} capital={fund?.capital||10000} benchmark={state?.benchmark_status==="ok"?state?.benchmark?.history||[]:[]}/><p className="footnote">Solid: simulated fund (raw marks with forward dividend and split accounting where verified). Dashed: SPY adjusted-price benchmark from {state?.benchmark?.start_session||"first available common session"}. {state?.benchmark_status==="ok"?"Corporate-action coverage and benchmark adjustments remain subject to provider verification.":"Benchmark unavailable."}</p></section>
      <section className="panel fund-panel"><h2>Where the money is</h2>{fund?<><div className="fund-allocation">{allocations.map(a=><span key={a.label} style={{background:a.color,width:weight(a.value)+"%"}} title={a.label+" "+weight(a.value).toFixed(1)+"%"}/>)}</div><div className="fund-legend">{allocations.map(a=><span key={a.label}><i style={{background:a.color}}/>{a.label} <b>{weight(a.value).toFixed(1)}%</b></span>)}</div></>:<div className="fund-blank">Allocation appears when the fund is set up.</div>}</section>
    </div>
    {fund?.corporate_action_log?.length>0&&<section className="panel fund-panel"><h2>Corporate actions</h2><p>Dividend receivables: {money(receivables)}. Simulated payments are credited on or after the verified payable date.</p>{[...fund.corporate_action_log].reverse().slice(0,8).map((a,i)=><div className="fund-source" key={a.id+":"+a.type+":"+i}><div><b>{a.symbol} · {a.type.replaceAll("_"," ")}</b><p>{a.recorded_session}</p></div><b>{a.amount!=null?money(a.amount):a.ratio+"×"}</b></div>)}</section>}
    <section className="panel fund-panel"><h2>What we own</h2><p>Click any holding to see why we bought it.</p>
      {holdings.length?<div className="table-wrap"><table><thead><tr><th>Stock / ETF</th><th>Value</th><th>% of fund</th><th>Gain / loss</th>{kind==="alternative"&&<th>Buy score</th>}<th>Why we bought it</th></tr></thead><tbody>{holdings.map(p=><tr key={p.symbol}><td><button className="fund-link" onClick={()=>setSelected(p)}><b>{p.symbol}</b> {names[p.symbol]||""} ↗</button></td><td>{money(p.value)}</td><td>{weight(p.value).toFixed(1)}%</td><td>{pct((p.mark??p.entry)/p.entry-1)}{p.mark_stale?" (old price)":""}</td>{kind==="alternative"&&<td><EventScore assessment={p.reason?.assessment} onClick={()=>setSelected(p)}/></td>}<td><button className="fund-link" onClick={()=>setSelected(p)}>{reason(p.reason,p.symbol)}</button></td></tr>)}</tbody></table></div>:<div className="fund-blank"><b>No holdings yet</b><p>{fund?"The fund is holding cash until it finds a qualifying reason to buy.":"The fund has not been initialized."}</p></div>}
    </section>
    <section className="panel fund-panel"><h2>Planned trades</h2><p>Orders that may be simulated at the next market open.</p>
      {pending.length?<div className="table-wrap"><table><thead><tr><th>Stock</th><th>Action</th><th>Amount</th>{kind==="alternative"&&<th>Score</th>}<th>Reason</th></tr></thead><tbody>{pending.map(p=><tr key={p.symbol}><td>{p.symbol}</td><td>{p.side==="buy"?"Buy":"Sell"}</td><td>{p.side==="buy"?money(p.budget):"Full holding"}</td>{kind==="alternative"&&<td><EventScore assessment={p.reason?.assessment} onClick={()=>setSelected(p)}/></td>}<td><button className="fund-link" onClick={()=>setSelected(p)}>{reason(p.reason,p.symbol)} ↗</button></td></tr>)}</tbody></table></div>:<div className="fund-blank">No trades planned.</div>}
    </section>
    <section className="panel fund-panel"><h2>Recent trades</h2>{fund?.trades?.length?<div className="table-wrap"><table><thead><tr><th>Date</th><th>Stock</th><th>Action</th><th>Amount</th>{kind==="alternative"&&<th>Score</th>}<th>Reason</th></tr></thead><tbody>{[...fund.trades].reverse().slice(0,30).map((t,i)=><tr key={t.session+t.symbol+t.side+i}><td>{t.session}</td><td>{t.symbol}</td><td>{t.side==="buy"?"Buy":"Sell"}</td><td>{money(t.notional)}</td>{kind==="alternative"&&<td><EventScore assessment={t.reason?.assessment} onClick={()=>setSelected(t)}/></td>}<td><button className="fund-link" onClick={()=>setSelected(t)}>{reason(t.reason,t.symbol)} ↗</button></td></tr>)}</tbody></table></div>:<div className="fund-blank">No trades have been made yet.</div>}</section>
    {kind==="alternative"&&<LearningStudio data={data}/>}
    {kind==="alternative"&&<section className="panel fund-panel"><div className="chart-toolbar"><div><h2>Latest findings</h2><p>Reports MiDAS found, including those it did not buy.</p></div><div className="chart-ranges">{[["all","All"],["buy","Buy"],["watch","Watch"],["pass","Pass"]].map(([v,l])=><button key={v} aria-pressed={signalFilter===v} onClick={()=>setSignalFilter(v)}>{l}</button>)}</div></div><p className="score-key"><span className="strong">75+ buy candidate</span><span className="watch">55+ watch</span><span className="pass">Below 55 pass</span> · requires sufficient evidence</p>{findings.length?findings.map(e=><div className="fund-source" key={e.id}><div><b>{reason(e,e.symbol)}</b><p>{e.event_date} · {e.source}</p></div><EventScore assessment={e.assessment} onClick={()=>setSelected({symbol:e.symbol,reason:e})}/></div>):<div className="fund-blank">{state?.updated_at?"No reports match this view.":"No source check completed yet."}</div>}</section>}
    <section className="panel fund-panel"><h2>Data sources</h2>{Object.entries(sources).map(([name,s])=><div key={name} className="fund-source"><div><b>{name==="SEC Form 4"?"Company insider purchases":name==="USAspending"?"Government contracts":name}</b><p>{s.note}</p>{typeof s.count==="number"&&<small>{s.count} matching reports</small>}</div><Tag state={s.status==="ok"?"connected":"blocked"}>{statusLabels[s.status]||s.status}</Tag></div>)}
      <details className="fund-technical"><summary>How the fund works</summary><p>The alternative fund checks 30 parent companies and selected subsidiaries for positive government contract transactions of at least $1 million, plus reported insider purchases of at least $25,000 when SEC access is configured. Congressional reports are research-only until verified. New reports are scored after market close. A new buy needs a score of 75/100 and at least 75% of the weighted evidence available. It uses up to 5% of the starting fund value, with a planned sale after 28 days. Contract obligations are not new revenue. A contract buy additionally requires available point-in-time annual revenue; dollar-only scores are research proxies. Insider coverage rotates across ten of the thirty issuers per day.</p><p>Trades are simulated at the following market open with a 0.1% price adjustment for costs. No actual broker orders are placed by these funds. Alpaca execution is {data?.paper_execution_enabled?"authorized separately":"not authorized by the existing broker safety checks"}.</p></details>
    </section>
    {selected&&<div className="fund-modal-backdrop" onClick={()=>setSelected(null)}><section role="dialog" aria-modal="true" aria-label="Trade details" className="fund-modal" onClick={e=>e.stopPropagation()}><div className="fund-hero"><div><p className="eyebrow">{selected.symbol} {names[selected.symbol]||""}</p><h2>{reason(detail,selected.symbol)}</h2></div><button className="fund-link" onClick={()=>setSelected(null)} autoFocus>Close ×</button></div>{kind==="alternative"&&<EventBreakdown assessment={detail?.assessment}/>} {detail?.agency&&<p>Government agency: {detail.agency}</p>}{detail?.amount>0&&<p>Reported amount: <b>{money(detail.amount)}</b></p>}{detail?.source==="USAspending"&&<p>{detail.detail}</p>}<p>Source: {detail?.source||"Not recorded"}</p>{detail?.event_date&&<p>Report or contract date: {detail.event_date}</p>}{detail?.observed_at&&<p>MiDAS found it: {date(detail.observed_at,true)} CT</p>}{detail?.source==="USAspending"&&<p className="footnote">The reported contract amount is not necessarily new revenue. The contract may have been public before MiDAS found it.</p>}{detail?.source==="SEC Form 4"&&<p className="footnote">This is a reported legal disclosure. It does not guarantee the stock will rise.</p>}{safeLink(detail?.url)&&<a href={detail.url} target="_blank" rel="noreferrer">Read the original report ↗</a>}</section></div>}
  </div>;
}

export default function Home() {
  const [tab, setTab] = useState("Overview"),
    [data, setData] = useState(null),
    [state, setState] = useState("loading"),
    [busy, setBusy] = useState(false),
    [updated, setUpdated] = useState(null),
    [initial, setInitial] = useState(null);
  const inFlight = useRef(false);
  const refresh = useCallback(async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    const abort = new AbortController(),
      timer = setTimeout(() => abort.abort(), 58000);
    try {
      const response = await fetch("/api/overview", {
        cache: "no-store",
        signal: abort.signal,
      });
      const payload = await response.json();
      if (!response.ok || !payload.connected) {
        setState(payload.state || "offline");
        return;
      }
      setData(payload);
      setUpdated(new Date().toISOString());
      setState("connected");
    } catch {
      setState("offline");
    } finally {
      clearTimeout(timer);
      setBusy(false);
      inFlight.current = false;
    }
  }, []);
  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 120000);
    return () => clearInterval(t);
  }, [refresh]);
  const rows = strategyRows(data),
    navigate = (name) => {
      setInitial(null);
      setTab(name);
      window.scrollTo(0, 0);
    },
    open = (row) => {
      setInitial(row);
      setTab("Strategies");
      window.scrollTo(0, 0);
    };
  return (
    <div className="workspace">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="MiDAS overview">
          <span className="brand-mark">M.</span>
          <div>
            MiDAS<small>QUANT RESEARCH ENGINE</small>
          </div>
        </a>
        <div className="workspace-label">
          WORKSPACE <span>3.0</span>
        </div>
        <nav aria-label="Workspace">
          {NAV.map((name, i) => (
            <button
              key={name}
              aria-current={tab === name ? "page" : undefined}
              className={tab === name ? "active" : ""}
              onClick={() => navigate(name)}
            >
              <span className="nav-index">0{i + 1}</span>
              {name}
              <span className="nav-arrow">↗</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="orbital">
            <i />
            <i />
            <span>M.</span>
          </div>
          <p>
            Find the signal.
            <br />
            Respect the uncertainty.
          </p>
          <span className="safety-dot" /> PAPER RESEARCH ONLY
          <small>No live-money trading</small>
        </div>
      </aside>
      <main id="main-content">
        <header className="topbar">
          <span>
            <span className="quiet">Workspace / </span>
            {tab}
          </span>
          <div>
            <span
              className={`connection-dot ${state === "connected" ? "positive" : ""}`}
            />
            <span>
              {state === "connected"
                ? "API connected"
                : state === "loading"
                  ? "Connecting"
                  : "Connection unavailable"}
            </span>
            <button
              className="refresh"
              onClick={refresh}
              disabled={busy}
              aria-label="Refresh research data"
            >
              {busy ? "Refreshing…" : "↻ Refresh"}
            </button>
          </div>
        </header>
        <div className="content">
          <div className="page-title">
            <div>
              <p className="eyebrow">MiDAS / RESEARCH WORKSPACE</p>
              <h1>{tab}</h1>
            </div>
            <p>
              {updated
                ? `Fetched ${date(updated, true)} CT`
                : "Awaiting first response"}
              <br />
              <span className="quiet">Real evidence. Clear limitations.</span>
            </p>
          </div>
          {state !== "connected" && (
            <div className="banner" role="status">
              <b>
                {state === "loading"
                  ? "Retrieving saved research…"
                  : state === "setup_required"
                    ? "Engine connection needs configuration"
                    : "Research connection unavailable"}
              </b>
              <p>
                {data
                  ? `Showing the last response fetched ${date(updated, true)} CT. Values may be stale.`
                  : "Unavailable values stay blank. No prices, results or successful jobs are fabricated."}
              </p>
            </div>
          )}
          {tab === "Overview" ? (
            <Overview data={data} rows={rows} open={open} navigate={navigate} />
          ) : tab === "Strategies" ? (
            <Strategies
              key={initial?.key || "register"}
              rows={rows}
              initial={initial}
            />
          ) : tab === "Research lab" ? (
            <Research data={data} rows={rows} open={open} navigate={navigate} />
          ) : tab === "Paper funds" ? (
            <PaperFunds data={data} onRefresh={refresh} />
          ) : tab === "Market conditions" ? (
            <Market data={data} />
          ) : (
            <System data={data} />
          )}
          <footer>
            <b>M.</b>
            <span>
              Historical research · shadow observations · broker fills. Distinct
              evidence, distinct meaning.
            </span>
            <small>MiDAS 3.0</small>
          </footer>
        </div>
      </main>
    </div>
  );
}
