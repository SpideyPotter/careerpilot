// Employer text is rendered as text, never HTML. Approval still binds the server snapshot.
let browserSession=null,browserRun=null,browserSnapshot=null,browserPrepared=null,browserApproval=null,browserTerminal=false,browserSubmissionEnabled=false,browserBusy=false;
const browserEdits=new Map();
function editKey(schema,field){return JSON.stringify([browserSession,schema,field.key,field.label,field.type]);}
function rememberBrowserSession(){if(browserSession)sessionStorage.setItem('cp_browser',JSON.stringify({run_id:browserRun,session_id:browserSession}));else sessionStorage.removeItem('cp_browser');}
window.addEventListener('beforeunload',event=>{if(browserEdits.size){event.preventDefault();event.returnValue='';}});
function syncBrowserControls(){
 const active=!!browserSession&&!browserTerminal&&!browserBusy,fields=browserSnapshot?.fields||[],blocked=(browserSnapshot?.findings||[]).some(f=>['login_required','captcha','unsupported_field','unlabeled_field'].includes(f.code));
 $('.browser-panel').setAttribute('aria-busy',String(browserBusy));$('#browser-fields').inert=browserBusy;$('#browser-open').disabled=!!browserSession||browserBusy;$('#browser-url').readOnly=!!browserSession;$('#browser-run').disabled=!!browserSession;
 if(browserRun)$('#browser-run').value=browserRun;$('#browser-close').disabled=!browserSession||browserBusy;$('#browser-inspect').disabled=!active;
 $('#browser-start').hidden=!browserSession||fields.length>0;$('#browser-start').disabled=!active;
 $('#browser-fill').disabled=!active||!fields.length||blocked;
 const complete=fields.length>0&&fields.every(field=>{if(!field.required||field.disabled)return true;if(field.type==='file')return !!field.value?.length;const input=$('#browser-fields').querySelector('[data-field="'+field.key+'"]');if(field.type==='radio'&&field.group)return fields.filter(f=>f.type==='radio'&&f.group===field.group).some(f=>$('#browser-fields').querySelector('[data-field="'+f.key+'"]')?.checked);return ['checkbox','radio'].includes(field.type)?!!input?.checked:!!input?.value.trim();});
 $('#browser-next').hidden=!browserSession||browserSnapshot?.can_advance===false;$('#browser-next').disabled=!active||!complete||blocked;
 $('#browser-prepare').hidden=!browserSession||browserSnapshot?.can_submit===false;$('#browser-prepare').disabled=!active||!complete||blocked;
 $('#browser-approval-actions').hidden=!browserPrepared;
 $('#browser-approve').disabled=!browserPrepared||!active;$('#browser-submit').disabled=!browserApproval||!active||!browserSubmissionEnabled;
}
function clearBrowserApproval(){browserPrepared=null;browserApproval=null;$('#browser-review').replaceChildren();syncBrowserControls();}
function browserAnswers(){const answers={};for(const input of $('#browser-fields').querySelectorAll('[data-field]')){if(input.disabled||input.dataset.fieldType==='file')continue;answers[input.dataset.field]=['checkbox','radio'].includes(input.dataset.fieldType)?input.checked:input.value;}return answers;}
function renderBrowserForm(value){
 browserSnapshot=value;browserTerminal=false;clearBrowserApproval();rememberBrowserSession();
 const missing=(value.findings||[]).filter(f=>f.code==='required_answer_missing');
 $('#browser-status').textContent=value.handoff||((value.findings||[]).some(f=>f.code==='login_required')?'Sign in in the employer browser, then refresh the form.':missing.length?missing.length+' required '+(missing.length===1?'answer is':'answers are')+' still needed.':value.status==='ready'?'Answers saved and checked. '+(value.can_submit?'Review your answers before approval.':'Continue to the next step.'):'Review the highlighted employer questions.');
 $('#browser-status').dataset.state=value.status;
 const parent=$('#browser-fields');parent.replaceChildren();
 for(const field of value.fields||[]){
  if(field.type==='password'){parent.append(node('p','inline-error','Complete login manually in the employer browser. Passwords are not accepted here.'));continue;}
  const label=node('label',['checkbox','radio'].includes(field.type)?'checkbox':'',field.label||field.key),input=document.createElement(field.type==='select'?'select':field.type==='textarea'?'textarea':'input');
  input.dataset.field=field.key;input.dataset.fieldType=field.type;if(field.type==='radio'&&field.group)input.name='employer-'+field.group;input.setAttribute('aria-required',String(field.required));
  if(field.type==='select'){for(const option of field.options){const entry=document.createElement('option');entry.value=option.value;entry.textContent=option.label;input.append(entry);}}
  else if(field.type!=='textarea')input.type=['checkbox','radio','file','email','tel','url','number','date'].includes(field.type)?field.type:'text';
  if(field.type==='file'){
   input.accept='.pdf,.docx';if(field.value?.length)label.append(node('small','attachment-note','Attached: '+field.value.join(', ')));
   input.addEventListener('change',async()=>{const file=input.files[0];if(!file)return;input.disabled=true;browserBusy=true;clearBrowserApproval();
    try{
     if(file.size>2000000)throw Error('Choose a PDF or DOCX under 2 MB.');
     $('#browser-status').textContent='Saving your answers and uploading your resume…';
     const body={run_id:browserRun,session_id:browserSession};
     // Save the current visible edits first so an upload cannot erase them.
     const saved=await api('/api/browser/fill','POST',{...body,schema_hash:browserSnapshot.schema_hash,answers:browserAnswers()});
     renderBrowserForm(saved);if(saved.mapping_invalidated)throw Error('The employer added or changed a question. Review the new form before uploading.');
     const current=saved.fields.find(f=>f.key===field.key&&f.label===field.label&&f.type==='file');if(!current)throw Error('The upload field changed. Refresh the form and choose your file again.');
     const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);});
     const ref=await api('/api/browser/documents/upload','POST',{run_id:browserRun,filename:file.name,content_base64:encoded});
     renderBrowserForm(await api('/api/browser/upload','POST',{...body,schema_hash:saved.schema_hash,field_key:field.key,artifact_ref:ref}));toast('Resume attached. Your typed answers were kept.');
    }catch(error){$('#browser-status').textContent=error.message;toast(error.message);refreshNotifications();}finally{input.disabled=false;browserBusy=false;syncBrowserControls();}
   });
  }else{
   const key=editKey(value.schema_hash,field);if(browserEdits.has(key)&&browserEdits.get(key)===field.value)browserEdits.delete(key);
   const edited=browserEdits.has(key)?browserEdits.get(key):field.value;
   if(['checkbox','radio'].includes(field.type))input.checked=edited;else input.value=edited??'';
   input.addEventListener('input',()=>browserEdits.set(key,['checkbox','radio'].includes(field.type)?input.checked:input.value));
  }
  input.disabled=field.disabled;input.addEventListener('input',clearBrowserApproval);label.append(input);parent.append(label);
 }
 syncBrowserControls();if(typeof refreshNotifications==='function')refreshNotifications();
}
function renderBrowserReview(value){
 const parent=$('#browser-review');parent.replaceChildren();const box=node('section','review-summary');box.append(node('h2','','Review your application'));
 const link=sourceLink(value.payload.destination);box.append(node('p','muted','Destination: '+(link?.hostname||'Employer form')+'. Check each answer and attachment before approving.'));
 const steps=[...(value.payload.steps||[]),value.payload.form];
 for(const [index,step] of steps.entries()){
  if(steps.length>1)box.append(node('h3','','Step '+(index+1)));
  const list=node('dl','review-fields');for(const field of step.fields||[]){if(field.type==='password'||field.disabled)continue;const answer=field.type==='select'?field.options.find(o=>o.value===field.value)?.label||field.value:typeof field.value==='boolean'?(field.value?'Yes':'No'):Array.isArray(field.value)?field.value.join(', '):field.value;list.append(node('dt','',field.label||'Employer question'),node('dd','',String(answer||'Not supplied')));}box.append(list);
 }
 box.append(node('p','review-note','Editing any answer clears approval. Approval is valid for 15 minutes.'));
 const details=node('details','technical-details');details.append(node('summary','','Technical snapshot'));const pre=node('pre','',JSON.stringify(value.payload,null,2));details.append(pre);box.append(details);parent.append(box);
}
$('#browser-run').addEventListener('change',async event=>{if(browserSession)return;currentId=event.target.value;await refresh();});
document.addEventListener('click',async event=>{
 const button=event.target.closest('button[id^="browser-"]');if(!button)return;if(browserBusy)return;browserBusy=true;button.disabled=true;syncBrowserControls();
 try{
  if(button.id==='browser-open'){
   if(!currentId)throw Error('Save a profile and wait for an assessment before opening an application.');
   const url=$('#browser-url').value.trim();
   const postings=artifact('official-postings')||{};
   const job=artifact('jobs')?.jobs.find(entry=>postings[entry.id]?.url===url);
   if(!job)throw Error('Choose an assessment containing this verified employer posting link.');
   const match=artifact('matches')?.matches.find(entry=>entry.job_id===job.id);
   if(!match)throw Error('Wait for this job to finish assessment.');
   browserRun=currentId;const value=await api('/api/browser/open','POST',{run_id:browserRun,url});browserSession=value.session_id;renderBrowserForm(value);return;
  }
  if(!browserSession)throw Error('Open an employer job URL first.');const body={run_id:browserRun,session_id:browserSession};
  if(button.id==='browser-fill')renderBrowserForm(await api('/api/browser/fill','POST',{...body,schema_hash:browserSnapshot.schema_hash,answers:browserAnswers()}));
  else if(button.id==='browser-next'){const saved=await api('/api/browser/fill','POST',{...body,schema_hash:browserSnapshot.schema_hash,answers:browserAnswers()});renderBrowserForm(saved);if(saved.status==='ready'&&!saved.mapping_invalidated)renderBrowserForm(await api('/api/browser/advance','POST',body));}
  else if(['browser-inspect','browser-start'].includes(button.id))renderBrowserForm(await api('/api/browser/'+({'browser-inspect':'inspect','browser-next':'advance','browser-start':'start'}[button.id]),'POST',body));
  else if(button.id==='browser-prepare'){
   const saved=await api('/api/browser/fill','POST',{...body,schema_hash:browserSnapshot.schema_hash,answers:browserAnswers()});renderBrowserForm(saved);if(saved.status!=='ready'||saved.mapping_invalidated)return;
   const value=await api('/api/browser/prepare','POST',body);if(!value.snapshot_ref){renderBrowserForm(value);return;}
   browserPrepared=value;browserApproval=null;renderBrowserReview(value);$('#browser-review').scrollIntoView({behavior:'smooth',block:'start'});
  }else if(button.id==='browser-approve'){
   if(!browserPrepared)throw Error('Review the answers first.');browserApproval=await api('/api/browser/approve','POST',{run_id:browserRun,snapshot_ref:browserPrepared.snapshot_ref});toast('Answers approved. '+(browserSubmissionEnabled?'You can submit this exact application.':'Sending is disabled in this workspace.'));
  }else if(button.id==='browser-submit'){
   if(!browserApproval)throw Error('Approve the reviewed answers first.');const result=await api('/api/browser/submit','POST',{...body,approval_id:browserApproval.approval_id});
   browserTerminal=true;clearBrowserApproval();$('#browser-status').textContent=result.status==='submitted'?'Application submitted. Confirmation: '+result.receipt_text:'Submission could not be confirmed. Check the employer confirmation before taking any further action.';$('#browser-status').dataset.state=result.status;
   if(result.status==='submitted')sessionStorage.removeItem('cp_browser');refreshNotifications();
  }else if(button.id==='browser-close'){
   await api('/api/browser/close','POST',body);browserSession=null;browserRun=null;browserSnapshot=null;browserTerminal=false;browserEdits.clear();rememberBrowserSession();clearBrowserApproval();$('#browser-fields').replaceChildren();$('#browser-status').textContent='Session closed. You can open another application.';
  }
 }catch(error){toast(error.message);$('#browser-status').textContent=error.message;refreshNotifications();}finally{browserBusy=false;syncBrowserControls();}
});
document.addEventListener('DOMContentLoaded',async()=>{
 try{const health=await api('/api/health');browserSubmissionEnabled=health.browser_submission_enabled===true;$('#submission-mode').textContent=browserSubmissionEnabled?'Approval required':'Preparation only · sending disabled';}catch(error){$('#submission-mode').textContent='Submission settings unavailable';}
 await restoreBrowserSession();syncBrowserControls();
});
async function restoreBrowserSession(){
 if(browserSession)return;
 try{const saved=JSON.parse(sessionStorage.getItem('cp_browser')||'null');if(saved){const form=await api('/api/browser/inspect','POST',saved);browserSession=saved.session_id;browserRun=saved.run_id;$('#browser-url').value=form.url;renderBrowserForm(form);}}
 catch(error){if(error.status===401){$('#browser-status').textContent='Sign in to resume your application.';return;}sessionStorage.removeItem('cp_browser');$('#browser-status').textContent='Your previous session ended. Open the employer job URL to continue.';}
 syncBrowserControls();
}
window.addEventListener('workspace-unlocked',restoreBrowserSession);
