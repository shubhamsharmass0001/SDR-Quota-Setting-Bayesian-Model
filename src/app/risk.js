// All sales and allocations here are integer cents. Draw index is shared across territories.
function riskModel(sample, rows, goal, settings) {
  const bytes = Uint8Array.from(atob(sample.cents), c=>c.charCodeAt(0))
  const data = new DataView(bytes.buffer)
  const n = sample.n
  if (bytes.length !== rows.length*n*4 || sample.ids.length !== rows.length) throw Error('Invalid sample')
  const cents = x=>Math.round(100*x)
  const budget = cents(goal)
  const total = a=>a.reduce((s,x)=>s+x,0)
  const quantile = (a,p)=>a[Math.floor((a.length-1)*p)]
  const totals = new Float64Array(n), base = new Float64Array(n)
  const allHits = new Uint32Array(n)
  const regions = new Map()
  const items = rows.map(row=>{
    const offset = sample.ids.indexOf(row.territory_id)*n
    if(offset<0) throw Error('Unknown territory')
    const affected = settings.scope==='National' || settings.scope===row.region
    const shift = affected ? +settings.shift : 0
    const target = cents(row.target)
    let hits=0
    const draws = Array.from({length:n},(_,i)=>{
      const value=data.getUint32(4*(offset+i),true)
      base[i]+=value
      if(value>=target) hits++
      const sale=Math.round(value*(100+shift)/100)
      totals[i]+=sale
      return sale
    })
    const sorted=[...draws].sort((a,b)=>a-b)
    const anchor=sorted[Math.floor(n*(100-settings.chance)/100)]
    const spread=Math.max(1,quantile(sorted,.9)-quantile(sorted,.1))
    return {row,draws,target,shift,anchor,weight:spread**2,baseline:100*hits/n}
  })
  // Project requested quantiles onto the budget simplex. Minimize squared
  // deviations scaled by each forecast's central 80% width, with a zero lower bound.
  let free=items.slice()
  while(free.length){
    const lambda=(budget-total(free.map(t=>t.anchor)))/total(free.map(t=>t.weight))
    for(const t of free) t.amount=Math.max(0,t.anchor+lambda*t.weight)
    const next=free.filter(t=>t.amount>0)
    if(next.length===free.length) break
    free=next
  }
  for(const t of items) t.quota=Math.floor(t.amount)
  const remainder=budget-total(items.map(t=>t.quota))
  const fraction=t=>t.amount-t.quota
  for(const t of [...items].sort((a,b)=>fraction(b)-fraction(a)).slice(0,remainder)) t.quota++
  const results=items.map(({row,draws,target,shift,anchor,quota,baseline})=>{
    if(!regions.has(row.region)) regions.set(row.region,{count:0,current:0,hits:new Uint32Array(n)})
    const group=regions.get(row.region)
    group.count++
    let current=0, recommended=0
    draws.forEach((sale,i)=>{
      if(sale>=target) current++
      if(sale>=quota){recommended++;group.hits[i]++;allHits[i]++}
    })
    group.current+=100*current/n
    return {territory_id:row.territory_id,region:row.region,shift_pct:shift,requested_pct:+settings.chance,
      target:target/100,base_pct:baseline,current_pct:100*current/n,anchor:anchor/100,
      adjustment:(quota-anchor)/100,recommended:quota/100,proposed_pct:100*recommended/n}
  })
  const fairness=Array.from(regions,([region,g])=>{
    const others=rows.length-g.count
    const gaps=Array.from(g.hits,(hit,i)=>100*(hit/g.count-(allHits[i]-hit)/others))
    return {region,count:g.count,current:g.current/g.count,proposed:100*total(g.hits)/n/g.count,
      gap:others?total(gaps)/n:null,risk:others?100*gaps.filter(x=>x < -10).length/n:null}
  })
  const success=a=>100*a.filter(x=>x>=budget).length/n
  const sorted=totals.slice().sort()
  const breaks=[80,90,95,100,105,110,120]
  const bins=Array(breaks.length+1).fill(0)
  for(const x of totals){
    const j=breaks.findIndex(b=>x*100<budget*b)
    bins[j<0?breaks.length:j]++
  }
  return {results,fairness,bins,n,base:success(base),chance:success(totals),
    interval:[.1,.5,.9].map(p=>quantile(sorted,p)/100),
    anchor:total(items.map(t=>t.anchor))/100,mean:100*total(allHits)/n/rows.length}
}
