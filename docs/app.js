'use strict';
const $=id=>document.getElementById(id);
const labels={gaming:'Gaming headset',beauty:'Daily sunscreen',snack:'Protein snack'};
const inr=n=>'₹'+n.toLocaleString('en-IN');
const num=n=>Math.round(n).toLocaleString('en-US');
function add(id,label,fn){
  const b=document.createElement('button');
  b.type='button'; b.textContent=label; b.onclick=fn; $(id).append(b);
}
let build, data,key,campaign,people,plan,preview,target,approved;
Promise.all(['forecasts.json?v=2','catalog.json?v=1'].map(path=>fetch(path).then(r=>r.json()))).then(([db,index])=>{
  data=db; catalog=index; $('next').disabled=false; $('notice').textContent='';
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
function spokenAmounts(text){
  const units=['one','two','three','four','five','six','seven','eight','nine','ten','eleven','twelve'];
  return text.replace(/\b([a-z]+)(?: and a half)?(?=\s+(?:lakhs?|lacs?|million)\b)/ig,(match,word)=>{
    const value=units.indexOf(word.toLowerCase())+1;
    return value?String(value+(match.includes(' ')?0.5:0)):match;
  });
}
function parse(s){
  const v=spokenAmounts(s).toLowerCase().replace(/[₹,\s]/g,'');
  if(!/^\d+(\.\d+)?(lakhs?|lacs?|million|[klm])?$/.test(v))return 0;
  return parseFloat(v)*(/m/.test(v)?1e6:/l/.test(v)?1e5:/k/.test(v)?1000:1);
}
$('start').onsubmit=async e=>{
  e.preventDefault();
  if ($('next').disabled) return;
  const goal=spokenAmounts($('goal').value)
    .replace(/\b(?:aged?|ages)\s+\d{1,2}(?:\s*(?:-|–|to)\s*\d{1,2})?\b/ig,'audience')
    .replace(/\b(?:iphone|spf|ps|pixel)\s*\d+\b/ig,m=>m.replace(/\d+/g,''))
    .replace(/(\d)\.(?=[a-z])/ig,'$1. ');
  if($('limits').hidden){
    readProduct(goal);
    if(/[$€£]|\b(?:usd|eur|gbp)\b/i.test(goal)){
      $('notice').textContent='Please specify the budget in rupees.';return;
    }
    let budget=0,views=1000000,viewCount=0,budgetCount=0;
    for(const m of goal.matchAll(amountRE)){
      const before=goal.slice(0,m.index),after=goal.slice(m.index+m[0].length);
      if(/^\s*views?\b/i.test(after)||/(?:target|goal|views?)(?:\s+(?:of|is|to))?\s*$/i.test(before)){
        views=parse(m[0]);viewCount++;
      }else if(!/^\s*(?:%|posts?|creators?|videos?|days?|weeks?|years?)\b/i.test(after)&&
          (/₹|budget|spend|rupees|inr/i.test(before.slice(-20))||/[lkm]/i.test(m[0])||parse(m[0])>=1000)){
        budget=parse(m[0]);budgetCount++;
      }
    }
    if(viewCount>1||budgetCount>1||/\d\s*(?:lakh|lac|k|million)?\s*(?:or|to|[-–])\s*₹?\s*\d/i.test(goal)){
      $('notice').textContent='Give one budget in rupees and one target in views. Please remove any ranges.';return;
    }
    $('money').value=budget?inr(budget):''; $('target').value=num(views);
    $('clarify').textContent=budget?'Does this match your brief?':'What is your spending limit?';
    $('limits').hidden=false; $('next').textContent='Build my plan →'; $('notice').textContent='';
    $('money').focus();return;
  }
  if(!$('acknowledge').hidden&&!$('review').checked){$('notice').textContent='Confirm the manual review or edit the brief.';return;}
  target=parse($('target').value);
  if(!Number.isSafeInteger(target)||target<1){$('notice').textContent='Enter a positive whole number of views.';return;}
  const budget=parse($('money').value);
  if(!Number.isInteger(budget)||budget<200000||budget>1200000){
    $('notice').textContent='Choose a budget between ₹2 lakh and ₹12 lakh.';return;
  }
  const fields=$('start').querySelectorAll('button, input, textarea, select');
  fields.forEach(el=>el.disabled=true);
  $('notice').textContent='Loading campaign simulations…';
  try{
    const [kind,selected,draws]=await prepareCampaign();
    key=kind; campaign=selected; people=campaign.creators;
    labels.custom='Custom campaign';
    build=createPlanner(campaign,draws);
    plan=build(budget,[],target,null,$('safety').checked);
    $('notice').textContent='';
    render();
  }catch(err){$('notice').textContent=err.message;}
  finally{fields.forEach(el=>el.disabled=false);}
};
function cost([i,n]){return people[i].price*n;}
function spend(p){return p.orders.reduce((s,row)=>s+cost(row),0);}
function largest(p){return p.orders.slice().sort((a,b)=>cost(b)-cost(a))[0][0];}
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
let focus=null, undoPlan=null;
function commitPlan(next,message) {
  undoPlan=plan;
  plan=next;
  preview=null;
  focus=null;
  render(message);
}

function respond(raw){
  const text=spokenAmounts(raw.trim()).toLowerCase().replace(/[‘’]/g,"'").replace(/[.!?…]+$/,'').trim();
  preview=null; $('preview').hidden=true;
  const named=people.findIndex(c=>text.includes(c.name.toLowerCase()));
  const ref=named>=0?named:/\b(them|their|they|that creator|him|her|he|she)\b/.test(text)?focus:null;
  if(/^(undo|go back|undo (that|last change))$/.test(text)){
    if(!undoPlan)return reply('This is your first version.');
    const old=undoPlan; undoPlan=null; plan=old;focus=null;
    render('Restored your previous plan.');return;
  }
  if(/^(what changed|compare (plans|versions)|what has changed)$/.test(text)){
    if(!undoPlan)return reply('This is your first version.');
    return reply('Spend moved from '+inr(spend(undoPlan))+' to '+inr(spend(plan))+
      '. Mean views moved from '+num(undoPlan.mean)+' to '+num(plan.mean)+
      '. '+num(plan.hits)+' trials now meet the goal, compared with '+num(undoPlan.hits)+' before.');
  }
  if(/^(how much.*(left|remaining|spent|spending)|what.*(remaining budget|total spend|budget left))$/.test(text)){
    return reply(inr(spend(plan))+' planned out of '+inr(plan.budget)+'. '+inr(plan.budget-spend(plan))+' left.');
  }
  if(/^(?:who|which creator).*(costs the most|most expensive|biggest booking|priciest|highest (?:audit )?risk|riskiest|most views|top creator|best creator|most important)/.test(text)){
    const risk=/risk/.test(text), reach=/views|top creator|best creator|most important/.test(text);
    const rank=([i,n])=>risk?people[i].risk:people[i].views*n;
    focus=risk||reach?plan.orders.slice().sort((a,b)=>rank(b)-rank(a))[0][0]:largest(plan);
    return reply((risk?'Highest review score. ':reach?'Highest combined central forecast. ':'Largest booking. ')+reasons(focus,plan));
  }
  if(/^(what if|suppose).*(miss|fail|cancel|drop out|unavailable)/.test(text)){
    if(ref===null || !plan.orders.some(([i])=>i===ref))return reply('Choose a booked creator first.');
    focus=ref;
    const loss=build.absent(plan.orders,ref,plan.target);
    return reply('If '+people[ref].name+' misses every post, fees stay at '+inr(spend(plan))+
      '. Mean views fall to '+num(loss.mean)+'. '+num(loss.hits)+' of '+num(campaign.trials)+' trials meet the goal.');
  }
  if(/^(?:why (?:this|these|the) (?:plan|mix|creators|allocation)|explain (?:my |the |this )?plan|summari[sz]e(?: the plan)?)$/.test(text)){
    const out=largest(plan), biggest=plan.orders.find(row=>row[0]===out);
    return reply('The planner weighs forecast views, topic fit, reliability and repeat delivery. '+
      people[out].name+' has the largest booking at '+inr(cost(biggest))+
      ', within the 35% cap. '+num(plan.hits)+' of '+num(campaign.trials)+' trials hit the goal.');
  }
  if(/^why\b/.test(text)||ref!==null&&/\b(price|charge|cost|fee|trust|risk|reliable|forecast)\b/.test(text)){
    if(ref===null)return reply('Choose a creator from the list below.');
    focus=ref;return reply(reasons(focus,plan));
  }
  if(requestsLargestSwap(text)||/^(?:please )?(?:replace|swap)(?: out)? (?:them|him|her|that creator)(?: without (?:spending more|increasing my budget))?$/.test(text)||
    (named>=0 && ['replace ','swap '].some(cmd=>text===cmd+people[named].name.toLowerCase()))){
    const out=requestsLargestSwap(text)?largest(plan):ref;
    if(out===null||!plan.orders.some(([i])=>i===out))return reply('Please select a booked creator first.');
    focus=out;
    const exclude=[...plan.exclude,out];
    const kept=plan.orders.filter(o=>o[0]!==out);
    const limit=spend(plan)-spend({orders:kept});
    try{preview=build(plan.budget,exclude,plan.target,{kept,limit},plan.safe);}
    catch(err){return reply(err.message);}
    const added=preview.orders.find(([j])=>!plan.orders.some(o=>o[0]===j));
    $('preview').hidden=false;
    return reply('Replace '+people[out].name+' with '+people[added[0]].name+' for '+inr(cost(added))+
      '. New spend '+inr(spend(preview))+'. '+reasons(added[0],preview)+
      ' Mean views change from '+num(plan.mean)+' to '+num(preview.mean)+'.');
  }
  if(/\b(never|not|don’t|don't|replace|swap|or|except|unless|instead)\b/.test(text)){
    return reply('Your plan is unchanged. Give one instruction at a time.');
  }
  if(/^(can|will|would|are|how likely|what are).*(goal|hit|reach|target|chances)/.test(text)&&!/\d/.test(text)){
    return reply(num(plan.hits)+' of '+num(campaign.trials)+' trials reached '+num(plan.target)+' views. The lower tenth was below '+num(plan.p10)+' views.');
  }
  const amounts=text.match(amountRE)||[];
  if(amounts.length>1)return reply('Change one amount at a time. Your plan is unchanged.');
  const changeTarget=/^(?:(?:set|change|raise|lower|increase|reduce|make) )?(?:(?:our|the|my) )?(?:view )?(?:target|goal)\b/.test(text);
  const safer=/^(?:please )?(?:make (?:it|this|the plan) safer|reduce risk|play it safe|prioriti[sz]e (?:reliability|safety)|use (?:trustworthy|reliable) creators|use conservative|go back to balanced|balanced)$/.test(text);
  const delta=text.match(/^(cut|trim|reduce|lower|raise|increase)(?: (?:the |my |our )?(?:budget|it|spend))? by (\d+(?:\.\d+)?)\s*%$/);
  const hypothetical=/^(?:how about|what (?:if|about)|could we (?:do it |manage )?(?:with|for)|can we do it (?:with|for))\b/.test(text);
  const isBudget=/^(?:(?:please |can you |could you )?(?:cut|reduce|lower|change|set|increase|raise|update|make|trim) )?(?:(?:the|my|our) )?(?:it|budget|spend(?:ing limit)?)\b/.test(text)||parse(text);
  if(safer || delta || ((hypothetical||changeTarget||isBudget)&&amounts.length===1)){
    let budget=plan.budget, goal=plan.target, safe=plan.safe;
    if(safer)safe=!text.includes('balanced');
    else if(delta)budget=Math.round(budget*(1+(/raise|increase/.test(delta[1])?1:-1)*Number(delta[2])/100));
    else {
      if(/%|\bby\b|[-$€£]|\b(usd|eur|months?|days?|posts?|creators?|weeks?|years?)\b/.test(text))
        return reply('Enter a new total in rupees, or ask to cut the budget by a percentage.');
      if(changeTarget||/\bviews?\b/.test(text))goal=parse(amounts[0]);
      else budget=parse(amounts[0]);
    }
    if(!Number.isSafeInteger(goal)||goal<1)return reply('Enter a positive whole number of views.');
    if(!delta&&!changeTarget&&/cut|lower|reduce/.test(text)&&!safer&&budget>=plan.budget)return reply('Enter a lower budget to make a cut.');
    try{
      const next=build(budget,plan.exclude,goal,null,safe);
      const msg='Budget '+inr(budget)+' · Spend '+inr(spend(next))+' · Mean '+num(next.mean)+' views · '+num(next.hits)+' trials meet '+num(goal)+' views.';
      if(hypothetical||safer||raw.trim().endsWith('?')){
        preview=next;$('preview').hidden=false;
        return reply('Preview only. '+msg);
      }
      commitPlan(next,msg);
    }catch(err){reply(err.message);}
    return;
  }
  reply('Try “How much is left?”, “Who is the riskiest creator?”, “What if they fail?”, “Cut it by 10%”, “Set the target to 2 million views” or “Undo”.');
}
function render(message=''){
  $('intro').hidden=true; $('studio').hidden=false; $('reset').hidden=false;
  const p=plan; target=p.target;
  const rows=p.orders.slice().sort((a,b)=>cost(b)-cost(a));
  const posts=rows.reduce((s,o)=>s+o[1],0);
  const flagged=rows.filter(([i])=>people[i].action==='discount').map(([i])=>people[i].name);
  const range=`Middle 80% of simulations · ${num(p.p10)} to ${num(p.p90)} views. `+
      `${num(p.hits)} of ${num(campaign.trials)} met the target.`;
  $('studio').innerHTML=`<div class="kicker">${approved?'Approved · Demo record':'Review your plan'} / ${num(campaign.trials)} simulations</div>
    <h1>${labels[key]}</h1><p id="brief-copy"></p>
    <p>${p.safe?"Conservative":"Balanced"} · ${campaign.topics.join(", ")}</p>
    <p>${rows.length} creators · ${posts} posts · Avoid ${campaign.avoid.join(' and ')||'none'}${p.exclude.length?' · Excluded '+p.exclude.map(i=>people[i].name).join(', '):''}</p>
    ${message?'<aside role="status">'+message+'</aside>':''}
    <div class="metrics"><div>Planned spend<b>${inr(spend(p))}</b><small>${inr(p.budget)} limit</small></div>
    <div>Remaining<b>${inr(p.budget-spend(p))}</b><small>35% cap per creator</small></div>
    <div>Mean views<b>${num(p.mean)}</b><small>${num(target)} target</small></div></div>
    <p>${range}</p>
    ${p.mean<target?'<div class="warn">Your forecast falls short of the target.</div>':''}
    <div class="grid"><div class="panel"><h2>Creator allocation</h2><p>Open a row for the forecast and audit.</p>
    ${rows.map(([i,n])=>{
      const c=people[i];
      return `<details><summary><i>${c.name.split(' ').map(s=>s[0]).join('')}</i><div><strong>${c.name}</strong>
      <small>${c.topic} · ${Math.round(100*c.fit)}% fit</small></div><strong>${inr(c.price*n)} ⌄<small>${n} post${n===1?'':'s'}</small></strong></summary>
      <p>${reasons(i,p)}</p></details>`;
    }).join('')}</div>
    <div>${approved?`<div class="panel"><h2>Approved plan</h2><p>${approved}</p><div class="row" id="downloads"></div></div>`:
      `<form class="panel" id="edit"><h2>Ask or revise</h2><div class="row" id="actions"></div>
      <label for="command">Your request</label><input id="command" maxlength="500" placeholder="Set budget to ₹5,50,000">
      <button class="primary">Apply or explain →</button><aside id="reply" role="status"></aside>
      <button type="button" class="primary" id="preview" hidden>Use this preview</button>
      <label>Check any creator<select id="who"><option value="">Choose a name…</option>${people.map((c,i)=>`<option value="${i}">${c.name}</option>`).join('')}</select></label></form>`}
    <div class="panel"><h2>Decision check</h2>
    ${flagged.length?`<div class="warn">Review ${flagged.join(', ')} before booking. The risk score flags activity for inspection. It is not a fraud probability.</div>`:''}
    <p>Approval records intent for this session only. No money moves and nobody is contacted.</p>
    ${approved?'':'<button class="primary" id="approve">Approve current plan</button>'}</div></div></div>
    <details><summary>How we calculate these plans ⌄</summary><p>Every budget uses the same creator scores and constraints. We compare alternative bookings on shared development simulations, then check them on 1,500 separate trials with a 0.45 topic shock setting. Mean views and the middle 80% range come from those trials. The target changes how we measure success. Extra budget can change the mix of creators and does not guarantee more views.</p></details>`;
  $('brief-copy').textContent='Original brief · '+$('goal').value;
  if($('unsupported').textContent){const caution=document.createElement('div');caution.className='warn';caution.textContent=$('unsupported').textContent;$('brief-copy').after(caution);}
  window.scrollTo(0,0);
  if(approved){
    add('downloads','Print / save PDF',()=>window.print());
    add('downloads','Download record',()=>{
      const record={approved,campaign:labels[key],goal:$('goal').value,topics:campaign.topics,avoid:campaign.avoid,conservative:p.safe,target,budget:p.budget,spend:spend(p),views:p.mean,range,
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
  suggestions.push('Who is the riskiest creator?',p.safe?'Go back to balanced':'Make it safer');
  if(undoPlan)suggestions.push('What changed?','Undo');
  for(const label of suggestions)add('actions',label,()=>{$('command').value=label;respond(label);});
  $('edit').onsubmit=e=>{e.preventDefault();respond($('command').value);};
  $('who').onchange=e=>{if(e.target.value)respond('Why '+people[e.target.value].name);};
  $('preview').onclick=()=>{commitPlan(preview,'Preview applied. Ask “What changed?” to compare or “Undo” to go back.');};
  $('approve').onclick=()=>{
    if(preview&&!confirm('Approve the current allocation without the preview?'))return;
    approved=new Date().toISOString();render();
  };
}
