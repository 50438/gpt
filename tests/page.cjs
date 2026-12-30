const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path")
const html=fs.readFileSync(path.join(__dirname,"../start.html"),"utf8")
const tabs=[0,1,2].map(()=>({setAttribute(k,v){this[k]=v}})), msg={}, notice={}, copy={}
let output="",selected=false,tryCopy=true
const ctx={document:{querySelectorAll(){return tabs},getElementById(id){return {msg,notice,copy}[id]},createRange(){return {selectNodeContents(t){selected=t===msg}}},execCommand(){return false}},navigator:{clipboard:{writeText:async t=>{if(!tryCopy)throw Error();output=t}}},getSelection(){return{removeAllRanges(){},addRange(){}}}}
vm.runInNewContext(html.match(/<script>([\s\S]+?)<\/script>/)[1],ctx)
;(async()=>{
for(let i=0;i<3;i++){
 tabs[i].onclick()
 await copy.onclick()
 assert.equal(output,msg.textContent)
 assert.ok(output.includes("install.zip")&&output.includes("auth")&&output.includes("先充值"))
 assert.equal(tabs.filter(t=>t['aria-pressed']==='true').length,1)
 assert.equal(output.includes("--agent"),i>0)
}
tryCopy=false
await copy.onclick()
assert.ok(selected&&notice.textContent.includes("手动"))
for (const m of html.matchAll(/href="https:\/\/aikun666.com([^"]+)"/g))assert.ok(m[1].includes("?from=skill"))
console.log("OK 3 tabs + manual copy + attribution")
})().catch(e=>{console.error(e);process.exitCode=1})
