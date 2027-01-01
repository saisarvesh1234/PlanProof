'use strict';

// Only the entered product and confirmed filters select the data. Never send
// a user's brief, name or budget to the host as part of a download request.
let catalog;
const topicSet = new Set();
const avoidSet = new Set();
const unique = list => Array.from(new Set(list));
function mappedTerms(text) {
  const words=text.toLowerCase().replace(/\b(?:for|aimed at|targeting)\s+(?:college |university |young )?(?:students?|gamers?|professionals?|parents?|travellers?)\b/g,' ')
    .replace(/\b(?:smart[- ]?watches?|wearable technology)\b/g,'smartwatch')
    .match(/[a-z]+[0-9]*/g)||[];
  const matches=[];
  for(let i=0;i<words.length;i++){
    for(let length=Math.min(3,words.length-i);length>0;length--){
      const term=words.slice(i,i+length).join(' ');
      if(Object.hasOwn(catalog.terms,term)){
        matches.push(catalog.terms[term]);
        i+=length-1;
        break;
      }
    }
  }
  return unique(matches);
}

function readProduct(text) {
  const blocked=[],unsupported=[];
  const positive=text.toLowerCase().replace(/\b(?:avoid|exclude|without|no|block|skip)\s+(.+?)(?=[.!?;]|(?:\s+|,\s*)(?:target|budget|with|for|include|prefer|aiming|spend|under|at|and avoid)\b|$)/g,(_,clause)=>{
    for(const item of clause.split(/,|\band\b|\bor\b/)){
      const term=item.replace(/\b(?:any|content|videos?|posts?|creators?)\b/g,' ').trim();
      if(!term) continue;
      if(catalog.filters.includes(term))blocked.push(term);
      else unsupported.push(term);
    }
    return ' ';
  });
  const topics=mappedTerms(positive);
  // Preserve the defaults for the three guided examples. Users can remove
  // those defaults individually or combine them with any other product.
  let sample;
  if(/\b(headset|gaming headset|gaming|esports)\b/i.test(positive))sample='gaming';
  else if(/\b(sunscreen|sunblock|spf)\b/i.test(positive))sample='beauty';
  else if(/\b(protein snack|protein|snack)\b/i.test(positive))sample='snack';
  const defaults=data[sample];
  topicSet.clear(); avoidSet.clear();
  for(const topic of [...(defaults?.topics||[]),...topics])topicSet.add(topic);
  for(const term of [...(defaults?.avoid||[]),...blocked])avoidSet.add(term);
  $('safety').checked=/\b(?:trustworthy|safer|conservative|low risk|reliable|reliability|safety over reach)\b/i.test(positive);
  $('unsupported').textContent=unsupported.length?'These exclusions need manual review and cannot be checked here: '+unsupported.join(', ')+'.':'';
  $('acknowledge').hidden=!unsupported.length;
  $('review').checked=false;
  updateFilters();
}

function updateFilters(){
  const chips=$('chips');chips.replaceChildren();
  for(const [set,prefix] of [[topicSet,''],[avoidSet,'Avoid ']]){
    for(const label of set)add('chips',prefix+label+' ×',()=>{set.delete(label);updateFilters();});
  }
  for(const [id,set,all] of [['add-topic',topicSet,catalog.topics],['add-filter',avoidSet,catalog.filters]]){
    const select=$(id);
    select.replaceChildren(new Option(id==='add-topic'?'Choose a topic…':'Choose an exclusion…',''));
    for(const label of all.slice().sort())if(!set.has(label))select.add(new Option(label,label));
    select.onchange=()=>{if(select.value){set.add(select.value);updateFilters();}};
  }
  const count=topicSet.size?matchingCards().length:0;
  $('filters').textContent=!topicSet.size?'Which topic best fits your product?':
    count<4?count+' eligible creators. Add a related topic to find at least four.':
    count+' matching creators. Review the included topics and exclusions before planning.';
}

function matchingCards(){
  const rows=[];
  for(const c of catalog.creators){
    if(c.blocked.some(t=>avoidSet.has(t)))continue;
    let matches=0;
    for(const [tags,n] of c.labels)if(tags.some(t=>topicSet.has(t)))matches+=n;
    if(5*matches<c.sample)continue;
    const fit=matches/c.sample;
    rows.push({...c,fit,score:c.base*(0.9+0.1*fit)});
  }
  return rows.sort((a,b)=>b.score/b.price-a.score/a.price);
}

async function getBlock(path,meta){
  const response=await fetch(path+'?v='+meta.version);
  if(!response.ok)throw Error('Could not load campaign simulations. Please retry.');
  const draws=new Float32Array(await response.arrayBuffer());
  if(meta.size && draws.length!==meta.size*6*catalog.trials)throw Error('Incomplete campaign data. Please reload.');
  return draws;
}

async function prepareCampaign(){
  const same=(set,list)=>list.length===set.size&&list.every(t=>set.has(t));
  const example=Object.keys(data).find(k=>same(topicSet,data[k].topics)&&same(avoidSet,data[k].avoid));
  if(example){
    const saved=data[example];
    return [example,saved,await getBlock(example+'.bin',saved)];
  }
  if(!topicSet.size)throw Error('Select a product topic to continue.');
  const cards=matchingCards();
  if(cards.length<4)throw Error('Too few matches. Add another relevant topic or review your exclusions.');
  const indices=unique(cards.map(c=>c.block));
  const slots=3*catalog.trials;
  const draws=new Float32Array(2*slots*cards.length);
  const queue=indices.slice();
  async function worker(){
    while(queue.length){
      const id=queue.shift(),meta=catalog.blocks[id];
      const rows=await getBlock(meta.path,meta);
      cards.forEach((c,i)=>{
        if(c.block!==id)return;
        for(let phase=0;phase<2;phase++){
          const from=(phase*meta.size+c.offset)*slots;
          draws.set(rows.subarray(from,from+slots),(phase*cards.length+i)*slots);
        }
      });
    }
  }
  await Promise.all([worker(),worker(),worker()]);
  return ['custom',{creators:cards,topics:[...topicSet],avoid:[...avoidSet],trials:catalog.trials},draws];
}
