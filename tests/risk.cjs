// Run with node tests/risk.cjs from the repo root. No npm dependencies.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const zlib = require('node:zlib')
const {riskModel} = vm.runInNewContext(fs.readFileSync('src/app/risk.js','utf8')+';({riskModel})',{atob})
const {reports} = JSON.parse(zlib.gunzipSync(fs.readFileSync('src/app/demo/reports.json.gz')))
for (const report of Object.values(reports)){
  const sample=JSON.parse(fs.readFileSync('src/app/demo/joint/'+report.diagnostics.input_key+'.json'))
  const scope=report.rows[0].region
  for (const chance of [25,60,90]){
    for (const goal of [report.goal,1,report.goal*2]){
      const s=riskModel(sample,report.rows,goal,{scope,shift:-20,chance})
      assert.equal(s.results.reduce((a,r)=>a+Math.round(r.recommended*100),0),Math.round(goal*100))
      assert.equal(s.bins.reduce((a,b)=>a+b),2000)
      assert(s.chance<=s.base)
      for (const r of s.results){
        assert(r.recommended>=0)
        assert(r.current_pct<=r.base_pct)
        if (r.region!==scope) assert.equal(r.current_pct,r.base_pct)
        if (r.recommended<=r.anchor) assert(r.proposed_pct>=chance)
      }
    }
  }
}
console.log('Passed 135 scenarios across all 15 quarters')
