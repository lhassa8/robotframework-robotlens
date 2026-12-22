// node tests/html.cjs PATH_TO_ROBOTLENS   (requires jsdom 26)
const {JSDOM}=require('jsdom'),assert=require('node:assert/strict'),{execFileSync}=require('node:child_process');
const demo=require('node:path').resolve(__dirname,'../examples/output.xml');
const input='<robot schemaversion="5"><suite name="Suite">'+
 '<test id="s1-t1" name="Slow"><status elapsed="50" status="PASS">&lt;/script&gt;&lt;img&gt;</status></test>'.repeat(26)+
 '<status status="PASS"/></suite></robot>';
const fs=require("node:fs"), dir=fs.mkdtempSync(require("node:path").join(require("node:os").tmpdir(),"lens-"));
fs.writeFileSync(dir+"/extra.xml",input);
const html=execFileSync(process.argv[2],["html",demo,dir+"/extra.xml","--jobs","2"],{timeout:5000});
fs.unlinkSync(dir+"/extra.xml");fs.rmdirSync(dir);
const dom=new JSDOM(html.toString(),{runScripts:'dangerously'});
const d=dom.window.document, $=s=>d.querySelector(s), n=()=>d.querySelectorAll('article').length;
assert.equal(n(),25);
assert.equal($('.badge').textContent,'FAIL');
assert.match($('pre').textContent,/Expected <green>/);
$('#next').click();assert.equal(n(),4);
$('.SKIP').click();assert.equal(n(),1);
$('nav button').click();
$('#order').value='time';$('#order').onchange();
assert.equal($('.row b').textContent,'Slow');
assert.equal($('pre').textContent,'</script><img>');
assert.equal($('img'),null);
$('#file').value='0';$('#file').onchange();assert.equal(n(),3);
$('#query').value='second LINE';$('#query').oninput();assert.equal(n(),1);
$('.PASS').click();assert.equal(n(),0);assert.equal($('#notice').hidden,false);
console.log('Report interaction checks passed');
