// DOM-independent smoke test of embedded report data and both UI handlers.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const html = fs.readFileSync('logs/actuator01/SIM-report.html', 'utf8');
const elements = {};
const getElementById = id => elements[id] ??= {
    options: [], add(k) { this.options.push(k); this.value ??= k.value; }
};
const ui = {document:{getElementById}, Option:class {
    constructor(label,value) {this.label=label; this.value=value;}
}};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],ui,{timeout:3000});
const {cases,bar,r,metrics,plot,steps} = elements;
assert.equal(cases.options.length,14);
assert.equal(r.textContent, 'COMPLETE · TARGET');
assert.match(metrics.innerHTML,/19.34 g/);
for (const {value} of cases.options) {
    cases.value=value;
    cases.onchange();
    assert.match(plot.innerHTML,/polyline/);
    assert.doesNotMatch(plot.innerHTML,/NaN|Infinity/);
    assert.ok(steps.innerHTML.includes('tr id'));
    bar.value=0;
    bar.oninput();
    assert.ok(elements.info.textContent.includes('AUTO'));
}
console.log('PASS embedded JS, 14 cases, seek, chart coordinates, final metrics (mock DOM)');
