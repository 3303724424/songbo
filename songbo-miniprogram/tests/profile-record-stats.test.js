const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

let definition;
const storage={songbo_saved_records:[
  {at:new Date(2026,11,9,12).getTime(),durationSeconds:180,feedback:'更放松一些'},
  {at:new Date(2026,11,2,12).getTime(),durationMinutes:10,feedback:'没有明显变化'}
]};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../pages/profile/profile.js'),'utf8'),{
  Page:p=>{definition=p},getApp:()=>({globalData:{devices:{heartRate:false}}}),require:()=>({}),
  wx:{getStorageSync:key=>storage[key]||[]}
});
const page={...definition,data:{...definition.data},setData(v){Object.assign(this.data,v)}};
page.refresh();
assert.equal(page.data.experienceItems[0].value,'1');
assert.equal(page.data.experienceItems[1].value,'10 分钟');
assert.equal(page.data.experienceItems[2].value,'更放松一些');
assert.equal(page.data.experienceItems[3].value,'2');
console.log('PASS: profile statistics use the same saved record collection');
