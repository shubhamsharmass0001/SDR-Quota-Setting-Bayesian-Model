// This component owns the responsive UI. Only model and import actions need a Python rerun.
export default function workspace({parentElement, data: d, setTriggerValue}) {
  const root = parentElement.querySelector('#quota')
  const $ = selector => root.querySelector(selector)
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))
  const icon = (name, size=19) => `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${d.icons[name]}</svg>`
  const button = (action, name, title, cls='round') => `<button class="${cls}" data-act="${action}" title="${title}" aria-label="${title}">${icon(name)}</button>`
  const fmt = (v,n=0) => v==null ? '—' : v.toLocaleString('en-US',{maximumFractionDigits:n, minimumFractionDigits:n})
  const money = (v,n=0) => v==null ? '—' : '$'+fmt(v,n)
  const short = v => v>=1e6 ? money(v/1e6,2)+'M' : v>=1e3 ? money(v/1e3,1)+'K' : money(v)
  const pct = (v,n=1) => v==null ? '—' : fmt(v,n)+'%'
  const quarter = q => 'Q'+Math.ceil(Number(q.slice(5,7))/3)+' '+q.slice(0,4)
  const label = key => key.replaceAll('_',' ').replace(/^\w/, c=>c.toUpperCase())
  const sum = (rows,k) => rows.reduce((s,r)=>s+(r[k]||0),0)
  const delta = (v,old) => old ? (v/old-1)*100 : null
  const colors = ['#7b4ced','#da6906','#efbb40']
  const shades = ['#7847ed','#b79bf8','#d8cafa']
  const names = ['On target','Near target','Below 80%']
  const band = r => r.attainment_pct==null ? -1 : r.achieved ? 0 : r.attainment_pct>=80 ? 1 : 2
  const counts = names.map((_,i)=>d.rows.filter(r=>band(r)===i).length)
  const total = counts.reduce((a,b)=>a+b,0)
  const history = d.history.filter(r=>r.quarter_start<=d.quarter)
  const latest = history.length-1
  const actual = sum(d.rows,'actual_sales')
  const previous = sum(d.rows,'lag_1_sales')
  const priorGoal = latest>1 ? d.coverage[latest-2].sales*1.05 : null
  const attainment = actual/d.goal*100
  const regions = [...new Set(d.rows.map(r=>r.region))].sort()
  const ranking = regions.map(region=>{
    const group = d.rows.filter(r=>r.region===region)
    return {region,sales:sum(group,'actual_sales'),goal:sum(group,'target')}
  }).sort((a,b)=>b.sales-a.sales)
  const nav = {Dashboard:'layout-grid', Analytics:'chart-column', Allocation:'layers', Forecasts:'chart-line',
    Fairness:'scale', Backtesting:'history', 'Data quality':'database', Assistant:'sparkles', Settings:'settings'}
  const pages = Object.keys(nav)
  const diag = d.diagnostics
  const alerts = d.rows.filter(r=>r.review_flag.startsWith('REVIEW'))
  const custom = 'Custom'
  const preset = Object.keys(d.presets).find(k=>Object.keys(d.weights).every(f=>d.presets[k][f]===d.weights[f])) || custom
  const ui = {page:pages.includes(d.page)?d.page:'Dashboard', period:'Quarterly', region:'All regions',
    status:'All', query:'', order:'Attainment', start:0, rank:0, dark:localStorage.getItem('quota-theme')==='dark'}
  const selected = (id,options,value,ico='',title='') => `<label class="select">${ico?icon(ico,16):''}<select aria-label="${esc(title||label(id))}" id="${id}">${options.map(opt=>{
    const [v,text]=Array.isArray(opt)?opt:[opt,opt]
    return `<option value="${esc(v)}" ${value===v?'selected':''}>${esc(text)}</option>`
  }).join('')}</select>${icon('chevron-down',16)}</label>`
  const section = (name,content,extra='',cls='') => `<section class="card ${cls}"><div class="row heading"><h2>${name}</h2>${extra}</div>${content}</section>`
  const legend = (name,color) => `<span class="legend"><i style="background:${color}"></i>${esc(name)}</span>`
  const note = text => `<p class="note">${text}</p>`
  const dots = (value,suffix='%') => value==null?'':`<span class="delta ${value<0?'down':''}">${icon(value<0?'arrow-down':'arrow-up',14)}${value>0?'+':''}${fmt(value,1)}${suffix}</span>`
  const metric = (name,value,foot,ico,change=null,suffix='%') => `<section class="card metric">
    <div class="row"><span>${name}</span>${icon(ico,22)}</div>
    <div class="num"><strong>${value}</strong>${dots(change,suffix)}</div><small>${foot}</small></section>`
  const kpis = (...items)=>`<div class="thirds">${items.join('')}</div>`
  const logo = `<svg width="35" height="35" viewBox="0 0 36 36" fill="#7b4ced"><path d="M18 1 26 10 18 17 10 10Z"/><path d="M8 12 16.7 20 16.7 34 1 18Z"/><path d="M28 12 19.3 20 19.3 34 35 18Z"/></svg>`
  const source = d.source==='standalone_synthetic'?'Synthetic data':'Project 1 · sfe_v1'

  function sidebar() {
    const link = p=>`<button data-page="${p}" class="navitem ${ui.page===p?'active':''}">${icon(nav[p])}${p}</button>`
    return `<aside>
      <button class="brand" data-page="Dashboard">${logo}QuotaPlan</button>
      <nav>${pages.slice(0,6).map(link).join('')}<h3>Workspace</h3>${pages.slice(6,8).map(link).join('')}</nav>
      <div class="spacer"></div>
      <div class="source"><b>${icon('database',16)}${source}</b>
      <p>${d.rows.length} territories across ${d.quarters.length} quarters</p>
      <button data-page="Data quality">Manage data</button></div>
      ${link('Settings')}</aside><button class="scrim" data-act="menu" aria-label="Close navigation"></button>`
  }

  function header() {
    return `<header>
      <div class="searchbox">${icon('search',18)}<input id="search" placeholder="Search" type="search" aria-label="Search pages, territories and regions" autocomplete="off"><div id="results" hidden></div></div>
      <div class="tools">${button('theme',ui.dark?'moon':'sun','Toggle theme')}
      ${button('alerts','bell','Review alerts','round alert'+(alerts.length?' marked':''))}
      ${button('help','circle-help','Planning guide')}
      <button class="profile" data-page="Settings"><span class="avatar">SP</span><span>Sales Planning<small>${source}</small></span>${icon('chevron-down',17)}</button></div>
    </header>
    <div class="mobile">${button(ui.page==='Dashboard'?'search':'home',ui.page==='Dashboard'?'search':'arrow-left',ui.page==='Dashboard'?'Search':'Dashboard')}<div class="mob-title"><h1>${ui.page}</h1><small>${source}</small></div>${button('menu','menu','Open navigation')}</div>`
  }
  function toolbar(){
    return `<div class="toolbar row"><h1>${ui.page}</h1><div class="actions">
    ${selected('quarter',d.quarters.slice(1).reverse().map(q=>[q,quarter(q)]),d.quarter,'calendar-days','Target quarter')}
    <button data-act="export" class="primary">${icon('download',16)}Export data</button></div></div>`
  }

  function chart(){
    // Combine directional regions for a compact comparison, preserving the source totals.
    const groups = [
      ['Western',regions.filter(r=>/west$/i.test(r) && r!=='Midwest')],
      ['Eastern',regions.filter(r=>/east$/i.test(r))],
      ['Midwest',regions.filter(r=>!/(west|east)$/i.test(r)||r==='Midwest')]
    ]
    if (groups[2][1].some(r=>r!=='Midwest')) groups[2][0]='Other'
    const annual = ui.period==='Yearly'
    const buckets = {}
    for(const row of history.slice(annual?0:-8)){
      const key=annual?row.quarter_start.slice(0,4):quarter(row.quarter_start)
      const values = buckets[key] ||= [0,0,0]
      groups.forEach(([,keys],i)=>values[i]+=keys.reduce((acc,k)=>acc+row[k],0))
    }
    const bars=Object.entries(buckets)
    const peak=Math.max(1,...bars.map(([,v])=>v.reduce((a,b)=>a+b)))
    const scale = 10**Math.floor(Math.log10(peak/4))
    const step = Math.ceil(peak/4/scale)*scale
    const ticks = [4,3,2,1,0].map(i=>`<div class="tick" style="bottom:${i*25}%"><span>${short(i*step).replace(/\.0+(?=[KM])/,'')}</span></div>`).join('')
    const columns = bars.map(([key,vals],index)=>`<button class="bar" data-bar="${index}" aria-label="${key} · ${vals.map((v,i)=>groups[i][0]+' '+money(v)).join(', ')}">
      <span class="stack" style="animation-delay:${index*42}ms">${vals.map((v,i)=>`<i style="height:${v/step*25}%;background:${colors[i]}"></i>`).join('')}</span>
      <span class="xlabel">${key.replace(' 20'," ’")}</span>
      <span class="tooltip"><b>${key}</b>${vals.map((v,i)=>`<span class="row">${legend(groups[i][0],colors[i])}${money(v)}</span>`).join('')}</span></button>`).join('')
    const info = groups.map(([name,keys])=>name+' includes '+keys.join(', ')).join('. ')
    return section('Sales overview',`<div class="chartinfo"><div><small>${quarter(d.quarter)}</small><b>${short(actual)}</b></div><div><small>Prior quarter</small><b>${short(previous)}</b></div>
      <div class="key" title="${esc(info)}">${groups.map(([n],i)=>legend(n,colors[i])).join('')}</div></div>
      <div class="plot">${ticks}<div class="bars">${columns}</div></div>`,
      selected('period',['Quarterly','Yearly'],ui.period,'calendar-days'),'sales')
  }
  function breakdown(){
    const list = names.map((name,i)=>`<button class="breakrow" data-band="${i}">
      <span><i class="mini c${i}">${icon(['circle-check','target','trending-down'][i],17)}</i>${name}</span>
      <span>${pct(counts[i]/(total||1)*100,0)}</span><span>${counts[i]}</span></button>`).join('')
    return section('Territory performance',`<div class="segments">${names.map((n,i)=>`<div>${legend(n,shades[i])}<b>${pct(counts[i]/(total||1)*100,1)}</b></div>`).join('')}</div>
      <div class="stripes">${counts.map((c,i)=>c?`<span style="flex:${c};background-color:${shades[i]}"></span>`:'').join('')}</div>
      <small class="breakrow"><span>Attainment</span><span>Share</span><span>Count</span></small>${list}`,
      button('bands','ellipsis-vertical','Attainment bands','plain'),'distribution')
  }
  function leaderboard(){
    const list=ranking.slice(ui.rank,ui.rank+3)
    return section('Sales by region',list.map((r,i)=>`<button data-region="${esc(r.region)}" class="rank"><span class="mini c${i}">${icon(['compass','map-pin','map'][i],16)}</span>
      <span class="grow"><span class="row"><b>${esc(r.region)}</b>${pct(actual?r.sales/actual*100:null,2)}</span>
      <span class="track"><i style="width:${actual?r.sales/actual*100:0}%"></i></span></span></button>`).join(''),
      `<div class="pager">${button("rankprev","chevron-left","Previous regions","plain")}${1+ui.rank/3} of ${Math.ceil(ranking.length/3)}${button("ranknext","chevron-right","Next regions","plain")}</div>`,'leader')
  }
  function dashboard(){
    const vs='vs. '+quarter(d.quarters[latest-1])
    return kpis(
      metric('Total sales',money(actual),vs,'banknote',delta(actual,previous)),
      metric('Quota target',money(d.goal),priorGoal?vs+' default':'Based on prior sales','target',delta(d.goal,priorGoal)),
      metric('Quota attainment',pct(attainment,2),counts[0]+' of '+total+' territories hit quota','users',priorGoal?attainment-previous/priorGoal*100:null,' pp')
    )+`<div class="split">${chart()}${breakdown()}</div><div class="halves">${territories(true)}${leaderboard()}</div>`
  }

  function table(rows,columns=null,clickable=false) {
    if(!rows?.length) return note('No rows match this selection.')
    const cols = columns || Object.keys(rows[0]).map(k=>[label(k),k])
    return `<div class="scroll"><table><thead><tr>${cols.map(([title])=>`<th>${esc(title)}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(r=>`<tr ${clickable?'data-id="'+esc(r.territory_id)+'"':''}>${cols.map(([title,k,fn])=>
        `<td>${clickable&&k==='territory_id'?`<button class="id" data-id="${esc(r[k])}">${esc(r[k])}</button>`:esc(fn?fn(r[k],r):r[k]??'—')}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
  }
  const dollars = v=>money(v,0)
  const percent = v=>pct(v,1)
  const identity = [['Territory','territory_id'],['Region','region']]
  const baseCols = [...identity,['Sales','actual_sales',dollars],['Quota','target',dollars],['Attainment','attainment_pct',percent]]
  function filtered(){
    const key = {'Sales':'actual_sales','Quota':'target','Attainment':'attainment_pct','Probability':'prob_achieve'}[ui.order]
    return d.rows.filter(r=>
      (ui.region==='All regions'||r.region===ui.region) &&
      (ui.status==='All'||ui.status===names[band(r)]||(ui.status==='Flagged'&&alerts.includes(r))) &&
      (r.territory_id+' '+r.region).toLowerCase().includes(ui.query.toLowerCase().trim())
    ).sort((a,b)=>(b[key]??-1)-(a[key]??-1))
  }
  function listContent(small){
    const data=filtered()
    const cols = small ? [identity[0],['Attainment','attainment_pct',percent],['Sales','actual_sales',dollars]]
      : ui.page==='Forecasts' ? [...identity,['Quota','target',dollars],['Median','forecast_median',dollars],
          ['80% interval','pi80_low',(v,r)=>v==null?'—':money(v)+' – '+money(r.pi80_high)],
          ['95% interval','pi95_low',(v,r)=>v==null?'—':money(v)+' – '+money(r.pi95_high)],
          ['Chance of hitting quota','prob_achieve',v=>v==null?'—':pct(v*100)]]
        : ui.page==='Allocation' ? [...identity,['Prior sales','lag_1_sales',dollars],['Benchmark','benchmark_target_rescaled',dollars],['Share','combined_share',v=>pct(v*100,2)],['Quota','target',v=>money(v,2)]]
        : [...baseCols,['Growth needed','required_growth_pct',percent]]
    const limit=small?4:10
    return table(data.slice(ui.start,ui.start+limit),cols,true)+(small?'<button class="textlink" data-page="Analytics">View all territories '+icon('arrow-right',16)+'</button>':
      `<div class="row foot"><small>${data.length?ui.start+1:0}–${Math.min(data.length,ui.start+limit)} of ${data.length} territories</small>
      <div class="pager"><button data-act="prev" aria-label="Previous results" ${!ui.start?'disabled':''}>${icon('chevron-left')}</button>
      <button data-act="next" aria-label="Next results" ${ui.start+limit>=data.length?'disabled':''}>${icon('chevron-right')}</button></div></div>`)
  }
  // Both comparisons share the same axes. The diagonal marks a quota equal to the baseline.
  function comparison(){
    const forecast = ui.page==='Forecasts'
    const key=forecast?'forecast_median':'lag_1_sales'
    const rows=filtered().filter(r=>r[key]!=null)
    const title=forecast?'Forecast vs. quota':'Prior sales vs. quota'
    if(!rows.length) return ''
    const max=Math.max(1,...rows.flatMap(r=>[r.target,r[key]]))
    const step=10**Math.floor(Math.log10(max/4))
    const limit=Math.ceil(max/4/step)*step*4
    const pos=v=>(100*v/limit).toFixed(3)+'%'
    const axis = [0,1,2,3,4].map(i=>{
      const text=short(i*limit/4).replace(/\.0+(?=[KM])/,'')
      return `<span class="tick" style="bottom:${i*25}%"><span>${text}</span></span><span class="xtick" style="left:${i*25}%">${text}</span>`
    }).join('')
    const labels=forecast?['Within range','Below 25%','Above 85%']:regions
    const palette=forecast?colors:[...colors,'#388be7','#30a699','#cb548b']
    const points=rows.map(r=>{
      const index=forecast?(r.review_flag==='REVIEW_LOW_PROB'?1:r.review_flag==='REVIEW_HIGH_PROB'?2:0):regions.indexOf(r.region)
      return `<button class="point" data-id="${esc(r.territory_id)}" style="left:${pos(r[key])};bottom:${pos(r.target)};background:${palette[index%palette.length]}" title="${esc(r.territory_id)} · ${money(r[key])} → ${money(r.target)}" aria-label="Inspect ${esc(r.territory_id)}"></button>`
    }).join('')
    return section(title,`<div class="key">${labels.map((n,i)=>legend(n,palette[i%palette.length])).join('')}</div>
      <small>Quota</small><div class="plot compare">${axis}<svg viewBox="0 0 100 100" preserveAspectRatio="none"><path stroke="currentColor" stroke-dasharray="5 5" vector-effect="non-scaling-stroke" d="M0 100L100 0"/></svg>${points}</div>
      <small class="axisname">${forecast?'Forecast median':'Previous quarter sales'}</small>`,icon('chart-no-axes-combined',20),'comparison')
  }


  function territories(small=false){
    const search=`<div class="searchbox compact">${icon('search',16)}<input type="search" id="find" aria-label="Search territories" placeholder="Search" value="${esc(ui.query)}"></div>`
    const tabs=`<div class="tabs">${['All',...names,...(!small&&alerts.length?['Flagged']:[])].map(n=>`<button data-tab="${n}" class="${ui.status===n?'chosen':''}">${n}</button>`).join('')}</div>`
    const filters=small?'':`<div class="filters">
      <div><small>Region</small>${selected('region',['All regions',...regions],ui.region)}</div>
      <div><small>Sort by</small>${selected('order',['Attainment','Sales','Quota',...(diag.n_posterior_draws?['Probability']:[])],ui.order)}</div>
      <button data-act="reset" class="outline">Reset</button></div>`
    return filters+(!small&&['Forecasts','Allocation'].includes(ui.page)?'<div id="compare">'+comparison()+'</div>':'')+section(small?'Top territories':ui.page==='Forecasts'?'Territory forecasts':'Territory performance',
      tabs+`<div id="list">${listContent(small)}</div>`,search,small?'top':'full')
  }
  function analytics(){
    let offset=0
    const parts=counts.map((n,i)=>{
      const len=n/(total||1)*100
      const line=n?`<path d="M10,96 A86,86 0 0 1 182,96" pathLength="100" fill="none" stroke="${colors[i]}" stroke-width="12" stroke-linecap="round" stroke-dasharray="${Math.max(.01,len-6)} 110" stroke-dashoffset="-${offset+3}"/>`:''
      offset+=len
      return line
    }).join('')
    return kpis(
      section('Quarterly sales',`<div class="amount"><small>Actual sales</small><strong>${money(actual)}</strong><small>Target ${money(d.goal)}</small></div>`,icon('banknote',22)),
      section('Attainment',`<div class="gauge"><div><svg viewBox="0 0 192 105">${parts}</svg><b>${total}<small>Territories</small></b></div>
      <div>${names.map((n,i)=>`<span>${legend(n,colors[i])} <b>${counts[i]}</b></span>`).join('')}</div></div>`,icon('users',22)),
      leaderboard())+territories()
  }

  const fields = ['historical_sales','market_potential','growth_opportunity','capacity']
  function allocation(){
    const form=`<form id="allocate"><div class="halves">
      <label>National quota (USD)<input type="number" min="0.01" step="0.01" id="goal" value="${d.goal}" required></label>
      <div>Weight preset${selected('preset',[...Object.keys(d.presets),custom].map(k=>[k,k==='proposed_default'?'Proposed default':label(k)]),preset)}</div></div>
      <div class="weights">${fields.map(k=>`<label><span class="row">${label(k)}<output>${+(d.weights[k]*100).toFixed(2)}%</output></span>
      <input type="range" min="0" max="100" step=".5" id="${k}" value="${d.weights[k]*100}"></label>`).join('')}</div>
      <div class="row wrap"><span id="sum">Total weight · 100%</span><div class="actions">
      <button type="button" class="outline" data-act="defaults">Reset</button><button class="primary" id="apply">Apply plan</button></div></div></form>`
    return section('Allocation simulator',form,icon('sliders-horizontal',21))+
      kpis(metric('National quota',money(d.goal,2),'Current plan','target'),metric('Allocated',money(d.allocation.post_round_total,2),d.allocation.reconciled?'Reconciled to the cent':'Check totals','circle-check'),
      metric('Eligible territories',d.allocation.eligible_territories,'Across '+regions.length+' regions','map-pin'))+territories()
  }

  function forecasts(){
    if(!diag.n_posterior_draws) return section('Bayesian forecast',note(esc(diag.reason||'No saved forecast for '+quarter(d.quarter)+'. Run the model to calculate intervals and quota probabilities. This can take several minutes.'))+
      '<button class="primary" data-act="fit">Run forecast</button>')+territories()
    return kpis(metric('Posterior draws',fmt(diag.n_posterior_draws),diag.mode+' · '+diag.chains+' chains · '+diag.n_train_rows+' rows','chart-line'),
      metric('Targets to review',alerts.length,'Below 25% or above 85% probability','flag'),
      metric('Max R-hat',diag.max_rhat??'—',diag.divergences+' divergences · min ESS '+Math.floor(Math.min(diag.min_ess_bulk,diag.min_ess_tail)),'radio'))+
      (!diag.stable?'<div class="warning">'+icon('circle-alert')+'The model has a convergence warning. Treat these forecasts and review flags as preliminary.</div>':'')+territories()
  }
  function fairness(){
    const f=d.fairness
    if(f.status!=='OK') return section('Fairness diagnostics',note(esc(f.reason)))
    return kpis(metric('Mean attainment',pct(f.overall_mean_attainment_pct,2),'Equal weight per territory','users'),
      metric('Achievement rate',pct(f.overall_achievement_rate_pct),'Territories hitting quota','target'),
      metric('Regional gap',fmt(f.max_regional_mean_gap_pct,2)+' pp','Highest minus lowest mean','scale'))+
      section('Regional fairness',table(f.group_summary,[['Region','region'],['Territories','n'],['Mean','mean_attainment_pct',percent],
      ['Median','median_attainment_pct',percent],['Achieved','achievement_rate_pct',percent],['Difficulty','mean_target_difficulty']])+note(esc(f.interpretation_note)))+
      section('Statistical tests',table([{test:'ANOVA',stat:f.anova.f_stat,p:f.anova.p_value},{test:'Kruskal–Wallis',stat:f.kruskal_wallis.h_stat,p:f.kruskal_wallis.p_value}],
        [['Test','test'],['Statistic','stat'],['p-value','p']]))+
      section('Regression coefficients',f.regression?.coefficients?table(f.regression.coefficients):note(esc(f.regression?.reason||'Insufficient data')))
  }
  function backtesting(){
    const b=d.backtest
    const results = b.status==='OK'?section('Forecast accuracy',note(b.n_evaluated_quarters+' holdout quarters · '+quarter(b.evaluated_quarters[0])+' – '+quarter(b.evaluated_quarters.at(-1))+' · Default weights')+
      table(b.forecast_accuracy,[['Model','model'],['Average MAE','avg_mae',v=>money(v,2)],['Average WAPE','avg_wape_pct',percent]]))+
      section('Quota comparison',table(b.quota_method_comparison,[['Method','method',label],['Mean attainment','mean_attainment_pct',percent],['Std. deviation','std_attainment_pct',percent],['Regional gap (pp)','regional_mean_gap_pct'],['Achievement','achievement_rate_pct',percent]])+note(b.note)):note(esc(b.reason))
    return results+section('Weight sensitivity · '+quarter(d.quarter),table(d.sensitivity,[['Preset','preset',label],['Std. deviation','std_attainment_pct',percent],['Regional gap (pp)','regional_mean_gap_pct'],['Median growth needed','median_required_growth_pct',percent]]))
  }

  function dataQuality(){
    const preview=d.preview
    return kpis(metric('Territories',d.rows.length,source,'map'),metric('Territory quarters',fmt(sum(d.coverage,'rows')),d.quarters.length+' quarters','calendar-days'),
      metric('Unassigned targets',pct(d.missing),'In the input data','target'))+
      section('Data source',`<div class="row wrap">${selected('source',[['auto','Automatic'],['synthetic','Standalone synthetic'],['sfe_v1','Project 1 · sfe_v1']],d.mode)}
      <button class="primary" data-act="source">Load source</button></div>`+
      note('This simulation uses pseudonymous territories and synthetic sales. Automatic mode uses the Project 1 export when available. Changing source resets the plan.')+
      `<details><summary>Source manifest</summary><pre>${esc(JSON.stringify(d.manifest,null,2))}</pre></details>`)+
      section('Validate a file',note('Preview a CSV or Excel file with territory, quarter and sales columns. Validation leaves your plan unchanged.')+
      `<form id="upload" class="row wrap"><input id="file" aria-label="Territory file" type="file" accept=".csv,.xlsx" required><button class="primary">${icon('upload',16)}Validate file</button></form>`+
      (preview?note(esc(preview.name)+' · '+preview.summary.accepted_rows+' accepted · '+preview.summary.rejected_rows+' rejected')+
      `<details><summary>Column mapping</summary><pre>${esc(JSON.stringify(preview.mapping,null,2))}</pre></details>`+
      (preview.rejected.length?'<button class="outline" data-act="rejects">Download rejected rows</button>'+table(preview.rejected.slice(0,10)):''):''))
      +section('Sales reconciliation',table(d.coverage,[['Quarter','quarter_start',quarter],['Rows','rows'],['Territories','territories'],['Sales','sales',dollars],['Assigned targets','assigned',dollars]]))
  }

  const questions=['Which territories have the hardest targets?', 'Which regions miss targets?', 'How is previous sales volume associated with attainment?', 'What changes if market potential gets 40% weight?', 'Which targets warrant review?']
  function assistant(){
    const a=d.answer
    return section('Planning assistant',note('Choose a question or ask about the active plan. Answers use the project’s calculation rules.')+
      `<div class="questions">${questions.map((q,i)=>`<button class="outline" data-question="${i}">${esc(q)}</button>`).join('')}</div>
      <form class="actions" id="ask"><input id="question" aria-label="Question" placeholder="Ask about quotas or attainment" required><button class="primary">${icon('send',17)}Ask</button></form>`,icon('sparkles',22))+
      (a?section(esc(a.question),note(esc(a.answer.replace(/[\x60*]/g,'').replaceAll('_',' ')))+(['hardest_targets','review_flags'].includes(a.intent)?caveat:'')+(a.evidence?.length?table(a.evidence):'')):'')
  }
  function settings(){
    return section('Appearance',`<div class="row">Theme ${selected('theme',['Light','Dark'],ui.dark?'Dark':'Light')}</div>`)+
      section('Sales Planning',note(source+' · '+d.rows.length+' territories · USD')+
      '<div class="actions"><button class="outline" data-page="Data quality">Manage data</button><button class="primary" data-page="Allocation">Edit plan</button></div>')
  }


  const views={Dashboard:dashboard, Analytics:analytics, Allocation:allocation, Forecasts:forecasts, Fairness:fairness, Backtesting:backtesting, 'Data quality':dataQuality, Assistant:assistant, Settings:settings}
  function render(){
    root.className=ui.dark?'dark':''
    root.innerHTML=`<div class="shell">${sidebar()}<main>${header()}<div class="body">${toolbar()}${views[ui.page]()}</div></main></div>
      <dialog></dialog><div id="toast" hidden role="status"></div>`
  }
  let timer
  function toast(text,permanent=false){
    clearTimeout(timer)
    const el=$('#toast')
    el.textContent=text
    el.hidden=false
    if(!permanent) timer=setTimeout(()=>el.hidden=true,3400)
  }
  function submit(kind,args={}){
    toast(kind==='fit'?'Running forecast… This may take a few minutes.':'Updating…',true)
    $('.shell').inert=true
    setTriggerValue('request',{kind,page:ui.page,...args})
  }
  function reset(){
    Object.assign(ui,{region:'All regions',status:'All',query:'',order:'Attainment',start:0,rank:0})
  }
  function go(page,filters={}){
    reset()
    Object.assign(ui,{page},filters)
    render()
  }
  function refreshTable(){
    const small=ui.page==='Dashboard'
    if($('#compare')) $('#compare').innerHTML=comparison()
    $('#list').innerHTML=listContent(small)
    root.querySelectorAll('[data-tab]').forEach(el=>el.classList.toggle('chosen',el.dataset.tab===ui.status))
  }
  function dialog(title,html){
    const modal=$('dialog')
    modal.innerHTML=`<div class="row heading"><h2>${esc(title)}</h2>${button('close','x','Close','plain')}</div>${html}`
    if(!modal.open) modal.showModal()
  }
  const caveat = diag.status==='CONVERGENCE_WARNING'?note('Forecasts are preliminary due to a convergence warning.'):''
  function detail(id){
    const r=d.rows.find(t=>t.territory_id===id)
    const items=[['Sales',money(r.actual_sales,2)],['Quota',money(r.target,2)],['Attainment',pct(r.attainment_pct,2)],['Prior sales',money(r.lag_1_sales,2)],['Forecast median',money(r.forecast_median,2)],['Chance of hitting quota',r.prob_achieve==null?'—':pct(r.prob_achieve*100)]]
    dialog(id+' · '+r.region,items.map(([k,v])=>`<div class="row detail"><span>${k}</span><b>${v}</b></div>`).join('')+caveat)
  }
  function exportRows(rows,name){
    if(!rows?.length) return toast('No rows to export')
    const keys=Object.keys(rows[0])
    const cell=v=>{
      const s=typeof v==='string' && /^[=+@\-\t\r]/.test(v)?"'"+v:String(v??'')
      return '"'+s.replaceAll('"','""')+'"'
    }
    const csv=[keys,...rows.map(r=>keys.map(k=>r[k]))].map(row=>row.map(cell).join(',')).join('\r\n')
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8;'}))
    a.download=name+'-'+d.quarter+'.csv'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),1000)
    toast('CSV exported · '+rows.length+' rows')
  }
  function search(input){
    const key=input.value.toLowerCase().trim()
    const results=input.nextElementSibling
    const links=pages.filter(p=>p.toLowerCase().includes(key)).map(p=>`<button data-page="${p}">${icon(nav[p])}${p}</button>`)
    if(key){
      regions.filter(r=>r.toLowerCase().includes(key)).forEach(r=>links.push(`<button data-region="${esc(r)}">${icon('map-pin')}${esc(r)}</button>`))
      d.rows.filter(r=>r.territory_id.toLowerCase().includes(key)).slice(0,6).forEach(r=>links.push(`<button data-id="${esc(r.territory_id)}">${icon('target')}${esc(r.territory_id)} · ${esc(r.region)}</button>`))
    }
    results.innerHTML=links.join('')||note('No matching page or territory.')
    results.hidden=false
  }
  function theme(){
    ui.dark=!ui.dark
    localStorage.setItem('quota-theme',ui.dark?'dark':'light')
    root.classList.toggle('dark',ui.dark)
    $('[data-act="theme"]').innerHTML=icon(ui.dark?'moon':'sun')
    if($('#theme')) $('#theme').value=ui.dark?'Dark':'Light'
  }
  function weights(){
    return Object.fromEntries(fields.map(k=>[k,Number($('#'+k).value)/100]))
  }
  function setWeights(values){
    fields.forEach(k=>{
      const input=$('#'+k)
      if(values) input.value=values[k]*100
      input.previousElementSibling.querySelector('output').textContent=input.value+'%'
    })
    const total=Object.values(weights()).reduce((a,b)=>a+b,0)
    const invalid=Math.abs(total-1)>.0001
    $('#sum').textContent='Total weight · '+pct(total,1)+(invalid?' · must equal 100%':'')
    $('#sum').classList.toggle('bad',invalid)
    $('#apply').disabled=invalid
  }
  function ask(question){
    if(!diag.n_posterior_draws && /review|flag|exception/i.test(question)) return dialog('Forecast needed','Run a forecast for this quarter to check review flags.')
    submit('ask',{question})
  }
  root.onsubmit=e=>{
    e.preventDefault()
    if(e.target.id==='allocate') submit('plan',{weights:weights(),goal:Number($('#goal').value)})
    if(e.target.id==='ask') ask($('#question').value)
    if(e.target.id==='upload'){
      const file=$('#file').files[0]
      const reader=new FileReader()
      reader.onload=()=>submit('upload',{name:file.name,file:reader.result.split(',')[1]})
      reader.onerror=()=>toast('Could not read file.')
      reader.readAsDataURL(file)
    }
  }
  root.oninput=e=>{
    const input=e.target
    if(input.id==='find'){ui.query=input.value; ui.start=0; refreshTable()}
    if(['search','mobile-search'].includes(input.id)) search(input)
    if(fields.includes(input.id)){$('#preset').value=custom; setWeights()}
  }
  root.onchange=e=>{
    const {id,value}=e.target
    if(id==='quarter') submit('quarter',{quarter:value})
    if(id==='period'){
      ui.period=value
      $('.sales').outerHTML=chart()
    }
    if(['region','order'].includes(id)){ui[id]=value;ui.start=0;refreshTable()}
    if(id==='theme') theme()
    if(id==='preset') setWeights(d.presets[value])
  }
  root.onkeydown=e=>{
    if(e.key==='Escape'){$('#results').hidden=true;root.classList.remove('open')}
    if(e.key==='Enter'&&['search','mobile-search'].includes(e.target.id)) e.target.nextElementSibling.querySelector('button')?.click()
  }
  root.onclick=e=>{
    const b=e.target.closest('button,tr[data-id]')
    if(e.target.id!=='search') $('#results').hidden=true
    if(e.target.id==='search') search(e.target)
    if(!b) return
    const {act,page,tab,band:idx,region,id,question}=b.dataset
    if(page) return go(page)
    if(id) return detail(id)
    if(region) return go('Analytics',{region})
    if(idx) return go('Analytics',{status:names[idx]})
    if(tab){ui.status=tab;ui.start=0;return refreshTable()}
    if(question) return ask(questions[question])
    switch(act){
      case 'menu':root.classList.toggle('open');break
      case 'home':go('Dashboard');break
      case 'theme':theme();break
      case 'close':$('dialog').close();break
      case 'search':
        dialog('Search','<input id="mobile-search" type="search" placeholder="Page, territory or region"><div class="results"></div>')
        $('#mobile-search').focus()
        search($('#mobile-search'))
        break
      case 'alerts':
        dialog('Review alerts',caveat+note(diag.n_posterior_draws?alerts.length+' territories are outside the 25–85% probability range.':'Run a forecast to see alerts for this quarter.')+
        '<button class="primary" data-page="Forecasts">View forecasts</button>'+ (alerts.length?table(alerts,[...identity,['Probability','prob_achieve',v=>pct(v*100)]],true):''))
        break
      case 'bands':
        dialog('Territory performance',note('On target means sales reached at least 100% of quota. Near target covers 80% to under 100%. The remaining measured territories are below 80%.')+'<button class="primary" data-page="Analytics">View analytics</button>')
        break
      case 'help':
        dialog('Planning guide',note('The default quota is 5% above prior-quarter sales. Allocation splits it by sales history, market potential, growth opportunity and capacity.')+
        note('The sales chart groups Northwest, Southwest and West together. East includes Northeast and Southeast. Yearly totals include only quarters through your selection.')+
        note('Analytics shows territory results. Fairness compares regional means. Backtesting compares default methods on past quarters.')+caveat)
        break
      case 'rankprev': case 'ranknext':
        ui.rank=(ui.rank+(act==='rankprev'?-3:3)+3*Math.ceil(ranking.length/3))%(3*Math.ceil(ranking.length/3))
        $('.leader').outerHTML=leaderboard()
        break
      case 'prev':case 'next': ui.start+=act==='prev'?-10:10;refreshTable();break
      case 'reset':go(ui.page);break
      case 'defaults':$('#goal').value=d.defaultGoal;$('#preset').value='proposed_default';setWeights(d.presets.proposed_default);break
      case 'fit':submit('fit');break
      case 'source':submit('source',{mode:$('#source').value});break
      case 'rejects':exportRows(d.preview.rejected,'rejected');break
      case 'export':{
        const datasets={'Data quality':d.coverage,Fairness:d.fairness.group_summary,Backtesting:d.backtest.per_quarter_forecast,Assistant:d.answer?.evidence}
        exportRows(datasets[ui.page] || (ui.page==='Dashboard'?d.rows:filtered()),'quota-'+ui.page.toLowerCase().replaceAll(' ','-'))
        break
      }
    }
  }
  render()
  if(d.error) dialog('Could not update plan',note(esc(d.error)))
  else if(d.notice) toast(d.notice)
}
