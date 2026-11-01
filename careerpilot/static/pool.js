// Background collection status; this screen does not initiate a search.
let workspaceHydrated=false;
async function refreshOfferPool(){
 try{
  const [state,result]=await Promise.all([api('/api/workspace'),api('/api/offers')]);
  if(state&&!workspaceHydrated){
   const form=$('#profile-form'),data=state.payload,evidence=data.candidate_evidence||{};
   for(const [key,value] of Object.entries(data.profile))if(form.elements[key]){if(key==='verified')form.elements[key].checked=value;else form.elements[key].value=Array.isArray(value)?value.join(', '):value;}
   form.elements.search_term.value=data.search.search_term;form.elements.search_location.value=data.search.location;form.elements.search_site.value=data.search.sites[0];
   form.elements.project_notes.value=(evidence.projects||[]).map(p=>p.name+': '+p.description).join('\n');
   form.elements.education_notes.value=(evidence.education||[]).join('\n');form.elements.experience_notes.value=(evidence.experience||[]).join('\n');
   form.elements.confirmed_answers.value=Object.entries(evidence.confirmed_facts||{}).map(([k,v])=>k+': '+v).join('\n');
   $('#resume-text').value=evidence.resume_text||'';workspaceHydrated=true;
  }
  $('#pool-status').textContent=state?(!state.payload.collection_enabled?'Collection paused':state.lease_until>Date.now()/1000?'Searching job boards now… Offers will appear here automatically.':state.error?'Last collection failed: '+state.error+' · Retrying at '+new Date(state.next_collection*1000).toLocaleTimeString():result.offers.length?'Collected '+result.offers.length+' offers · Next collection '+new Date(state.next_collection*1000).toLocaleTimeString():'Last collection found no offers · Next attempt '+new Date(state.next_collection*1000).toLocaleTimeString()):'Add your profile and preferences to enable background collection.';
  offerData=result;renderOffers();

 }catch(error){$('#pool-status').textContent='Could not refresh offers. '+error.message;}
}
setInterval(refreshOfferPool,15000);
document.querySelector('[data-tab="search"]').addEventListener('click',refreshOfferPool);

document.querySelector('[data-tab="profile"]').addEventListener('click',refreshOfferPool);

let offerData={offers:[],applications:[]};
const expandedOffers=new Set();
function node(tag,className,text){const el=document.createElement(tag);if(className)el.className=className;if(text!==undefined)el.textContent=text;return el;}
function sourceLink(raw){try{const url=new URL(raw);return url.protocol==='https:'&&!url.username&&!url.password?url:null;}catch{return null;}}
function renderOffers(){
 const query=$('#offers-query').value.trim().toLowerCase(),status=$('#offers-status').value,sort=$('#offers-sort').value;
 const matches=new Map((artifact('matches')?.matches||[]).map(m=>[m.job_id,m]));
 const offers=offerData.offers.filter(o=>(status==='all'||o.status===status)&&[o.payload.title,o.payload.company,o.payload.location].join(' ').toLowerCase().includes(query));
 offers.sort((a,b)=>sort==='company'?a.payload.company.localeCompare(b.payload.company):sort==='fit'?(matches.get(b.payload.id)?.score??-1)-(matches.get(a.payload.id)?.score??-1):b.last_seen-a.last_seen);
 $('#offers-count').textContent=offers.length+' shown · '+offerData.offers.length+' stored offers';
 const root=$('#offer-pool');root.replaceChildren();
 if(!offers.length){const empty=node('div','offers-empty');empty.append(node('h3','',offerData.offers.length?'No jobs match these filters':'Your collection is getting started'),node('p','',offerData.offers.length?'Try another keyword or choose All retained offers.':'Offers will appear after the backend completes a collection. Check the collection status above.'));root.append(empty);}
 for(const offer of offers){
  const job=offer.payload,match=matches.get(job.id),url=sourceLink(job.url);
  const card=node('article','offer-card'),header=node('div','offer-card-header');
  const logo=node('span','offer-company-mark',job.company.slice(0,2).toUpperCase());logo.setAttribute('aria-hidden','true');
  const heading=node('div','offer-title');heading.append(node('p','offer-company',job.company),node('h3','',job.title));header.append(logo,heading);card.append(header);
  const meta=node('div','offer-meta');meta.append(node('span','',job.location),node('span','offer-availability '+offer.status,({active:'Fresh listing',stale:'Needs recheck',expired:'Closed',unknown:'Availability unconfirmed'})[offer.status]||offer.status));card.append(meta);
  const fit=node('p','offer-fit',match?'Fit score '+Math.round(match.score)+'/100 · '+({eligible:'Eligible',unknown:'Requirements need verification',ineligible:'Does not meet requirements'})[match.eligibility]:'Fit assessment pending');card.append(fit);
  if(job.description){const details=node('details','offer-description');details.open=expandedOffers.has(offer.id);details.append(node('summary','','Read job description'),node('p','',job.description));details.addEventListener('toggle',()=>details.open?expandedOffers.add(offer.id):expandedOffers.delete(offer.id));card.append(details);}
  const footer=node('div','offer-card-footer');
  if(url){const link=node('a','primary offer-apply','View job & apply ↗');link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';link.setAttribute('aria-label','View '+job.title+' at '+job.company+' on the original site');footer.append(link,node('small','offer-source',url.hostname));}
  else footer.append(node('span','muted','Source link unavailable'));
  card.append(footer,node('p','offer-seen','Last observed '+new Date(offer.last_seen*1000).toLocaleString()+'. Verify current availability on the source site.'));root.append(card);
 }
 const applications=$('#pool-applications');applications.replaceChildren();
 if(offerData.applications.length){applications.append(node('h3','','Application progress'));for(const application of offerData.applications){const job=offerData.offers.find(o=>o.payload.id===application.job_id)?.payload;const row=node('article','application-progress');row.append(node('strong','',job?job.title+' · '+job.company:'Selected application'),node('span','',application.status.replaceAll('_',' ')));if(application.result.session_id){const button=node('button','secondary','Review application fields');button.onclick=()=>{browserSession=application.result.session_id;browserRun=application.run_id;renderBrowserForm(application.result.form);tab('browser');};row.append(button);}applications.append(row);}}
}
for(const id of ['offers-query','offers-status','offers-sort'])$('#'+id).addEventListener(id==='offers-query'?'input':'change',renderOffers);
$('#offers-refresh').addEventListener('click',refreshOfferPool);
