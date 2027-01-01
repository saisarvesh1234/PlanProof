'use strict';
const $=id=>document.getElementById(id);
const labels={gaming:'Gaming headset',beauty:'Daily sunscreen',snack:'Protein snack'};
const products={gaming:/gaming|headset|esport/i,beauty:/sun.?screen|beauty|skincare/i,snack:/protein|snack|nutrition/i};
const inr=n=>'₹'+n.toLocaleString('en-IN');
const num=n=>Math.round(n).toLocaleString('en-US');
function add(id,label,fn){
  const b=document.createElement('button');
  b.type='button'; b.textContent=label; b.onclick=fn; $(id).append(b);
}
let data,key,campaign,people,plan,preview,target,approved;
fetch('forecasts.json').then(r=>r.json()).then(db=>{
  data=db; $('next').disabled=false; $('notice').textContent='';
}).catch(()=>{$('notice').textContent='Forecasts could not load. Refresh to retry.'});
$('reset').onclick=()=>location.reload();
function resetGoal(){
  $('limits').hidden=true; $('next').textContent='Continue →'; $('notice').textContent='';
}
$('goal').oninput=resetGoal;
for(const label of Object.values(labels)){
  add('examples',label,()=>{
    $('goal').value='We’re launching a '+label.toLowerCase()+' and have some budget.';
    resetGoal(); $('goal').focus();
  });
}
for(const n of [400000,600000,700000,1000000])add('amounts',inr(n),()=>{$('money').value=inr(n);});
const amountRE=/\d[\d,]*(?:\.\d+)?\s*(?:lakhs?|lacs?|million|[klm]\b)?/ig;
function parse(s){
  const v=s.toLowerCase().replace(/[₹,\s]/g,'');
  if(!/^\d+(\.\d+)?(lakhs?|lacs?|million|[klm])?$/.test(v))return 0;
  return parseFloat(v)*(/m/.test(v)?1e6:/l/.test(v)?1e5:/k/.test(v)?1000:1);
}
$('start').onsubmit=e=>{
  e.preventDefault();
  const goal=$('goal').value;
  key=Object.keys(products).find(k=>products[k].test(goal));
  if(!key){$('notice').textContent='Choose a headset, sunscreen or protein snack for this demo.';return;}
  campaign=data[key]; people=campaign.creators;
  if($('limits').hidden){
    let budget=0,views=1000000;
    for(const m of goal.matchAll(amountRE)){
      const before=goal.slice(0,m.index),after=goal.slice(m.index+m[0].length);
      if(/^\s*views/i.test(after)||/target(?:ing)?\s*(?:of\s*)?$/i.test(before))views=parse(m[0]);
      else if(/₹|budget|spend|rupees|inr/i.test(before.slice(-20))||/[lkm]/i.test(m[0]))budget=parse(m[0]);
    }
    $('money').value=budget?inr(budget):''; $('target').value=num(views);
    $('clarify').textContent=budget?'Does this match your brief?':'What is your spending limit?';
    $('filters').textContent='Only these filters apply here. Include '+campaign.topics.join(', ')+'. Avoid '+campaign.avoid.join(' and ')+'.';
    $('limits').hidden=false; $('next').textContent='Build my plan →'; $('notice').textContent='';
    $('money').focus();return;
  }
  target=parse($('target').value);
  if(!Number.isSafeInteger(target)||target<1){$('notice').textContent='Enter a positive whole number of views.';return;}
  try{plan=build(parse($('money').value),[]);render();}
  catch(err){$('notice').textContent=err.message;}
};
function cost([i,n]){return people[i].price*n;}
function spend(p){return p.orders.reduce((s,row)=>s+cost(row),0);}
function total(p){return p.mean??p.orders.reduce((s,[i,n])=>s+people[i].views*n,0);}
function largest(p){return p.swap?.[0]??p.orders.slice().sort((a,b)=>cost(b)-cost(a))[0][0];}
// Custom budgets rank marginal score per rupee. Reserve four distinct
// creators before repeats and keep previous exclusions across revisions.
function build(budget,exclude){
  if(!Number.isInteger(budget)||budget<200000||budget>1200000)
    throw Error('Choose a budget between ₹2 lakh and ₹12 lakh.');
  const saved=exclude.length?campaign.revisions[[budget,...exclude].join('-')]:campaign.plans[budget];
  if(saved)return {...saved,budget,exclude};
  const orders=[];
  let left=budget;
  while(left>0){
    let best=-1,value=0;
    people.forEach((c,i)=>{
      const n=orders.find(o=>o[0]===i)?.[1]||0;
      if(exclude.includes(i)||n>=3||(n&&orders.length<4)||c.price>left||
         (n+1)*c.price*100>35*budget)return;
      if(!n&&c.price>=300000&&orders.filter(([j])=>people[j].price>=300000).length>=2)return;
      const score=c.score*c.delivery[n]/c.price;
      if(score>value){value=score;best=i;}
    });
    if(best<0)break;
    const row=orders.find(o=>o[0]===best);
    if(row)row[1]++;else orders.push([best,1]);
    left-=people[best].price;
  }
  if(orders.length<4)throw Error('Could not fit four creators. Try another amount.');
  return {orders,budget,exclude};
}
function reasons(i,p){
  const c=people[i],cap=Math.floor(p.budget*35/100),n=p.orders.find(row=>row[0]===i)?.[1];
  const reason=n?`${n} post(s) use ${(100*c.price*n/p.budget).toFixed(1)}% of your budget (35% cap). `:
    p.exclude.includes(i)?'You excluded this creator. ':c.price>cap?
    `One post exceeds the ${inr(cap)} creator limit by ${inr(c.price-cap)}. `:
    'Outside the chosen mix. A single post fits the creator cap. ';
  return `${c.name} · ${inr(c.price)} per post. ${reason}${Math.round(c.fit*100)}% topic fit. Central forecast of ${num(c.views)} views per post. Review score ${c.risk.toFixed(2)}/1. `+
    (c.flag.length?'Flags include '+c.flag.join(' and ')+'. ':'')+
    (c.action==='discount'?'The planner cut the score by 20%. Check unusual activity before booking.':'');
}
function reply(msg){
  $('reply').textContent=msg; $('reply').scrollIntoView({block:'nearest'});
}
function respond(raw){
  const text=raw.trim().toLowerCase();
  preview=null; $('preview').hidden=true;
  const i=people.findIndex(c=>text.includes(c.name.toLowerCase()));
  if(/^why/.test(text))return reply(i<0?'Choose a creator from the list below.':reasons(i,plan));
  if(/^(replace|swap)\b/.test(text)&&/most expensive|largest/.test(text)){
    const out=largest(plan),exclude=[...plan.exclude,out];
    if(plan.swap)preview={...plan.swap[1],budget:plan.budget,exclude};
    else{
      const kept=plan.orders.filter(o=>o[0]!==out);
      const limit=spend(plan)-spend({orders:kept});
      let candidate,high=0;
      people.forEach((c,j)=>{
        if(exclude.includes(j)||kept.some(o=>o[0]===j))return;
        if(c.price>=300000&&kept.filter(([x])=>people[x].price>=300000).length>=2)return;
        for(let n=1;n<=3&&c.price*n<=limit;n++){
          const score=c.delivery.slice(0,n).reduce((s,v)=>s+c.score*v,0);
          if(score>high){high=score;candidate=[j,n];}
        }
      });
      if(!candidate)return reply('No replacement fits this booking. Your plan is unchanged.');
      preview={orders:[...kept,candidate],budget:plan.budget,exclude};
    }
    const added=preview.orders.find(([j])=>!plan.orders.some(o=>o[0]===j));
    $('preview').hidden=false;
    return reply(`Replace ${people[out].name} with ${people[added[0]].name} for ${inr(cost(added))}. New spend ${inr(spend(preview))}. `+
      reasons(added[0],preview)+(preview.mean?` Mean views change from ${num(plan.mean)} to ${num(preview.mean)}.`:''));
  }
  const amounts=text.match(amountRE);
  if(/budget|spend/.test(text)&&amounts?.length===1){
    const budget=parse(amounts[0]);
    if(/cut|lower|reduce/.test(text)&&budget>=plan.budget)return reply('Enter a lower budget to make a cut.');
    if(/\bby\b/.test(text))return reply('Please give the new total budget.');
    try{
      const previous=spend(plan);
      plan=build(budget,plan.exclude);
      render(`Budget changed to ${inr(budget)}. Spend moved from ${inr(previous)} to ${inr(spend(plan))}.`);
    }catch(err){reply(err.message);}
    return;
  }
  reply('Try a suggested request or select a creator below.');
}
function render(message=''){
  $('intro').hidden=true; $('studio').hidden=false; $('reset').hidden=false;
  const p=plan,rows=p.orders.slice().sort((a,b)=>cost(b)-cost(a));
  const posts=rows.reduce((s,o)=>s+o[1],0);
  const flagged=rows.filter(([i])=>people[i].action==='discount').map(([i])=>people[i].name);
  const range=p.mean?`Middle 80% of simulations · ${num(p.p10)} to ${num(p.p90)} views. `+
      (target===1000000?`${num(p.hits)} of 1,500 met the target.`:''):'Custom plan · Sum of central forecasts. No simulation for this mix.';
  $('studio').innerHTML=`<div class="kicker">${approved?'Approved · Demo record':'Review your plan'} / ${p.mean?'Saved simulation':'Browser estimate'}</div>
    <h1>${labels[key]}</h1>
    <p>${rows.length} creators · ${posts} posts · Avoid ${campaign.avoid.join(' and ')}${p.exclude.length?' · Excluded '+p.exclude.map(i=>people[i].name).join(', '):''}</p>
    ${message?'<aside role="status">'+message+'</aside>':''}
    <div class="metrics"><div>Planned spend<b>${inr(spend(p))}</b><small>${inr(p.budget)} limit</small></div>
    <div>Remaining<b>${inr(p.budget-spend(p))}</b><small>35% cap per creator</small></div>
    <div>${p.mean?'Mean views':'Summed views'}<b>${num(total(p))}</b><small>${num(target)} target</small></div></div>
    <p>${range}</p>
    ${total(p)<target?'<div class="warn">Your forecast falls short of the target.</div>':''}
    <div class="grid"><div class="panel"><h2>Creator allocation</h2><p>Open a row for the forecast and audit.</p>
    ${rows.map(([i,n])=>{
      const c=people[i];
      return `<details><summary><i>${c.name.split(' ').map(s=>s[0]).join('')}</i><div><strong>${c.name}</strong>
      <small>${c.topic} · ${Math.round(100*c.fit)}% fit</small></div><strong>${inr(c.price*n)} ⌄<small>${n} post${n===1?'':'s'}</small></strong></summary>
      <p>${reasons(i,p)}</p></details>`;
    }).join('')}</div>
    <div>${approved?`<div class="panel"><h2>Approved plan</h2><p>${approved}</p><div class="row" id="downloads"></div></div>`:
      `<form class="panel" id="edit"><h2>Ask or revise</h2><div class="row" id="actions"></div>
      <label for="command">Your request</label><input id="command" placeholder="Set budget to ₹5,50,000">
      <button class="primary">Apply or explain →</button><aside id="reply" role="status"></aside>
      <button type="button" class="primary" id="preview" hidden>Use this preview</button>
      <label>Check any creator<select id="who"><option value="">Choose a name…</option>${people.map((c,i)=>`<option value="${i}">${c.name}</option>`).join('')}</select></label></form>`}
    <div class="panel"><h2>Decision check</h2>
    ${flagged.length?`<div class="warn">Review ${flagged.join(', ')} before booking. The risk score flags activity for inspection. It is not a fraud probability.</div>`:''}
    <p>Approval records intent for this session only. No money moves and nobody is contacted.</p>
    ${approved?'':'<button class="primary" id="approve">Approve current plan</button>'}</div></div></div>
    <details><summary>How we calculate these plans ⌄</summary><p>Saved plans use the Python optimizer and 1,500 simulations with a 0.45 topic shock setting. Other budgets and swaps use a simpler browser search based on scores and available posts. Adjusting the view target changes the benchmark. The allocation maximizes the planning score independently of that target. All results are estimates.</p></details>`;
  window.scrollTo(0,0);
  if(approved){
    add('downloads','Print / save PDF',()=>window.print());
    add('downloads','Download record',()=>{
      const record={approved,campaign:labels[key],target,budget:p.budget,spend:spend(p),views:total(p),range,
        exclusions:p.exclude.map(i=>people[i].name),bookings:rows.map(([i,n])=>({name:people[i].name,posts:n,amount:n*people[i].price,audit:reasons(i,p)}))};
      const a=document.createElement('a');
      a.href=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:'application/json'}));
      a.download='PlanProof.json'; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),5000);
    });
    return;
  }
  const other=people.find((c,i)=>!rows.some(o=>o[0]===i));
  const cut=p.budget>600000?600000:p.budget-100000;
  const suggestions=['Replace most expensive creator'];
  if(other)suggestions.unshift('Why not '+other.name+'?');
  if(cut>=200000)suggestions.push('Cut budget to '+inr(cut));
  for(const label of suggestions)add('actions',label,()=>{$('command').value=label;respond(label);});
  $('edit').onsubmit=e=>{e.preventDefault();respond($('command').value);};
  $('who').onchange=e=>{if(e.target.value)respond('Why '+people[e.target.value].name);};
  $('preview').onclick=()=>{plan=preview;preview=null;render('Replacement applied. Your other bookings stayed the same.');};
  $('approve').onclick=()=>{
    if(preview&&!confirm('Approve the current allocation without the preview?'))return;
    approved=new Date().toISOString();render();
  };
}
