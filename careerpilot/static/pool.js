const JOB_SOURCES=[
 {id:'indeed',name:'Indeed India',description:'Job board',group:'India job search',default:true},
 {id:'naukri',name:'Naukri',description:'India job board',group:'India job search',default:true},
 {id:'linkedin',name:'LinkedIn',description:'Job board',group:'India job search'},
 {id:'razorpay',name:'Razorpay',description:'Official India careers',group:'India job search',default:true},
 {id:'freshworks',name:'Freshworks',description:'Official India careers',group:'India job search',default:true},
 {id:'himalayas_india',name:'Himalayas India',description:'Explicitly India-eligible remote roles',group:'India job search',default:true},
 {id:'remotive',name:'Remotive',description:'Remote · check geographic restrictions',group:'Additional feeds'},
 {id:'jobicy',name:'Jobicy',description:'Remote · check geographic restrictions',group:'Additional feeds'},
 {id:'arbeitnow',name:'Arbeitnow',description:'Primarily Germany & Europe',group:'Additional feeds'}
];
let workspaceHydrated=false,workspaceState=null,offerPolling=false;
let offerData={offers:[],applications:[]},visibleOffers=12,offerSignature='',recentSignature='',applicationSignature='';
const expandedOffers=new Set();
const offerDescriptions=new Map();
function node(tag,className,text){const el=document.createElement(tag);if(className)el.className=className;if(text!==undefined)el.textContent=text;return el;}
function sourceLink(raw){try{const url=new URL(raw);return url.protocol==='https:'&&!url.username&&!url.password?url:null;}catch{return null;}}
function sourceName(id){const key=id.replace('jobspy:','');return JOB_SOURCES.find(s=>s.id===key)?.name||key;}
function sourceId(job){return job.source.replace('jobspy:','');}
function relativeTime(timestamp){const minutes=Math.max(0,Math.floor((Date.now()/1000-timestamp)/60));return minutes<1?'just now':minutes<60?minutes+' min ago':minutes<1440?Math.floor(minutes/60)+' hr ago':Math.floor(minutes/1440)+' days ago';}
async function refreshOfferPool(){
 if(offerPolling)return;offerPolling=true;
 try{
  const [state,result]=await Promise.all([signedIn?api('/api/workspace'):null,api('/api/offers?compact=true')]);workspaceState=state;
  if(state&&!workspaceHydrated){
   const form=$('#profile-form'),data=state.payload,evidence=data.candidate_evidence||{};
   for(const [key,value] of Object.entries(data.profile))if(form.elements[key]){if(key==='verified')form.elements[key].checked=value;else form.elements[key].value=Array.isArray(value)?value.join(', '):value;}
   form.elements.search_term.value=data.search.search_term;form.elements.search_location.value=data.search.location;
   for(const input of form.querySelectorAll('[name="search_site"]'))input.checked=data.search.sites.includes(input.value);
   form.elements.project_notes.value=(evidence.projects||[]).map(p=>p.name+': '+p.description).join('\n');
   form.elements.education_notes.value=(evidence.education||[]).join('\n');form.elements.experience_notes.value=(evidence.experience||[]).join('\n');
   form.elements.confirmed_answers.value=Object.entries(evidence.confirmed_facts||{}).map(([k,v])=>k+': '+v).join('\n');
   $('#resume-text').value=evidence.resume_text||'';form.elements.auto_submit.checked=!!data.auto_submit;workspaceHydrated=true;
   if(typeof updateProfileStatus==='function'){updateProfileStatus('Saved profile. Edit any field to update it.');updateSourceCount();}
  }
  const collecting=state&&state.lease_until>Date.now()/1000,enabled=state?.payload.collection_enabled;
  const next=state?new Date(state.next_collection*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}):'';
  $('#pool-status').textContent=!state?'Shared employer listings. Sign in to see your fit assessments.'
   :!enabled?'Your selected searches and assessments are paused. Employer listings continue to update.'
   :collecting?'Searching your selected sources and scheduling assessments…'
   :state.error?state.error+' Next check at '+next+'.'
   :'Employer listings and selected sources update automatically. Next check at '+next+'.';
  $('#pool-status').dataset.state=state?.error?'error':collecting?'working':!enabled?'paused':'ready';
  const toggle=$('#collection-toggle');toggle.disabled=!state;toggle.textContent=enabled?'Pause assessments':'Resume assessments';
  offerData=result;if(signedIn)await refresh();renderOffers();updateOverview();renderApplicationQueue();
 }catch(error){$('#pool-status').textContent='Could not refresh jobs. Check your connection and try Refresh list.';$('#pool-status').dataset.state='error';}
 finally{offerPolling=false;}
}
function updateOverview(){
 const fresh=offerData.offers.filter(o=>o.status==='active');
 $('#stat-jobs').textContent=fresh.length;$('#stat-saved').textContent=offerData.offers.length;$('#stat-drafts').textContent=offerData.applications.length;$('#jobs-nav-count').textContent=fresh.length;
 $('#nav-count').textContent=offerData.applications.length+(current?.applications?.length||0);
 const saved=workspaceState?.payload,enabled=saved?.collection_enabled;
 $('#overview-title').textContent=!saved?'Browse shared jobs':!enabled?'Your assessments are paused':fresh.length?'Your collected jobs are ready':'Your search is set up';
 $('#overview-copy').textContent=!saved?'Save your résumé and search preferences to get fit assessments.':!enabled?'Resume assessments from Jobs whenever you are ready.':fresh.length?fresh.length+' fresh listings.':'CareerPilot checks employer careers pages and your selected sources in the background.';
 const action=$('#hero-start');action.textContent='Browse jobs →';action.dataset.next='search';
 const checklist=$('#overview-checklist');checklist.replaceChildren();
 if(saved)for(const text of ['Profile saved',enabled?'Assessments on':'Assessments paused'])checklist.append(node('span','setup-check',text));
 const recent=$('#overview-recent'),key=JSON.stringify([!!saved,fresh.slice(0,3)]);if(key===recentSignature)return;recentSignature=key;recent.replaceChildren();
 if(!fresh.length){recent.append(node('div','empty',saved?'No fresh listings yet. Check your search preferences or view all saved jobs.':'Your jobs will appear here after you save your profile.'));return;}
 for(const offer of fresh.slice(0,3)){
  const row=node('div','recent-job'),info=node('div','');info.append(node('strong','',offer.payload.title),node('small','',offer.payload.company+' · '+offer.payload.location));row.append(info);
  const url=sourceLink(offer.payload.url);if(url){const link=node('a','text-button','View job ↗');link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';row.append(link);}recent.append(row);
 }
}
function renderOffers(){
 const filter=$('#offers-source'),selected=filter.value;
 const sources=[...new Set(offerData.offers.map(o=>sourceId(o.payload)))].sort();
 const signature=JSON.stringify(sources);
 if(filter.dataset.sources!==signature){filter.replaceChildren();for(const [id,name] of [['all','All sources'],...sources.map(s=>[s,sourceName(s)])]){const option=document.createElement('option');option.value=id;option.textContent=name;filter.append(option);}filter.value=sources.includes(selected)?selected:'all';filter.dataset.sources=signature;}
 const query=$('#offers-query').value.trim().toLowerCase(),status=$('#offers-status').value,sort=$('#offers-sort').value;
 const matches=new Map((artifact('matches')?.matches||[]).map(m=>[m.job_id,m]));
 $('#offers-sort option[value="fit"]').disabled=!matches.size;if(sort==='fit'&&!matches.size)$('#offers-sort').value='recent';
 const offers=offerData.offers.filter(o=>(status==='all'||o.status===status)&&(filter.value==='all'||sourceId(o.payload)===filter.value)&&[o.payload.title,o.payload.company,o.payload.location].join(' ').toLowerCase().includes(query));
 offers.sort((a,b)=>sort==='company'?a.payload.company.localeCompare(b.payload.company):sort==='fit'?(matches.get(b.payload.id)?.score??-1)-(matches.get(a.payload.id)?.score??-1):b.last_seen-a.last_seen);
 $('#offers-count').textContent=offers.length+' matching '+(offers.length===1?'job':'jobs')+' · '+offerData.offers.length+' saved';
 const more=$('#offers-more');more.hidden=offers.length<=visibleOffers;more.textContent='Show '+Math.min(12,Math.max(0,offers.length-visibleOffers))+' more jobs';
 const postings=artifact('official-postings')||{};
 const nextSignature=JSON.stringify([offers.slice(0,visibleOffers),[...matches],current?.status,postings]);if(nextSignature===offerSignature)return;offerSignature=nextSignature;
 const root=$('#offer-pool');root.replaceChildren();
 if(!offers.length){const box=node('div','offers-empty');box.append(node('h3','',offerData.offers.length?'No jobs match these filters':'No jobs collected yet'),node('p','',offerData.offers.length?'Try another keyword, source or availability filter.':'Check your profile, keywords and collection status above.'));
  const button=node('button','secondary',offerData.offers.length?'Clear filters':'Edit search preferences');button.onclick=()=>{if(offerData.offers.length){$('#offers-query').value='';$('#offers-source').value='all';$('#offers-status').value='all';renderOffers();}else tab('profile');};box.append(button);root.append(box);}
 for(const offer of offers.slice(0,visibleOffers)){
  const job=offer.payload,match=matches.get(job.id),url=sourceLink(job.url),card=node('article','offer-card');
  const header=node('div','offer-card-header'),mark=node('span','offer-company-mark',job.company.slice(0,2).toUpperCase());mark.setAttribute('aria-hidden','true');
  const heading=node('div','offer-title');heading.append(node('p','offer-company',job.company),node('h3','',job.title));header.append(mark,heading);card.append(header);
  const meta=node('div','offer-meta');meta.append(node('span','',job.location),node('span','offer-availability '+offer.status,({active:'Recently seen',stale:'Needs recheck',expired:'Closed',unknown:'Unconfirmed'})[offer.status]||offer.status));card.append(meta);
  card.append(node('p','offer-fit',match?'Fit '+Math.round(match.score)+'/100'+(match.evidence_coverage!=null?' · '+match.evidence_coverage+'% evidence coverage':'')+' · '+({eligible:'Eligible',unknown:'Check requirements',ineligible:'Does not meet requirements'})[match.eligibility]:current?.status==='failed'?'Fit check unavailable · Review the requirements':'Not assessed yet · Review the requirements'));
  if(job.has_description){
   const details=node('details','offer-description');
   const description=node('p','','Loading description…');
   details.open=expandedOffers.has(offer.id);
   details.append(node('summary','','Job description'),description);
   const load=async()=>{
    if(!details.open){expandedOffers.delete(offer.id);return;}
    expandedOffers.add(offer.id);
    const key=offer.id+':'+offer.last_seen;
    try{
     if(!offerDescriptions.has(key)){
      const result=await api('/api/offers/'+encodeURIComponent(offer.id)+'/description');
      offerDescriptions.set(key,result.description);
     }
     description.textContent=offerDescriptions.get(key);
    }catch(error){description.textContent=error.message;}
   };
   details.addEventListener('toggle',load);
   if(details.open)load();
   card.append(details);
  }
  const footer=node('div','offer-card-footer');footer.append(node('small','offer-source',job.source.startsWith('official:')?'Employer careers':sourceName(job.source)));
  const posting=postings[job.id],official=job.source.startsWith('official:')?url:posting?.url&&sourceLink(posting.url);
  if(official){const link=node('a','primary offer-apply','Employer posting ↗');link.href=official.href;link.target='_blank';link.rel='noopener noreferrer';footer.append(link);}
  if(url&&url.href!==official?.href){const link=node('a',official?'text-button':'primary offer-apply','View listing ↗');link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';link.setAttribute('aria-label','View '+job.title+' at '+job.company);footer.append(link);}else if(!official)footer.append(node('span','muted','Link unavailable'));
  if(official && posting && !artifact('shortlist')?.job_ids.includes(job.id) && !new URL(official).hostname.endsWith('.myworkdayjobs.com') && new URL(official).hostname!=='jobs.ashbyhq.com')footer.append(node('span','muted','Employer form not supported for autofill'));
  if(posting && !official)footer.append(node('span','muted',posting.status==='official_portal_unavailable'?'Employer portal unavailable':'Official posting unverified'));
  card.append(footer,node('p','offer-seen','Seen '+relativeTime(offer.last_seen)+' · Confirm availability on the source site.'));root.append(card);
 }
}
function renderApplicationQueue(){
 const root=$('#pool-applications'),key=JSON.stringify([offerData.applications,offerData.offers.map(o=>[o.payload.id,o.payload.title,o.payload.company])]);if(key===applicationSignature)return;applicationSignature=key;root.replaceChildren();
 if(!offerData.applications.length){const box=node('div','offers-empty');box.append(node('h2','','No applications to track yet'),node('p','','Applications appear here when CareerPilot needs an eligibility answer or starts preparing a form.'));const button=node('button','primary','Browse jobs →');button.onclick=()=>tab('search');box.append(button);root.append(box);}
 const filter=document.createElement('select');
 filter.setAttribute('aria-label','Filter applications');
 const saved=sessionStorage.getItem('cp_application_filter')||'all';
 for(const [value,label] of [['all','All roles'],['submitted','Submitted'],['ready','Filled'],['attention','Needs attention'],['processing','Processing'],['low_fit','Low fit'],['unsupported_form','Unsupported forms']]){
  const option=document.createElement('option');option.value=value;option.textContent=label;filter.append(option);
 }
 filter.value=saved;root.append(filter);
 filter.onchange=()=>{sessionStorage.setItem('cp_application_filter',filter.value);applicationSignature='';renderApplicationQueue();};
 const visible=offerData.applications.filter(application=>{
  if(saved==='all')return true;
  if(saved==='attention')return ['needs_input','eligibility_input','uncertain','assessment_failed'].includes(application.status);
  if(saved==='processing')return ['discovered','queued','checking','resuming','reassessing','retry_scheduled','awaiting_reassessment'].includes(application.status);
  return application.status===saved;
 });
 if(offerData.applications.length&&!visible.length)root.append(node('p','muted','No roles match this filter.'));
 for(const application of visible){
  const job=offerData.offers.find(o=>o.payload.id===application.job_id)?.payload,row=node('article','application-progress');
  const info=node('div','');info.append(node('strong','',job?job.title:'Application'),node('small','',job?.company||'Selected job'));
  const result=application.result;
  if(application.score!=null)info.append(node('small','','Fit score '+application.score+'/100'));
  if(result.progress_message)info.append(node('small','',result.progress_message));
  if(application.status==='submitted'){
   const time=result.submitted_at?new Date(result.submitted_at*1000).toLocaleString():'';
   info.append(node('small','',time?'Employer confirmed · '+time:'Employer confirmed receipt'));
   if(result.receipt_text)info.append(node('small','',result.receipt_text));
  }
  if(application.status==='uncertain')info.append(node('small','','CareerPilot could not verify the employer’s confirmation. Check the employer site before trying again.'));
  if(application.history?.length){
   const history=node('details',''),summary=node('summary','','Progress history');
   history.append(summary);
   const labels={discovered:'Discovered',reassessing:'Ranking',retry_scheduled:'Ranking retry scheduled',assessment_failed:'Assessment interrupted',low_fit:'Low fit',eligibility_input:'Eligibility question',unsupported_form:'Unsupported form',not_queued:'Ranked · awaiting scheduling',listing_unavailable:'Listing unavailable',signing_in:'Signing in',email_verification:'Verifying employer email',queued:'Queued to fill',checking:'Processing application',resuming:'Prioritized to resume',ready:'Filled',needs_input:'Needs your input',submitted:'Submitted',uncertain:'Submission unconfirmed'};
   for(const event of application.history)history.append(node('small','',
    new Date(event.created*1000).toLocaleString()+' · '+(labels[event.status]||event.status)));
   info.append(history);
  }
  row.append(info,node('span','pill',({needs_input:'Needs your input',checking:'Checking job',resuming:'Resuming next',queued:'Queued',ready:'Prepared · not submitted',expired:'Job closed',submitted:'Submitted',uncertain:'Submission unconfirmed',eligibility_input:'Eligibility question',awaiting_reassessment:'Awaiting reassessment',reassessing:'Reassessing',assessment_failed:'Assessment interrupted',not_queued:'Not queued',listing_unavailable:'Listing unavailable'})[application.status]||application.status.replaceAll('_',' ')));
  if(application.result.session_id&&!application.result.parked){const button=node('button','secondary','Continue application');button.onclick=async()=>{try{const form=await api('/api/browser/continue','POST',{run_id:application.run_id,session_id:application.result.session_id});browserSession=form.session_id;browserRun=application.run_id;rememberBrowserSession();renderBrowserForm(form);tab('browser');}catch(error){toast(error.message);await refreshOfferPool();}};row.append(button);}
  else if(job){const url=sourceLink(job.url);if(url){const link=node('a','text-button','Open job ↗');link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';row.append(link);}}
  root.append(row);
 }
}
for(const id of ['offers-query','offers-source','offers-status','offers-sort'])$('#'+id).addEventListener(id==='offers-query'?'input':'change',()=>{visibleOffers=12;renderOffers();});
$('#offers-more').onclick=()=>{visibleOffers+=12;renderOffers();};
$('#offers-refresh').onclick=refreshOfferPool;
$('#collection-toggle').onclick=async event=>{if(!workspaceState)return;const button=event.currentTarget;button.disabled=true;try{await api('/api/workspace','PUT',{...workspaceState.payload,collection_enabled:!workspaceState.payload.collection_enabled});await refreshOfferPool();}catch(error){toast(error.message);}finally{button.disabled=!workspaceState;}};
document.addEventListener('DOMContentLoaded',refreshOfferPool);
setInterval(refreshOfferPool,15000);

$('#filters-toggle').onclick=()=>{const open=$('.offers-controls').classList.toggle('filters-open');$('#filters-toggle').setAttribute('aria-expanded',String(open));};
