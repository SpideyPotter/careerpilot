// Durable handoffs stay visible after a refresh; answers never create submission approval.
let attentionLoaded=false;
let notificationRefresh=null;
const attentionRefreshError=$('#attention-refresh-error');
const seenAttention=new Set();
const questionDrafts=new Map();
window.addEventListener('beforeunload',event=>{if(questionDrafts.size){event.preventDefault();event.returnValue='';}});
let attentionExpanded=sessionStorage.getItem('cp_attention')==='1';
function setAttentionPanel(){const count=Number($('#attention-count').dataset.count||0);$('#attention').hidden=!count||!attentionExpanded;$('#attention-toggle').setAttribute('aria-expanded',String(attentionExpanded));$('#attention-toggle').textContent=attentionExpanded?'Hide questions':'Review questions';sessionStorage.setItem('cp_attention',attentionExpanded?'1':'0');}
function collapseAttention(){attentionExpanded=false;setAttentionPanel();}
$('#attention-toggle').onclick=()=>{attentionExpanded=!attentionExpanded;setAttentionPanel();};
function answerableNotice(item){
 return item.code==='eligibility_answer_missing' ||
  (item.code==='required_answer_missing' && !['file','password'].includes(item.context?.type));
}
function answerGroupKey(item){
 return JSON.stringify([item.run_id,item.session_id,item.context?.schema_hash,item.context?.url]);
}
function employerLabel(item){
 if(item.context?.company)return item.context.company;
 const host=sourceLink(item.context?.url)?.hostname.split('.')[0];
 return {statestreet:'State Street',crowe:'Crowe'}[host] || (host ? host.replaceAll('-',' ') : 'Employer');
}
function renderAnswerGroup(root, group, container){
 const card=node('article','attention-item');
 card.append(node('h3','attention-question',employerLabel(group[0])+' · '+group.length+' '+(group.length===1?'question':'questions')));
 const form=node('form','attention-answer-group');
 const fields=[];
 for(const item of group){
  const context=item.context||{};
  const label=node('label','',context.label||item.question);
  const choice=['select','checkbox','radio'].includes(context.type);
  const input=document.createElement(choice?'select':context.type==='textarea'?'textarea':'input');
  input.required=true;
  if(choice){
   const options=['checkbox','radio'].includes(context.type)?[{value:'Yes',label:'Yes'},{value:'No',label:'No'}]:context.options||[];
   for(const option of [{value:'',label:'Choose an answer'},...options]){
    const entry=document.createElement('option');entry.value=option.value;entry.textContent=option.label;input.append(entry);
   }
  }else{
   if(input.tagName==='INPUT')input.type=['tel','email','number','date','url'].includes(context.type)?context.type:'text';
   else input.rows=3;
   input.maxLength=10000;
  }
  const draft=questionDrafts.get(item.id);
  input.value=draft?.answer||'';
  label.append(input);
  const row=node('div','attention-answer-field');row.append(label);
  if(context.help)row.append(node('p','muted',context.help));
  const remember=document.createElement('input');remember.type='checkbox';remember.checked=!!draft?.remember;
  if(context.reusable_question_id){
   const reusable=node('label','checkbox');reusable.append(remember,node('span','','Remember this answer'));row.append(reusable);
  }
  const saveDraft=()=>questionDrafts.set(item.id,{answer:input.value,remember:remember.checked});
  input.addEventListener('input',saveDraft);remember.addEventListener('change',saveDraft);
  form.append(row);fields.push({item,input,remember});
 }
 const send=node('button','primary',group.length===1?'Submit answer':'Submit all answers');send.type='submit';
 const status=node('p','inline-error');status.setAttribute('role','status');status.hidden=true;
 form.append(status,send);
 form.onsubmit=async event=>{
  event.preventDefault();send.disabled=true;status.hidden=true;
  try{
   const answers=Object.fromEntries(fields.map(({item,input,remember})=>[item.id,{answer:input.value,remember:remember.checked}]));
   const result=await api('/api/notifications/'+encodeURIComponent(group[0].id)+'/answers','POST',{answers});
   if(result.form&&browserSession===result.session_id)renderBrowserForm(result.form);
   for(const item of group)questionDrafts.delete(item.id);
   toast(result.status==='reassessment_scheduled'?'Answers saved. CareerPilot will reassess your eligibility.'
    :result.form?'Answers filled and checked.':'Answers saved. This application is next in line.');
   if(root.contains(document.activeElement))document.activeElement.blur();
   await refreshNotifications();
  }catch(error){status.textContent=error.message;status.hidden=false;}
  finally{send.disabled=false;}
 };
 card.append(form);container.append(card);
}
async function refreshNotifications(){
 if(notificationRefresh)return notificationRefresh;
 notificationRefresh=loadNotifications();
 try{return await notificationRefresh;}
 finally{notificationRefresh=null;}
}
async function loadNotifications(){
 let data;
 try{
  data=await api('/api/notifications');
 }catch(error){
  if(signedIn&&error.status!==401)attentionRefreshError.hidden=false;
  return;
 }
 try{
  const items=data.notifications,root=$('#attention-list');
  const count=items.length;$('#attention-banner').hidden=!count;$('#attention-banner-count').textContent=count+' '+(count===1?'question':'questions');$('#stat-attention').textContent=count;$('#attention-count').dataset.count=count;
  if(activeTab==='browser'&&items.some(item=>!seenAttention.has(item.id)))attentionExpanded=true;
  setAttentionPanel();
  // Do not replace an answer the user is currently typing.
  if(root.contains(document.activeElement)){attentionRefreshError.hidden=true;return;}
  const next=document.createDocumentFragment();
  for(const id of questionDrafts.keys())if(!items.some(item=>item.id===id))questionDrafts.delete(id);
  const groups=new Map();
  for(const item of items){
   if(attentionLoaded&&!seenAttention.has(item.id))toast('Your application needs your input: '+item.question);
   seenAttention.add(item.id);
   if(answerableNotice(item)){
    const key=answerGroupKey(item);
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(item);
   }
  }
  for(const group of groups.values())renderAnswerGroup(root,group.reverse(),next);
  for(const item of items.filter(item=>!answerableNotice(item))){
   const card=node('article','attention-item');card.dataset.notification=item.id;
   card.append(node('h3','attention-question',employerLabel(item)));
   card.append(node('p','',item.question));
   const context=item.context||{},actions=node('div','application-actions');
   if(context.help)card.append(node('p','muted',context.help));
   if(item.code==='login_required'&&item.session_id){
    const signIn=node('button','primary','Sign in to Workday');
    signIn.onclick=()=>openEmployerLogin(item.id);
    actions.append(signIn);
   }
   if(item.session_id && item.code!=='login_required'&&!item.parked){
    const review=node('button','secondary','Review application');review.onclick=async()=>{try{
     if(browserSession===item.session_id&&browserSnapshot){tab('browser');return;}
     const form=await api('/api/browser/continue','POST',{run_id:item.run_id,session_id:item.session_id});
     browserSession=form.session_id;browserRun=item.run_id;rememberBrowserSession();renderBrowserForm(form);tab('browser');
    }catch(error){toast(error.message);}};actions.append(review);
   }
   const url=sourceLink(context.url);
   if(url){const link=node('a','secondary','Open employer page ↗');link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';actions.append(link);}
   const dismiss=node('button','text-button','Dismiss notice');dismiss.onclick=async()=>{try{await api('/api/notifications/'+item.id+'/acknowledge','POST',{});questionDrafts.delete(item.id);if(root.contains(document.activeElement))document.activeElement.blur();await refreshNotifications();}catch(error){toast(error.message);}};actions.append(dismiss);
   card.append(actions);next.append(card);
  }
  root.replaceChildren(next);$('#attention-count').textContent='('+items.length+')';
  attentionRefreshError.hidden=true;
  attentionLoaded=true;
 }catch(error){
  console.error('Application notifications could not render',error);
  if(signedIn)attentionRefreshError.hidden=false;
 }
}
$('#attention-retry').onclick=refreshNotifications;
window.addEventListener('online',refreshNotifications);
refreshNotifications();
setInterval(refreshNotifications,15000);

const employerLogin = $('#employer-login');
const employerScreen = $('#employer-login-screen');
const employerKeyboard = $('#employer-login-keyboard');
const employerResume = $('#employer-login-resume');
const employerStatus = $('#employer-login-status');
const employerUseSaved = $('#employer-login-use-saved');
const employerCreate = $('#employer-login-create');
let employerNotice = null;
let employerBusy = false;
let employerSequence = Promise.resolve();
let employerText = '';
let employerTextTimer;
let employerPending = 0;
let employerGeneration = 0;


async function employerAction(action, details = {}) {
 const selected = employerNotice;
 if(!selected) return;
 employerBusy = true;
 try {
  const result = await api('/api/notifications/'+encodeURIComponent(selected)+'/login-handoff', 'POST', {action,...details});
  if(employerNotice !== selected || !employerLogin.open) return;
  employerNotice = result.notification_id;
  if(result.status==='typed')return;
  if(result.status==='pasted'){
   employerStatus.textContent='Pasted into the selected Workday field.';
   return;
  }
  if(result.status === 'resuming'){
   employerLogin.close();
   toast('Signed in. This application is next in line.');
   await refreshNotifications();
   await refreshOfferPool();
   return;
  }
  const ready = result.status === 'ready_to_resume';
  employerResume.disabled = !ready;
  employerUseSaved.hidden = !result.can_use_saved;
  employerCreate.hidden = !result.can_create_account;
  employerScreen.hidden = !result.frame;
  $('#employer-login-scroll').hidden = !result.frame;
  employerKeyboard.disabled = ready;
  if(result.frame) employerScreen.src = 'data:image/jpeg;base64,'+result.frame;
  employerStatus.textContent = ready ? 'Workday application is open. Select Resume application.'
   : result.status === 'loading' ? (result.login_message || 'Waiting for the employer page…')
   : result.login_message || 'Click a Workday field, then type or paste in the keyboard box.';
 } catch(error) {
  if(employerLogin.open) employerStatus.textContent = error.message;
 } finally {
  employerBusy = false;
 }
}

function queueEmployerAction(action, details) {
 const generation=employerGeneration;
 employerPending++;
 employerSequence=employerSequence.then(()=>{
  if(generation===employerGeneration)return employerAction(action,details);
 }).finally(()=>employerPending--);
}

function flushEmployerText() {
 clearTimeout(employerTextTimer);
 if(!employerText)return;
 const text=employerText;
 employerText='';
 queueEmployerAction('text',{text});
}

function sendEmployerAction(action, details) {
 flushEmployerText();
 queueEmployerAction(action,details);
}

function openEmployerLogin(id) {
 employerGeneration++;
 employerNotice = id;
 employerScreen.hidden = true;
 $('#employer-login-scroll').hidden = true;
 employerResume.disabled = true;
 employerUseSaved.hidden = true;
 employerCreate.hidden = true;
 employerStatus.textContent = 'Opening the employer browser…';
 if(!employerLogin.open) employerLogin.showModal();
 sendEmployerAction('frame');
}

employerScreen.addEventListener('click', event => {
 const bounds = employerScreen.getBoundingClientRect();
 sendEmployerAction('click', {
  x:(event.clientX-bounds.left)*employerScreen.naturalWidth/bounds.width,
  y:(event.clientY-bounds.top)*employerScreen.naturalHeight/bounds.height,
 });
 employerKeyboard.focus();
});
employerScreen.addEventListener('wheel', event => {
 event.preventDefault();
 if(!employerBusy)sendEmployerAction('scroll',{delta:Math.max(-1000,Math.min(1000,event.deltaY))});
},{passive:false});
$('#employer-scroll-up').onclick=()=>sendEmployerAction('scroll',{delta:-470});
$('#employer-scroll-down').onclick=()=>sendEmployerAction('scroll',{delta:470});
employerKeyboard.addEventListener('paste', event => {
 event.preventDefault();
 if(!event.isTrusted || !employerLogin.open || employerScreen.hidden)return;
 const text=event.clipboardData?.getData('text/plain')||'';
 if(!text)return;
 if(text.length>512){
  employerStatus.textContent='That clipboard entry is too long for one Workday field.';
  return;
 }
 sendEmployerAction('paste',{text});
});
employerKeyboard.addEventListener('beforeinput', event => {
 event.preventDefault();
 if(event.inputType==='insertText' && event.data){
  if(employerText.length+event.data.length>512)flushEmployerText();
  employerText+=event.data.slice(0,512);
  clearTimeout(employerTextTimer);
  employerTextTimer=setTimeout(flushEmployerText,140);
 }
 if(event.inputType==='deleteContentBackward')sendEmployerAction('key',{key:'Backspace'});
});
employerKeyboard.addEventListener('input', () => { employerKeyboard.value=''; });
employerKeyboard.addEventListener('keydown', event => {
 const keys=['Tab','Backspace','Delete','Enter','ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Home','End'];
 if(!keys.includes(event.key))return;
 event.preventDefault();
 sendEmployerAction('key',{key:event.key==='Tab'&&event.shiftKey?'Shift+Tab':event.key});
});
employerResume.onclick=()=>sendEmployerAction('resume');
employerUseSaved.onclick=()=>sendEmployerAction('use_saved');
employerCreate.onclick=()=>{
 if(window.confirm('Create an account on this employer’s Workday site using your saved profile email and a generated password?')){
  employerCreate.hidden=true;
  employerStatus.textContent='Sending the account request to Workday…';
  sendEmployerAction('create_account');
 }
};
$('#employer-login-close').onclick=()=>employerLogin.close();
employerLogin.addEventListener('close',()=>{
 employerGeneration++;
 employerNotice=null;
 clearTimeout(employerTextTimer);
 employerText='';
 employerScreen.removeAttribute('src');
 employerKeyboard.value='';
});
setInterval(()=>{if(employerLogin.open&&!employerBusy&&!employerPending&&!employerText&&employerResume.disabled)sendEmployerAction('frame');},2500);
