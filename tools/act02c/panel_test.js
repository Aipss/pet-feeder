const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict')
const html=fs.readFileSync("dist/act02c/DEMO-01-ACT02C.html","utf8")
const el={}
function element(){return {options:[],add(x){this.options.push(x);this.value??=x.value},append(x){this.value=x.textContent},replaceChildren(...rows){this.rows=rows}}}
const document={createElement:element,getElementById:id=>el[id]??=element()}
const Option=class {constructor(name,value){this.value=value}}
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{document,Option,clearInterval},{timeout:2000})
assert.equal(el.scenario.options.length,17)
assert.equal(el.cards.rows.find(r=>r.textContent==='结果').value,'COMPLETE')
el.scenario.value='AUTO jam'
el.scenario.onchange()
assert.equal(el.cards.rows.find(r=>r.textContent==='结果').value,'FAULT')
el.file.onchange({target:{files:[{text:async()=>JSON.stringify({last:{frame:"stop"},width_us:[1501],period_us:[20000]})}]}}).then(()=>{
assert.equal(el.cards.rows.find(r=>r.textContent==='实测 µs').value,'1501')
console.log("PASS DEMO-01 17 options, target, jam, bench log import")
})
const fake={url:"",click(){this.clicked=true}}
document.createElement=tag=>tag==="a"?fake:element()
const env={document,Option,clearInterval,Blob,URL:{createObjectURL(blob){fake.blob=blob;return "blob:sim"}},setTimeout(){}}
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],env,{timeout:2000})
el.export.onclick()
assert(fake.clicked)
fake.blob.text().then(text=>{assert(text.startsWith("mode,ms,source,"));assert(text.includes("\nSIM,"));console.log("PASS SIM CSV")})
