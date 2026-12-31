// This component owns the responsive UI. Only model and import actions need a Python rerun.
export default function workspace({parentElement, data: d, setTriggerValue}) {
  const root = parentElement.querySelector('#quota')
  root.activeReport=d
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
  const colors = ['var(--accent)','var(--secondary)','var(--neutral)']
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
  const nav = {Dashboard:'layout-grid', Analytics:'chart-column', Allocation:'layers', Forecasts:'chart-line', 'Risk lab':'target',
    Fairness:'scale', Backtesting:'history', 'Data quality':'database', Assistant:'sparkles', Settings:'settings'}
  const pages = Object.keys(nav)
  const diag = d.diagnostics
  const alerts = d.rows.filter(r=>r.review_flag.startsWith('REVIEW'))
  const custom = 'Custom'
  const preset = Object.keys(d.presets).find(k=>Object.keys(d.weights).every(f=>d.presets[k][f]===d.weights[f])) || custom
  const ui = {page:pages.includes(d.page)?d.page:'Dashboard', region:'All regions', period:'Quarterly',
    status:'All', query:'', order:'Attainment', start:0, rank:0, dark:localStorage.getItem('quota-theme')==='dark'}
  const selected = (id,options,value,ico='',title='') => `<label class="select">${ico?icon(ico,16):''}<select aria-label="${esc(title||label(id))}" id="${id}">${options.map(opt=>{
    const [v,text]=Array.isArray(opt)?opt:[opt,opt]
    return `<option value="${esc(v)}" ${value===v?'selected':''}>${esc(text)}</option>`
  }).join('')}</select>${icon('chevron-down',16)}</label>`
  const section = (name,content,extra='',cls='') => `<section class="card ${cls}"><div class="row heading"><h2>${name}</h2>${extra}</div>${content}</section>`
  const legend = (name,color) => `<span class="legend"><i style="background:${color}"></i>${esc(name)}</span>`
  const note = text => `<p class="note">${text}</p>`
  const metric = (name,value,foot,ico) => `<section class="card metric">
    <div class="row"><span>${name}</span>${icon(ico,22)}</div>
    <div class="num"><strong>${value}</strong></div><small>${foot}</small></section>`
  const kpis = (...items)=>`<div class="thirds">${items.join('')}</div>`
  const source = d.source==='standalone_synthetic'?'Synthetic data':'Project 1 · sfe_v1'
  const top = [...d.rows].sort((a,b)=>b.actual_sales-a.actual_sales)
  const best = [...d.rows].sort((a,b)=>(b.attainment_pct??-1)-(a.attainment_pct??-1))[0]
  const accent = 'var(--accent)'
  const report = {expanded:ranking[1]?.region||ranking[0]?.region, start:0, compare:true,
    list:'Sales', bars:'Attainment', metric:'Sales', descending:true}
  const savedPages = key=>JSON.parse(localStorage.getItem(key)||'[]').filter(p=>pages.includes(p))
  const favorites=savedPages('quota-starred')
  const recent=savedPages('quota-recent')
  const remember = (key,list)=>localStorage.setItem(key,JSON.stringify(list))
  const ratio = (v,den)=>den?v*100/den:null
  const place = (region)=>regions.indexOf(region)
  const rIcon = region=>icon(['globe','compass','map','crosshair','map-pin','route'][place(region)%6]||'map',18)
  // Small, consistent landscape badges distinguish synthetic regions and territories.
  function badge(region){
    const i=place(region)
    return `<span class="landscape land-${i%6}" aria-hidden="true"><svg viewBox="0 0 40 40">
      <circle cx="${i%2?14:27}" cy="14" r="6" fill="#fff6cc"/>
      <path fill="var(--far)" d="M0 23 10 11 18 20 26 13 40 24V40H0Z"/>
      <path fill="var(--near)" d="M0 17Q10 26 23 23L40 16V40H0Z"/>
      <path fill="var(--water)" d="M0 24Q17 26 40 22V40H0Z"/>
      <path fill="none" stroke="#fff" stroke-opacity=".62" d="M7 28h12m-3 3h12m-6-5h11"/>
      <path fill="var(--near)" d="M0 29 10 34 19 36 40 27V40H0Z"/></svg></span>`
  }
  function sidebar(){
    const link = (p,name=p,count='')=>`<button data-page="${p}" class="navitem ${ui.page===p?'active':''}" ${ui.page===p?'aria-current="page"':''}>${name}${count?`<em>${count}</em>`:''}</button>`
    const shortcut=(p,ico)=>`<button class="round ${ui.page===p?'current':''}" data-page="${p}" aria-label="${p}" title="${p}">${icon(ico,22)}</button>`
    return `<aside><div class="rail"><button data-page="Dashboard" class="logo" aria-label="QuotaPlan home">Q</button>
      ${shortcut('Analytics','chart-no-axes-combined') }${shortcut('Dashboard','blocks') }${shortcut('Forecasts','file-text') }${shortcut('Allocation','command') }${shortcut('Fairness','chart-pie')}
      <div class="spacer"></div>${shortcut('Assistant','message-circle') }${shortcut('Settings','settings') }</div>
      <div class="tree"><button class="brand" data-act="workspace">QuotaPlan ${icon('chevron-down',16)}</button>
      <nav><button data-act="starred" class="quick">${icon('star',16)}Starred</button>
      <button data-act="recent" class="quick">${icon('history',16)}Recent</button>
      ${link('Analytics','Territories')}${link('Allocation','Quota planning')}
      <details open><summary>Dashboard ${icon('chevron-down',16)}</summary>
        <div class="branch">${link('Dashboard','Sales report')}
        <details open><summary>Regions ${icon('chevron-down',16)}</summary>
        <div class="branch">${regions.map(r=>`<button class="navitem" data-region="${esc(r)}">${esc(r)}</button>`).join('')}</div>
        </details></div>
      </details>
      <details open><summary>Reports ${icon('chevron-down',16)}</summary><div class="branch">
        ${link('Forecasts','Forecasts',alerts.length)}${link('Risk lab')}${link('Fairness') }${link('Backtesting')}
      </div></details>
      <details open><summary>Workspace ${icon('chevron-down',16)}</summary><div class="branch">
        ${link('Data quality') }${link('Assistant') }${link('Settings')}
      </div></details></nav>
      <button class="quick dataset" data-page="Data quality">${icon('database',15)}${source}</button></div>
    </aside><button class="scrim" data-act="menu" aria-label="Close navigation"></button>`
  }
  function themeButton(){
    const name=ui.dark?'Light mode':'Dark mode'
    return `<button class="theme-button" aria-label="Switch to ${name.toLowerCase()}" title="Switch to ${name.toLowerCase()}" data-act="theme">${icon(ui.dark?'sun':'moon',18)}<span>${name}</span></button>`
  }
  function header(){
    return `<header>
      ${button('menu','menu','Open navigation','round openMenu')}
      <div class="searchbox">${icon('search',19)}<input id="search" placeholder="Try searching “forecasts”" type="search" aria-label="Search pages, territories and regions" autocomplete="off"><div id="results" hidden></div></div>
      <div class="tools">${themeButton()}
      <button class="profile" aria-label="Workspace menu" title="Workspace menu" data-act="workspace">${icon('menu',18)}${badge('West')}</button>
      <button class="round add" data-page="Allocation" title="Create a quota plan" aria-label="Create a quota plan">${icon('plus',24)}</button></div>
    </header>`
  }
  function starButton(){
    const starred=favorites.includes(ui.page)
    return button('star','star',starred?'Remove from starred':'Star this page','round'+(starred?' starred':''))
  }
  function toolbar(){
    const home = ui.page==='Dashboard'
    const title=home?'Sales report':ui.page
    return `<div class="row report-tools"><div class="actions pins">
      ${button('pick','plus','Choose a region')}
      ${ranking.slice(0,3).map(r=>`<button class="chip" data-pick="${esc(r.region)}">${badge(r.region)}${esc(r.region)}</button>`).join('')}
      <button class="all-regions" title="All territories" aria-label="All territories" data-page="Analytics"><span>Q</span></button>
      </div><div class="actions">
      ${button('alerts','bell','Review alerts','round'+(alerts.length?' marked':''))}
      ${button('export','download','Export data')}
      ${starButton()}
      </div></div>
      <div class="toolbar row"><h1>${title}</h1><div class="actions">
      ${home?`<button class="switch" data-act="compare" role="switch" aria-checked="${report.compare}" title="Compare to prior quarter"><i></i>Compare</button>`:''}
      ${selected('quarter',d.quarters.slice(1).reverse().map(q=>[q,quarter(q)]),d.quarter,'calendar-days','Target quarter')}
      </div></div>`
  }
  function change(value,unit='%'){
    if(!report.compare||value==null) return ''
    return `<span class="shift">${icon(value<0?'chevrons-down':'chevrons-up',15)}${fmt(Math.abs(value),1)}${unit}</span>`
  }
  function headline(){
    const [whole,cents]=money(actual,2).split('.')
    const lead=(label,r,value,style)=>`<button class="highlight ${style}" data-id="${esc(r.territory_id)}">
      <span class="row">${label} ${style?icon('star',15):''}</span><strong>${value}</strong>
      <span class="row"><span>${badge(r.region)}${esc(r.territory_id)}</span>${icon('chevron-right',16)}</span></button>`
    const box=(label,value,action,sub,cls='')=>`<button class="tile ${cls}" ${action}>${label}<b>${value}</b>${sub||'<span>View</span>'}</button>`
    return `<div class="summary">
      <div class="headline"><h2><button data-act="history" title="View quarterly and yearly sales">Total sales ${icon('arrow-up-right',16)}</button></h2><div class="numbers"><strong>${whole}<span>.${cents}</span></strong>
        ${change(delta(actual,previous))}${report.compare?`<span class="shift">${actual<previous?'−':'+'}${money(Math.abs(actual-previous))}</span>`:''}</div>
        <small>${report.compare?`vs. ${money(previous,2)} &nbsp; ${quarter(d.quarters[latest-1])}`:`${quarter(d.quarter)} · ${d.rows.length} territories`}</small></div>
      <div class="highlights">${lead('Top sales',top[0],money(top[0].actual_sales),'') }${lead('Best attainment',best,pct(best.attainment_pct),'inverse')}</div>
      <div class="metrics">
      ${box('Territories',d.rows.length,'data-page="Analytics"',`<span>${regions.length} regions</span>`)}
      ${box('Quota',short(d.goal),'data-page="Allocation" title="National quota vs. prior default quota"',change(delta(d.goal,priorGoal)),'selected')}
      ${box('Attainment',pct(attainment),'data-act="bands"',`<span>${counts[0]}/${total} hit</span>`)}
      </div>
    </div>`
  }

  function shares(){
    const items=ranking.slice(0,3)
    if(ranking.length>3) items.push({region:'Other',sales:sum(ranking.slice(3),'sales')})
    return `<div class="share-row"><div class="shares">${items.map(({region,sales})=>`<button
      ${region==='Other'?'data-act="pick"':`data-pick="${esc(region)}"`} title="${esc(region)} sales" style="flex-grow:${sales/actual||1}">
      ${region==='Other'?'<span class="other">Q</span>':badge(region)}${money(sales)} <span>${pct(ratio(sales,actual),2)}</span></button>`).join('')}</div>
      <button class="details" data-page="Analytics">Details</button></div>`
  }
  function picker(id,items,value){
    return `<div class="picker">${esc(value)}${icon('list-filter',15)}<select id="${id}" aria-label="${id==='listBy'?'Rank regions by':'Bar chart metric'}">${items.map(v=>`<option ${v===value?'selected':''}>${v}</option>`).join('')}</select></div>`
  }
  const measure = (r,m)=>m==='Quota'?r.goal:m==='Attainment'?ratio(r.sales,r.goal):r.sales
  const display = (v,m)=>m==='Attainment'?pct(v):money(v)
  function regionList(){
    const rows=[...ranking].sort((a,b)=>(measure(b,report.list)-measure(a,report.list))*(report.descending?1:-1))
    return `<section class="block region-list"><div class="row">
      <button data-act="sort" aria-label="Reverse region ranking" title="Reverse region ranking">${icon('align-left',20)}${icon(report.descending?'chevron-down':'chevron-up',15)}</button>
      ${picker('listBy',['Sales','Quota'],report.list)}</div>
      <div class="list-items">${rows.slice(0,4).map(r=>`<button class="region-item" data-pick="${esc(r.region)}">
        <span class="sym sym${place(r.region)}">${rIcon(r.region)}</span><span>${esc(r.region)}</span>
        <b>${money(measure(r,report.list))}</b><small>${pct(ratio(measure(r,report.list),report.list==='Sales'?actual:d.goal),0)}</small></button>`).join('')}</div>
    </section>`
  }
  function regionBars(){
    const rows=ranking.slice(0,5)
    const metric=report.bars
    const max=Math.max(1,...rows.map(r=>measure(r,metric)))
    return `<section class="block region-bars"><div class="row">${icon('chart-no-axes-column',21)}
      ${picker('barsBy',['Attainment','Sales','Quota'],metric)}</div>
      <div class="columns">${rows.map(r=>`<button data-pick="${esc(r.region)}" title="${esc(r.region)} · ${display(measure(r,metric),metric)}"
      style="height:${Math.max(24,measure(r,metric)/max*100)}%">${rIcon(r.region)}<span>${metric==='Attainment'?pct(measure(r,metric),0):short(measure(r,metric))}</span></button>`).join('')}</div>
      <button class="bar-caption" data-act="pick"><small>${metric}</small>by region ${icon('chevron-down',15)}</button>
    </section>`
  }


  function mix(){
    const region=report.mixRegion||ranking[0].region
    const rows=top.filter(r=>r.region===region)
    const metrics={Sales:'actual_sales',Quota:'target'}
    if(diag.n_posterior_draws) metrics.Forecast='forecast_median'
    const key=metrics[report.metric]
    const values=rows.map(r=>r[key]||0)
    const peak=Math.max(1,...values)
    const sales=sum(rows,'actual_sales'), goal=sum(rows,'target')
    return `<section class="block mix">
      <div class="row"><div class="mix-name">${rIcon(region)}<div><small>Territories</small>
        <div class="picker">${esc(region)}${icon('chevron-down',14)}<select id="mixRegion" aria-label="Chart region">${regions.map(n=>`<option ${n===region?'selected':''}>${esc(n)}</option>`).join('')}</select></div></div></div>
      <div class="segmented">${Object.keys(metrics).map(k=>`<button data-metric="${k}" aria-pressed="${report.metric===k}">${k}</button>`).join('')}</div></div>
      <div class="mix-grid"><div class="red-summary"><span>${quarter(d.quarter)}</span><div>
        <small>Sales</small><b>${money(sales)}</b><small>Quota</small><b>${money(goal)}</b><small>Attainment</small><b>${pct(ratio(sales,goal))}</b></div></div>
        <div class="histogram">${[0,1,2,3].map(n=>`<span class="gridline" style="bottom:${n*30}%">${short(peak*n/3)}</span>`).join('')}
        ${rows.map((r,i)=>`<button data-id="${esc(r.territory_id)}" title="${esc(r.territory_id)} · ${money(values[i],2)}" style="height:${values[i]/peak*90}%">
          ${i%3===0?`<span>${short(values[i])}</span>`:''}<small>${esc(r.territory_id)}</small></button>`).join('')}</div>
      </div></section>`
  }

  function trend(region){
    const points=history.map(row=>row[region]||0)
    const average=history.map(row=>regions.reduce((s,r)=>s+(row[r]||0),0)/regions.length)
    const low=Math.min(...points,...average), high=Math.max(...points,...average)
    const x=i=>i*500/(points.length-1)
    const y=v=>63-(v-low)/(high-low||1)*56
    const path=values=>values.map((v,i)=>`${x(i)},${y(v)}`).join(' ')
    const first=quarter(history[0].quarter_start)
    return `<div class="trend">
      <div class="row"><b>Sales trend</b><button data-region="${esc(region)}" title="Open territory analytics">View details ${icon('arrow-up-right',16)}</button></div>
      <div class="trend-key"><span>${first}</span><span>Regional average</span><span>${quarter(d.quarter)}</span></div>
      <div class="trend-plot">
        <svg viewBox="0 0 500 70" preserveAspectRatio="none" aria-label="${esc(region)} sales and mean sales per region">
          <polyline points="${path(average)}" stroke="var(--secondary)" stroke-dasharray="3 3" fill="none" vector-effect="non-scaling-stroke"/>
          <polyline points="${path(points)}" stroke="${accent}" stroke-width="1.75" fill="none" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>
        </svg>
        ${points.map((v,i)=>`<button data-quarter="${history[i].quarter_start}" style="left:${x(i)/5}%;top:${y(v)/.7}%" aria-label="${quarter(history[i].quarter_start)} sales ${money(v)}"><span>${quarter(history[i].quarter_start)} · ${money(v)}</span></button>`).join('')}
      </div>
      <div class="ribbon">${[.18,.54,.87].map((part,i)=>`<i style="left:${part*100}%">${icon(['trending-up','circle-check','target'][i],13)}</i>`).join('')}</div>
    </div>`
  }
  function insight(r,rows){
    const parts=fields.map((key,i)=>({
      name:['History','Potential','Growth','Capacity'][i],symbol:['history','target','trending-up','users'][i],
      amount:sum(rows,'share_'+key)*d.allocation.effective_weights[key]*d.goal
    })).sort((a,b)=>b.amount-a.amount)
    return `<div class="insight">
      <div class="tags">
        <button data-id="${esc(rows[0].territory_id)}">Top sales · ${esc(rows[0].territory_id)} ${icon('star',13)}</button>
        <button data-region="${esc(r.region)}">${rows.length} territories ${icon('users',14)}</button>
        <button data-focus="${esc(r.region)}">${rows.filter(item=>item.achieved).length} on target ${icon('target',14)}</button>
      </div>
      <div class="row split-title"><b>Quota breakdown</b><span title="Regional quota and share of the national plan"><span class="shift">${pct(ratio(r.goal,d.goal))} of plan</span><span class="shift">${money(r.goal)}</span></span></div>
      <div class="pieces">${parts.map((p,i)=>`<button class="piece p${i}" data-page="Allocation" title="Edit allocation · ${p.name} ≈ ${money(p.amount)}">
        <span>${icon(p.symbol,17)}${p.name}</span><strong>${pct(ratio(p.amount,r.goal))} <em>${money(p.amount)}</em></strong>
      </button>`).join('')}</div>${trend(r.region)}
    </div>`
  }
  function regional(){
    const rows=ranking.slice(report.start,report.start+3)
    return `<section class="regional ${report.compare?'':'no-compare'}">
      <div class="region-grid labels"><span>Region</span><span>Sales</span><span>Hit / Total</span><span>Attained</span><span>vs. prior</span><span></span></div>
      ${rows.map(r=>{
        const group=top.filter(row=>row.region===r.region)
        const expanded=report.expanded===r.region
        const diff=delta(r.sales,sum(group,'lag_1_sales'))
        return `<div class="regional-row ${expanded?'expanded':''}">
          <button class="region-grid summaryline" data-expand="${esc(r.region)}" aria-expanded="${expanded}">
            <span>${badge(r.region)}${esc(r.region)}</span><span>${money(r.sales)}</span>
            <span><i>${group.filter(row=>row.achieved).length}</i><i>${group.length}</i></span>
            <span>${pct(ratio(r.sales,r.goal))}</span><span>${report.compare?pct(diff):'—'}</span>
            <span>${icon(expanded?'chevron-up':'chevron-down',15)}</span>
          </button>${expanded?insight(r,group):''}</div>`
      }).join('')}
      ${ranking.length>3?`<button class="more" data-act="more">${report.start?'Previous':'More'} regions ${icon(report.start?'chevron-left':'chevron-right',15)}</button>`:''}
    </section>`
  }

  function dashboard(){
    return `<div class="report">${headline()}${shares()}<div class="report-grid">
      <div class="widgets">${regionList()}${regionBars()}${mix()}</div>${regional()}</div></div>`
  }
  function showRegion(name){
    if(ui.page!=='Dashboard') return go('Analytics',{region:name})
    report.start=Math.floor(ranking.findIndex(r=>r.region===name)/3)*3
    report.expanded=name
    report.mixRegion=name
    $('.report').outerHTML=dashboard()
    $('.expanded')?.scrollIntoView({block:'nearest',behavior:'smooth'})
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
    const columns = bars.map(([key,vals],index)=>`<button class="bar" aria-label="${key} · ${vals.map((v,i)=>groups[i][0]+' '+money(v)).join(', ')}">
      <span class="stack" style="animation-delay:${index*42}ms">${vals.map((v,i)=>`<i style="height:${v/step*25}%;background:${colors[i]}"></i>`).join('')}</span>
      <span class="xlabel">${key.replace(' 20'," ’")}</span>
      <span class="tooltip"><b>${key}</b>${vals.map((v,i)=>`<span class="row">${legend(groups[i][0],colors[i])}${money(v)}</span>`).join('')}</span></button>`).join('')
    const info = groups.map(([name,keys])=>name+' includes '+keys.join(', ')).join('. ')
    return section('Sales overview',`<div class="chartinfo"><div><small>${quarter(d.quarter)}</small><b>${short(actual)}</b></div><div><small>Prior quarter</small><b>${short(previous)}</b></div>
      <div class="key" title="${esc(info)}">${groups.map(([n],i)=>legend(n,colors[i])).join('')}</div></div>
      <div class="plot">${ticks}<div class="bars">${columns}</div></div>`,
      selected('period',['Quarterly','Yearly'],ui.period,'calendar-days'),'sales')
  }
  function leaderboard(){
    const list=ranking.slice(ui.rank,ui.rank+3)
    return section('Sales by region',list.map((r,i)=>`<button data-region="${esc(r.region)}" class="rank"><span class="mini c${i}">${icon(['compass','map-pin','map'][i],16)}</span>
      <span class="grow"><span class="row"><b>${esc(r.region)}</b>${pct(actual?r.sales/actual*100:null,2)}</span>
      <span class="track"><i style="width:${actual?r.sales/actual*100:0}%"></i></span></span></button>`).join(''),
      `<div class="pager">${button("rankprev","chevron-left","Previous regions","plain")}${1+ui.rank/3} of ${Math.ceil(ranking.length/3)}${button("ranknext","chevron-right","Next regions","plain")}</div>`,'leader')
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
  function listContent(){
    const data=filtered()
    const cols = ui.page==='Forecasts' ? [...identity,['Quota','target',dollars],['Median','forecast_median',dollars],
          ['80% interval','pi80_low',(v,r)=>v==null?'—':money(v)+' – '+money(r.pi80_high)],
          ['95% interval','pi95_low',(v,r)=>v==null?'—':money(v)+' – '+money(r.pi95_high)],
          ['Chance of hitting quota','prob_achieve',v=>v==null?'—':pct(v*100)]]
        : ui.page==='Allocation' ? [...identity,['Prior sales','lag_1_sales',dollars],['Benchmark','benchmark_target_rescaled',dollars],['Share','combined_share',v=>pct(v*100,2)],['Quota','target',v=>money(v,2)]]
        : [...baseCols,['Growth needed','required_growth_pct',percent]]
    const limit=10
    return table(data.slice(ui.start,ui.start+limit),cols,true)+
      `<div class="row foot"><small>${data.length?ui.start+1:0}–${Math.min(data.length,ui.start+limit)} of ${data.length} territories</small>
      <div class="pager"><button data-act="prev" aria-label="Previous results" ${!ui.start?'disabled':''}>${icon('chevron-left')}</button>
      <button data-act="next" aria-label="Next results" ${ui.start+limit>=data.length?'disabled':''}>${icon('chevron-right')}</button></div></div>`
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


  function territories(){
    const search=`<div class="searchbox compact">${icon('search',16)}<input type="search" id="find" aria-label="Search territories" placeholder="Search" value="${esc(ui.query)}"></div>`
    const tabs=`<div class="tabs">${['All',...names,...(alerts.length?['Flagged']:[])].map(n=>`<button data-tab="${n}" class="${ui.status===n?'chosen':''}">${n}</button>`).join('')}</div>`
    const filters=`<div class="filters">
      <div><small>Region</small>${selected('region',['All regions',...regions],ui.region)}</div>
      <div><small>Sort by</small>${selected('order',['Attainment','Sales','Quota',...(diag.n_posterior_draws?['Probability']:[])],ui.order)}</div>
      <button data-act="reset" class="outline">Reset</button></div>`
    return filters+(['Forecasts','Allocation'].includes(ui.page)?'<div id="compare">'+comparison()+'</div>':'')+section(ui.page==='Forecasts'?'Territory forecasts':'Territory performance',
      tabs+`<div id="list">${listContent()}</div>`,search,'full')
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
      section('Quarterly sales',`<div class="amount"><small>Actual sales</small><strong>${money(actual)}</strong><small>Target ${money(d.goal)}</small></div>`,button('history','arrow-up-right','View sales history','plain')),
      section('Attainment',`<div class="gauge"><div><svg viewBox="0 0 192 105">${parts}</svg><b>${total}<small>Territories</small></b></div>
      <div>${names.map((n,i)=>`<span>${legend(n,colors[i])} <b>${counts[i]}</b></span>`).join('')}</div></div>`,icon('users',22)),
      leaderboard())+territories()
  }

  const fields = ['historical_sales','market_potential','growth_opportunity','capacity']
  const fullApp = '<a href="https://quotaplan-sdr-ss.streamlit.app/" target="_blank" rel="noopener">Open the full Streamlit app ↗</a>'
  function allocation(){
    const form=`<form id="allocate"><div class="halves">
      <label>National quota (USD)<input type="number" min="0.01" step="0.01" id="goal" value="${d.goal}" required></label>
      <div>Weight preset${selected('preset',[...Object.keys(d.presets),custom].map(k=>[k,k==='proposed_default'?'Proposed default':label(k)]),preset)}</div></div>
      <div class="weights">${fields.map(k=>`<label><span class="row">${label(k)}<output>${+(d.weights[k]*100).toFixed(2)}%</output></span>
      <input type="range" min="0" max="100" step=".5" id="${k}" value="${d.weights[k]*100}"></label>`).join('')}</div>
      <div class="row wrap"><span id="sum">Total weight · 100%</span><div class="actions">
      <button type="button" class="outline" data-act="defaults">Reset</button><button class="primary" id="apply">Apply plan</button></div></div></form>`
    const savedForm = d.staticDemo && `<div class="row wrap"><b>Weight preset</b>
      ${selected('scenario',Object.keys(d.presets).map(k=>[k,label(k).replaceAll('_',' ')]),preset)}</div>
      <div class="weights">${fields.map(k=>`<div class="row">${label(k)}<b>${pct(d.weights[k]*100,1)}</b></div>`).join('')}</div>
      ${note('Compare five saved plans at the same national quota. For custom amounts and weights, use Streamlit.')} ${fullApp}`
    return section('Allocation simulator',savedForm||form,icon('sliders-horizontal',21))+
      kpis(metric('National quota',money(d.goal,2),'Current plan','target'),metric('Allocated',money(d.allocation.post_round_total,2),d.allocation.reconciled?'Reconciled to the cent':'Check totals','circle-check'),
      metric('Eligible territories',d.allocation.eligible_territories,'Across '+regions.length+' regions','map-pin'))+territories()
  }

  const scenario={scope:'National',shift:'0',chance:'60',event:'Demand change'}
  let simulation
  function calibration(){
    const bins=d.calibration||[]
    const count=sum(bins,'count')
    if(!count) return section('Forecast calibration',note('No earlier saved quarters. Choose a later quarter to evaluate forecast reliability.'))
    const groups=bins.map((b,i)=>({band:i*20+'–'+(i+1)*20+'%',count:b.count,
      expected:b.count?100*b.predicted/b.count:null,observed:b.count?100*b.hits/b.count:null,
      gap:b.count?100*(b.hits-b.predicted)/b.count:null}))
    return section('Forecast calibration',note('Earlier quarters only · default plan · '+fmt(count)+' territory observations. A well-calibrated 60% forecast should hit about 6 times in 10. Small groups are noisy.')+
      table(groups,[['Chance','band'],['Cases','count'],['Predicted','expected',percent],['Hit rate','observed',percent],['Gap (pp)','gap',v=>fmt(v,1)]])+
      note('Brier score '+fmt(sum(bins,'squared')/count,3)+' · mean squared probability error, lower is better. Historical scores stay fixed when you change a scenario.'))
  }
  function riskLab(){
    if(!d.joint){
      if(d.staticDemo && !d.loadFailed){
        if(!d.pending){
          d.pending=true
          fetch('reports/'+d.quarter+'-joint.json').then(res=>{
            if(!res.ok) throw Error()
            return res.json()
          }).then(data=>{d.joint=data}).catch(()=>{d.loadFailed=true}).finally(()=>{
            if(root.activeReport===d && ui.page==='Risk lab') render()
          })
        }
        return section('Monte Carlo simulation',note('Loading joint forecasts…'))
      }
      return section('Risk lab',note(d.loadFailed?'Forecasts could not load. Refresh to try again.':'Select a saved synthetic quarter to explore the simulation.'))
    }
    simulation=riskModel(d.joint,d.rows,d.goal,scenario)
    const s=simulation
    const control=(key,title,opts)=>`<div><small>${title}</small>${selected('risk-'+key,opts,scenario[key],'',title)}</div>`
    const levels=([-30,-20,-15,-10,-5,0,5,10,15,20,30]).filter(x=>scenario.event==='Demand change'||x<=0)
    const options=control('event','Market shock',['Demand change','Competitor entry','Capacity loss'])+
      control('scope','Affected market',['National',...regions])+
      control('shift','Sales impact',levels.map(x=>[String(x),pct(x,0)]))+
      control('chance','Desired hit chance',[25,35,40,50,60,70,75,80,90].map(x=>[String(x),pct(x,0)]))
    const labels=['<80','80–90','90–95','95–100','100–105','105–110','110–120','≥120']
    const bars=s.bins.map((v,i)=>`<div><span>${labels[i]}%</span><i><b style="width:${100*v/Math.max(...s.bins)}%;background:var(--${i<4?'neutral':'accent'})"></b></i><strong>${pct(100*v/s.n)}</strong></div>`).join('')
    const gap=d.goal-s.anchor
    const spread=key=>{const values=s.fairness.map(g=>g[key]);return Math.max(...values)-Math.min(...values)}
    return section('Market shock simulation',`<div class="riskControls">${options}</div>`+
      note('The selected impact scales simulated sales in the affected market. It is an assumption, not an estimated causal effect. The active allocation stays unchanged.'),
      '<button class="outline" data-act="riskReset">Reset</button>')+
      kpis(metric('National hit chance',pct(s.chance),'Before shock · '+pct(s.base),'target'),
        metric('Median sales',short(s.interval[1]),'80% range · '+short(s.interval[0])+' – '+short(s.interval[2]),'chart-line'),
        metric('Regional gap',fmt(spread('proposed'),1)+' pp','Active quotas · '+fmt(spread('current'),1)+' pp','scale'))+
      '<div class="halves">'+section('Monte Carlo simulation','<div class="riskBars">'+bars+'</div>'+
        note('Sales as a share of the national goal across '+fmt(s.n)+' joint draws. Pink bars reach plan. Zero observed hits cannot rule out rare events.'))+
      section('Probability-based targets',`<div class="riskSummary">
        <div class="row"><span>At ${scenario.chance}% hit chance</span><b>${money(s.anchor,2)}</b></div>
        <div class="row"><span>National goal</span><b>${money(d.goal,2)}</b></div>
        <div class="row"><span>Budget adjustment</span><b>${money(gap,2)}</b></div>
        <div class="row"><span>Mean revised hit chance</span><b>${pct(s.mean)}</b></div></div>`+
        note(gap>0?'The goal exceeds the combined probability targets. Raising quotas reduces the chance of achieving them.':'The goal fits within the probability targets. Lower quotas can improve hit chances.')+
        note('The optimizer stays closest to the requested targets after accounting for uncertainty. Wider forecast ranges absorb more of the adjustment.'))+'</div>'+
      section('Bayesian fairness',note('Average territory hit chances under the selected shock. Downside risk is the chance that a region’s hit rate trails all other territories combined by more than 10 percentage points. This is a review signal, not proof of bias.')+
        table(s.fairness,[['Region','region'],['Territories','count'],['Active','current',percent],['Revised','proposed',percent],['Revised gap (pp)','gap',v=>fmt(v,1)],['Downside risk','risk',percent]]))+
      calibration()+
      section('Territory recommendations',note('Select a territory to see how its quota was calculated. Chances use the same 2,000 draws throughout this page and may differ slightly from the full 8,000-draw forecast.')+
        table(s.results,[...identity,['Active','target',dollars],['Before shock','base_pct',percent],['After shock','current_pct',percent],['Suggested','recommended',dollars],['Revised chance','proposed_pct',percent]],true),
        button('export','download','Download recommendations'))
  }
  function explainRisk(id){
    const r=simulation.results.find(v=>v.territory_id===id)
    const row=d.rows.find(v=>v.territory_id===id)
    const parts=Object.entries(d.weights).map(([k,w])=>[label(k),d.goal*w*row['share_'+k]]).sort((a,b)=>b[1]-a[1])
    const line=(name,v)=>`<div class="row detail"><span>${esc(name)}</span><b>${money(v,2)}</b></div>`
    dialog(id+' · '+r.region,note('Active quota · '+money(r.target,2)+'. '+parts[0][0]+' contributes the most. Approximate contributions from the allocation weights:')+
      parts.map(([k,v])=>line(k,v)).join('')+
      note(scenario.event+' · '+pct(r.shift_pct,0)+' sales impact here. At the active quota, the hit chance moves from '+pct(r.base_pct)+' to '+pct(r.current_pct)+'.')+
      line('Sales threshold for '+scenario.chance+'% hit chance',r.anchor)+line('National budget adjustment',r.adjustment)+
      line('Recommended quota',r.recommended)+note('The recommendation is '+money(Math.abs(r.target-r.recommended),2)+(r.recommended>r.target?' above ':r.recommended<r.target?' below ':' away from ')+'the active quota. Estimated hit chance · '+pct(r.proposed_pct)+'.'))
  }
  function forecasts(){
    if(d.demoMode && !diag.n_posterior_draws) return section('Bayesian forecast',note('There is no saved forecast for this quarter.'))+territories()
    if(!diag.n_posterior_draws) return section('Bayesian forecast',note(esc(diag.reason||'No saved forecast for '+quarter(d.quarter)+'. Run the model to calculate intervals and quota probabilities. This can take several minutes.'))+
      '<button class="primary" data-act="fit">Run forecast</button>')+territories()
    return kpis(metric('Posterior draws',fmt(diag.n_posterior_draws),(diag.bundled_demo?'Saved demo':diag.mode)+' · '+diag.chains+' chains · '+diag.n_train_rows+' rows','chart-line'),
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
      section('Data source',(d.demoMode ? note('The public demo uses synthetic data and saved Bayesian forecasts for each quarter.') : `<div class="row wrap">${selected('source',[['auto','Automatic'],['synthetic','Standalone synthetic'],['sfe_v1','Project 1 · sfe_v1']],d.mode)}
      <button class="primary" data-act="source">Load source</button></div>`+
      note('This simulation uses pseudonymous territories and synthetic sales. Automatic mode uses the Project 1 export when available. Changing source resets the plan.'))+
      `<details><summary>Source manifest</summary><pre>${esc(JSON.stringify(d.manifest,null,2))}</pre></details>`)+
      (d.staticDemo?section('Validate a file',note('CSV and Excel validation is available in Streamlit.')+fullApp):section('Validate a file',note('Preview a CSV or Excel file with territory, quarter and sales columns. Validation leaves your plan unchanged.')+
      `<form id="upload" class="row wrap"><input id="file" aria-label="Territory file" type="file" accept=".csv,.xlsx" required><button class="primary">${icon('upload',16)}Validate file</button></form>`+
      (preview?note(esc(preview.name)+' · '+preview.summary.accepted_rows+' accepted · '+preview.summary.rejected_rows+' rejected')+
      `<details><summary>Column mapping</summary><pre>${esc(JSON.stringify(preview.mapping,null,2))}</pre></details>`+
      (preview.rejected.length?'<button class="outline" data-act="rejects">Download rejected rows</button>'+table(preview.rejected.slice(0,10)):''):'')))
      +section('Sales reconciliation',table(d.coverage,[['Quarter','quarter_start',quarter],['Rows','rows'],['Territories','territories'],['Sales','sales',dollars],['Assigned targets','assigned',dollars]]))
  }

  const questions=d.questions||['Which territories have the hardest targets?', 'Which regions miss targets?', 'How is previous sales volume associated with attainment?', 'What changes if market potential gets 40% weight?', 'Which targets warrant review?']
  function assistant(){
    const a=d.answer
    return section('Planning assistant',note(d.staticDemo?'Choose a question to explore this plan.':'Choose a question or ask about the active plan. Answers use the project’s calculation rules.')+
      `<div class="questions">${questions.map((q,i)=>`<button class="outline" data-question="${i}">${esc(q)}</button>`).join('')}</div>`+
      (d.staticDemo?fullApp:`<form class="actions" id="ask"><input id="question" aria-label="Question" placeholder="Ask about quotas or attainment" required><button class="primary">${icon('send',17)}Ask</button></form>`),icon('sparkles',22))+
      (a?section(esc(a.question),note(esc(a.answer.replace(/[\x60*]/g,'').replaceAll('_',' ')))+(['hardest_targets','review_flags'].includes(a.intent)?caveat:'')+(a.evidence?.length?table(a.evidence):'')):'')
  }
  function settings(){
    return section('Appearance',`<div class="row">Theme ${selected('theme',['Light','Dark'],ui.dark?'Dark':'Light')}</div>`)+
      section('Sales Planning',note(source+' · '+d.rows.length+' territories · USD')+
      '<div class="actions"><button class="outline" data-page="Data quality">Manage data</button><button class="primary" data-page="Allocation">Edit plan</button></div>')
  }


  const views={Dashboard:dashboard, Analytics:analytics, Allocation:allocation, Forecasts:forecasts, 'Risk lab':riskLab, Fairness:fairness, Backtesting:backtesting, 'Data quality':dataQuality, Assistant:assistant, Settings:settings}
  function render(){
    if(recent.includes(ui.page)) recent.splice(recent.indexOf(ui.page),1)
    recent.unshift(ui.page)
    remember('quota-recent',recent)
    root.className=ui.dark?'dark':''
    root.innerHTML=`<div class="shell">${sidebar()}<main>${header()}<div class="body" data-view="${ui.page}">${toolbar()}${views[ui.page]()}</div></main></div>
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
    if($('#compare')) $('#compare').innerHTML=comparison()
    $('#list').innerHTML=listContent()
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
    $('[data-act="theme"]').outerHTML=themeButton()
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
    if(input.id==='search') search(input)
    if(fields.includes(input.id)){$('#preset').value=custom; setWeights()}
  }
  root.onchange=e=>{
    const {id,value}=e.target
    if(id.startsWith('risk-')){
      const key=id.slice(5)
      scenario[key]=value
      if(key==='event') scenario.shift={'Demand change':'0','Competitor entry':'-10','Capacity loss':'-15'}[value]
      render()
      return
    }
    if(id==='scenario') submit('scenario',{preset:value})
    if(id==='quarter') submit('quarter',{quarter:value})
    if(id==='period'){
      ui.period=value
      $('.sales').outerHTML=chart()
    }
    if(id==='listBy'){report.list=value;$('.region-list').outerHTML=regionList()}
    if(id==='barsBy'){report.bars=value;$('.region-bars').outerHTML=regionBars()}
    if(id==='mixRegion'){report.mixRegion=value;$('.mix').outerHTML=mix()}
    if(['region','order'].includes(id)){ui[id]=value;ui.start=0;refreshTable()}
    if(id==='theme') theme()
    if(id==='preset') setWeights(d.presets[value])
  }
  root.onkeydown=e=>{
    if(e.key==='Escape'){$('#results').hidden=true;root.classList.remove('open')}
    if(e.key==='Enter'&&e.target.id==='search') e.target.nextElementSibling.querySelector('button')?.click()
  }
  root.onclick=e=>{
    const b=e.target.closest('button,tr[data-id]')
    if(e.target.id!=='search') $('#results').hidden=true
    if(e.target.id==='search') search(e.target)
    if(!b) return
    const {act,page,tab,band:idx,region,id,question}=b.dataset
    if(b.dataset.pick){
      $('dialog').close()
      return showRegion(b.dataset.pick)
    }
    if(b.dataset.expand){
      report.expanded=report.expanded===b.dataset.expand?null:b.dataset.expand
      $('.regional').outerHTML=regional()
      return
    }
    if(b.dataset.metric){
      report.metric=b.dataset.metric
      $('.mix').outerHTML=mix()
      return
    }
    if(b.dataset.focus) return go('Analytics',{region:b.dataset.focus,status:names[0]})
    if(b.dataset.quarter){
      if(b.dataset.quarter===d.quarters[0]) return toast('The first quarter has no prior sales for setting a quota.')
      if(b.dataset.quarter!==d.quarter) submit('quarter',{quarter:b.dataset.quarter})
      return
    }
    if(page) return go(page)
    if(act==='riskReset'){
      Object.assign(scenario,{scope:'National',shift:'0',chance:'60',event:'Demand change'})
      return render()
    }
    if(id && ui.page==='Risk lab' && b.closest('tbody')) return explainRisk(id)
    if(id) return detail(id)
    if(region) return go('Analytics',{region})
    if(idx) return go('Analytics',{status:names[idx]})
    if(tab){ui.status=tab;ui.start=0;return refreshTable()}
    if(question) return ask(questions[question])
    switch(act){
      case 'compare':
        report.compare=!report.compare
        b.setAttribute('aria-checked',report.compare)
        $('.report').outerHTML=dashboard()
        break
      case 'sort':
        report.descending=!report.descending
        $('.region-list').outerHTML=regionList()
        break
      case 'more':
        report.start=report.start+3>=ranking.length?0:report.start+3
        report.expanded=ranking[report.start].region
        $('.regional').outerHTML=regional()
        break
      case 'pick':
        dialog('Choose a region',`<div class="results">${ranking.map(r=>`<button data-pick="${esc(r.region)}">${badge(r.region)}${esc(r.region)} <small>${money(r.sales)}</small></button>`).join('')}</div>`)
        break
      case 'workspace':
        dialog('QuotaPlan',note(source+' · '+d.rows.length+' territories')+`<div class="results">
        <button data-page="Settings">${icon('settings')}Settings</button>
        <button data-page="Data quality">${icon('database')}Manage data</button>
        <button data-act="help">${icon('circle-help')}Planning guide</button></div>`)
        break
      case 'star':
        if(favorites.includes(ui.page)) favorites.splice(favorites.indexOf(ui.page),1)
        else favorites.unshift(ui.page)
        remember('quota-starred',favorites)
        b.outerHTML=starButton()
        toast(favorites.includes(ui.page)?'Page starred':'Removed from starred')
        break
      case 'starred': case 'recent':{
        const list=act==='starred'?favorites:recent
        dialog(label(act),list.length?`<div class="results">${list.map(p=>`<button data-page="${p}">${icon(nav[p])}${p}</button>`).join('')}</div>`:note('Use the star at the top of a page to save it here.'))
        break
      }

      case 'menu':root.classList.toggle('open');break
      case 'theme':theme();break
      case 'close':$('dialog').close();break
      case 'alerts':
        dialog('Review alerts',caveat+note(diag.n_posterior_draws?alerts.length+' territories are outside the 25–85% probability range.':'Run a forecast to see alerts for this quarter.')+
        '<button class="primary" data-page="Forecasts">View forecasts</button>'+ (alerts.length?table(alerts,[...identity,['Probability','prob_achieve',v=>pct(v*100)]],true):''))
        break
      case 'history':
        dialog('Sales history',chart())
        break
      case 'bands':
        dialog('Territory performance',note('On target means sales reached at least 100% of quota. Near target covers 80% to under 100%. The remaining measured territories are below 80%.')+
          `<div class="results">${names.map((n,i)=>`<button data-band="${i}">${legend(n,colors[i])}<span class="grow"></span>${counts[i]} · ${pct(ratio(counts[i],total))} ${icon('chevron-right',15)}</button>`).join('')}</div>`)
        break
      case 'help':
        dialog('Planning guide',note('The default quota is 5% above prior-quarter sales. Allocation splits it by sales history, market potential, growth opportunity and capacity.')+
        note('Choose a region to see its quota breakdown. The dashed trend line shows average sales across regions. Compare shows changes since the previous quarter.')+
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
        if(ui.page==='Risk lab') return exportRows(simulation?.results.map(r=>({...r,scenario:scenario.event,scope:scenario.scope,national_goal:d.goal})),'recommendations')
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
