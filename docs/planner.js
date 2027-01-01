'use strict';

// The browser supports Balanced and Conservative. Match optimizer.py's objective
// with a knapsack per topic, then combine topics after charging concentration.
function createPlanner(campaign, draws) {
  const people = campaign.creators;
  const trials = campaign.trials;
  if (draws.length !== 2 * people.length * 3 * trials) {
    throw Error('The simulation download is incomplete. Please reload.');
  }
  const charge = ([i, n]) => people[i].price * n;
  const spend = rows => rows.reduce((sum, row) => sum + charge(row), 0);
  const mega = i => Number(people[i].price === 300000);
  const ceiling = (i, budget) => Math.min(
    people[i].action === 'limit' ? 1 : 3,
    Math.floor(budget * 35 / (100 * people[i].price))
  );
  const valid = (rows, budget) => rows.length >= 4 && spend(rows) <= budget &&
    rows.every(([i,n]) => n > 0 && n <= ceiling(i,budget)) &&
    rows.reduce((sum,[i]) => sum + mega(i),0) <= 2;

  function utility(i,n,risk) {
    const c = people[i];
    let score = 0;
    for (let j=0; j<n; j++) {
      score += c.score * c.delivery[j] * (1 - (0.04 + 0.18*risk)*j);
    }
    return score * (1 - risk*0.6*(1 - c.low/Math.max(1,c.views)));
  }

  // Once four distinct creators are present, the exact count no longer
  // constrains the remaining choices. Keep one best allocation per state.
  function initial() {
    return new Map([[0, {spent:0, count:0, mega:0, score:0, orders:[]}]]);
  }
  function retain(states, a, spent, count, big, score, orders, budget) {
    spent += a.spent;
    big += a.mega;
    if (spent > budget || big > 2) return;
    count = Math.min(4,count+a.count);
    const key = (spent*5+count)*3+big;
    score += a.score;
    if (!states.has(key) || score > states.get(key).score) {
      states.set(key,{spent,count,mega:big,score,orders:a.orders.concat(orders)});
    }
  }

  function solve(budget, available, risk, swap) {
    const byTopic = new Map();
    const ratios = available.map(i => {
      const c = people[i];
      if (!byTopic.has(c.topic)) byTopic.set(c.topic,[]);
      byTopic.get(c.topic).push(i);
      return c.score / c.price;
    }).sort((a,b)=>a-b);
    const mid = Math.floor(ratios.length/2);
    const scale = (ratios[mid] + ratios[Math.floor((ratios.length-1)/2)])/2;
    const penalties = new Map();
    for (const [topic,ids] of byTopic) {
      const floor = Math.min(...ids.map(i => {
        const c=people[i];
        return c.score*c.delivery[2]/c.price;
      }));
      penalties.set(topic, Math.min(scale*0.12, 0.5*floor) + scale*1.4*risk);
    }
    const penalty = (topic,amount) => penalties.get(topic)*Math.max(0,amount-0.32*budget);
    let best = null, high = -Infinity;
    if (swap) {
      // A swap must leave every other creator's count fixed and cannot
      // consume any unspent budget. Only the new topic's marginal cost varies.
      const {kept,limit} = swap;
      for (const i of available) {
        if (kept.some(([j])=>j===i)) continue;
        const c = people[i];
        const exposure = spend(kept.filter(([j])=>people[j].topic===c.topic));
        for (let n=1; n<=ceiling(i,budget) && n*c.price<=limit; n++) {
          const rows = [...kept,[i,n]];
          if (!valid(rows,budget)) continue;
          const score = utility(i,n,risk) - penalty(c.topic,exposure+n*c.price)
            + penalty(c.topic,exposure);
          if (score>high) {best=rows; high=score;}
        }
      }
      return best;
    }

    let combined = initial();
    for (const [topic,ids] of byTopic) {
      let states = initial();
      for (const i of ids) {
        const cap = ceiling(i,budget);
        if (!cap) continue;
        const next = new Map(states);
        for (let n=1;n<=cap;n++) {
          const score = utility(i,n,risk);
          const rows = [[i,n]];
          for (const state of states.values()) {
            retain(next,state,people[i].price*n,1,mega(i),score,rows,budget);
          }
        }
        states = next;
      }
      const merged = new Map();
      for (const state of states.values()) {
        const score = state.score - penalty(topic,state.spent);
        for (const a of combined.values()) {
          retain(merged,a,state.spent,state.count,state.mega,score,state.orders,budget);
        }
      }
      combined = merged;
    }
    for (const state of combined.values()) {
      if (state.count===4 && state.score>high) {high=state.score; best=state.orders;}
    }
    return best;
  }

  // Align matching trial numbers across bookings so that shared topic shocks
  // and repeated posts have exactly the same dependencies as simulation.Bank.
  function simulate(orders, confirmation=false) {
    const totals = new Float64Array(trials);
    const offset = confirmation ? draws.length/2 : 0;
    const contributions = new Map();
    for (const [i,n] of orders) {
      const part = new Float64Array(trials);
      const start = offset+i*3*trials;
      for (let j=0;j<n;j++) {
        const row = start+j*trials;
        for (let k=0;k<trials;k++) part[k] += draws[row+k];
      }
      for (let k=0;k<trials;k++) totals[k] += part[k];
      contributions.set(i,part);
    }
    const avg = xs => xs.reduce((a,b)=>a+b,0)/xs.length;
    const sorted = totals.slice().sort();
    const tail = Math.floor(trials/10);
    const worst = avg(sorted.subarray(0,tail));
    const quantile = q => {
      const x=q*(trials-1), k=Math.floor(x);
      return sorted[k]+(x-k)*(sorted[k+1]-sorted[k]);
    };
    function riskiest() {
      const ix = Array.from(totals.keys()).sort((a,b)=>totals[a]-totals[b]).slice(0,tail);
      return Array.from(contributions, ([i,part])=>[i,avg(part)-avg(ix.map(k=>part[k]))])
        .sort((a,b)=>b[1]-a[1]).slice(0,5).map(row=>row[0]);
    }
    return {mean:avg(totals),worst,riskiest,quantile,totals};
  }

  function build(budget,exclude,target,swap=null,safe=false) {
    if (!Number.isInteger(budget) || budget<200000 || budget>1200000) {
      throw Error('Choose a budget between ₹2 lakh and ₹12 lakh.');
    }
    const available = people.map((_,i)=>i).filter(i=>!exclude.includes(i));
    const optimize = risk => solve(budget,available,safe?Math.max(risk,0.85):risk,swap);
    const original = optimize(0);
    if (!original) throw Error(swap ? 'No replacement fits. Your plan is unchanged.' :
      'Could not fit four creators. Try another budget.');
    const initial = simulate(original);
    const alternatives = [0.25,0.55,1].map(optimize);
    if (!swap) {
      function change(outgoing,incoming) {
        const counts = new Map(original);
        if (outgoing!==null) {
          const n = counts.get(outgoing);
          if (n===1) counts.delete(outgoing);
          else counts.set(outgoing,n-1);
        }
        counts.set(incoming,(counts.get(incoming)||0)+1);
        const rows = Array.from(counts);
        if (valid(rows,budget)) alternatives.push(rows);
      }
      for (const i of available) change(null,i);
      for (const i of initial.riskiest()) {
        for (const j of available.slice(0,24)) if (i!==j) change(i,j);
      }
    }
    // Select repairs on development trials, then independently confirm them.
    // A repair must improve the worst tenth by 3% and retain 95% of the mean.
    let orders=original, stats=simulate(original,true), best=initial;
    for (const rows of alternatives) {
      const candidate=simulate(rows);
      if (candidate.mean>=0.95*initial.mean && candidate.worst>best.worst) {
        best=candidate;
        orders=rows;
      }
    }
    if (orders!==original && best.worst>=1.03*initial.worst) {
      const check=simulate(orders,true);
      if (check.worst>stats.worst && check.worst>=1.03*stats.worst && check.mean>=0.95*stats.mean) {
        stats=check;
      } else orders=original;
    } else orders=original;
    return {
      target,safe,orders:orders.slice().sort(([i],[j])=>i-j),budget,exclude,
      mean:Math.round(stats.mean),p10:Math.round(stats.quantile(0.1)),
      p90:Math.round(stats.quantile(0.9)),
      hits:stats.totals.reduce((sum,x)=>sum+Number(x>=target),0)
    };
  }
  build.absent=(orders,missing,target)=>{
    const stats=simulate(orders.filter(([i])=>i!==missing),true);
    return {mean:stats.mean,hits:stats.totals.reduce((sum,x)=>sum+Number(x>=target),0)};
  };
  return build;
}

// Match a complete instruction so a negated swap or a second, conflicting
// demand never triggers an edit. The pronoun belongs to this same request.
function requestsLargestSwap(raw) {
  const text = raw.toLowerCase().replace(/[‘’]/g,"'").replace(/[.…,!?"“”;:]+/g,' ')
    .replace(/\s+/g,' ').trim();
  const opinion = /^(?:i (?:don'?t like|do not like|dislike|don'?t want) (?:the )?(?:most expensive|largest|priciest) (?:creator|booking) )(?:so |and )?/;
  const verb = /^(?:please |can you |could you )?(?:replace|swap(?: out)?) /;
  const subject = text.replace(opinion,'');
  if (!verb.test(subject)) return false;
  const who = subject.replace(verb,'')
    .replace(/ (?:without (?:increasing|raising) (?:my |the |our )?(?:budget|spend)|without spending more|within (?:my |the |our )?budget|at (?:the )?same cost)$/, '');
  return /^(?:the )?(?:most expensive|largest|priciest) (?:creator|booking)$/.test(who)
    || (opinion.test(text) && /^(?:them|him|her|that creator)$/.test(who));
}
