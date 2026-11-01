// Values are always rendered as text; employer labels cannot inject markup.
let browserSession=null, browserRun=null, browserSnapshot=null, browserPrepared=null, browserApproval=null;
function clearBrowserApproval(){browserPrepared=null;browserApproval=null;$('#browser-approve').disabled=true;$('#browser-submit').disabled=true;$('#browser-review').replaceChildren();}
function renderBrowserForm(value){
 browserSnapshot=value;clearBrowserApproval();
 $('#browser-status').textContent=value.status+' '+(value.handoff||'')+' '+(value.findings||[]).map(f=>f.label||f.message||f.code).join('; ');
 const parent=$('#browser-fields');parent.replaceChildren();
 for(const field of value.fields||[]){
  if(field.type==='password'){const note=document.createElement('p');note.textContent='Complete login manually in the headed browser, then refresh this form.';parent.append(note);continue;}
  const label=document.createElement('label');label.textContent=field.label||field.key;
  const input=document.createElement(field.type==='select'?'select':field.type==='textarea'?'textarea':'input');
  input.dataset.field=field.key;input.dataset.fieldType=field.type;
  if(field.type==='select'){for(const option of field.options){const el=document.createElement('option');el.value=option.value;el.textContent=option.label;input.append(el);}}
  else if(field.type!=='textarea')input.type=['checkbox','radio','file','email','tel','url','number','date'].includes(field.type)?field.type:'text';
  if(field.type==='file'){
   input.accept='.pdf,.docx';input.addEventListener('change',async()=>{try{
    const file=input.files[0];if(!file)return;if(file.size>2000000)throw Error('Choose a PDF/DOCX under 2 MB');
    const encoded=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=reject;r.readAsDataURL(file);});
    const ref=await api('/api/browser/documents/upload','POST',{run_id:browserRun,filename:file.name,content_base64:encoded});
    const result=await api('/api/browser/upload','POST',{run_id:browserRun,session_id:browserSession,schema_hash:browserSnapshot.schema_hash,field_key:field.key,artifact_ref:ref});renderBrowserForm(result);
   }catch(error){toast(error.message);}});
  }else if(['checkbox','radio'].includes(field.type))input.checked=field.value;
  else input.value=field.value||'';
  input.disabled=field.disabled;input.addEventListener('input',clearBrowserApproval);label.append(input);parent.append(label);
 }
}
document.addEventListener('click',async event=>{
 const button=event.target.closest('button[id^="browser-"]');if(!button)return;
 button.disabled=true;
 try{
  if(button.id==='browser-open'){
   if(!currentId)throw Error('Select a saved search run first');
   if(browserSession)throw Error('Close the current browser session first');
   browserRun=currentId;const value=await api('/api/browser/open','POST',{run_id:browserRun,url:$('#browser-url').value});browserSession=value.session_id;renderBrowserForm(value);return;
  }
  if(!browserSession)throw Error('Open an application page first');
  const body={run_id:browserRun,session_id:browserSession};
  if(button.id==='browser-fill'){
   const answers={};for(const input of $('#browser-fields').querySelectorAll('[data-field]')){if(input.disabled||input.dataset.fieldType==='file')continue;answers[input.dataset.field]=['checkbox','radio'].includes(input.dataset.fieldType)?input.checked:input.value;}
   renderBrowserForm(await api('/api/browser/fill','POST',{...body,schema_hash:browserSnapshot.schema_hash,answers}));
  }else if(['browser-inspect','browser-next','browser-start'].includes(button.id))renderBrowserForm(await api('/api/browser/'+({'browser-inspect':'inspect','browser-next':'advance','browser-start':'start'}[button.id]),'POST',body));
  else if(button.id==='browser-prepare'){
   const value=await api('/api/browser/prepare','POST',body);if(!value.snapshot_ref){renderBrowserForm(value);return;}
   browserPrepared=value;browserApproval=null;const pre=document.createElement('pre');pre.textContent=JSON.stringify(value.payload,null,2);$('#browser-review').replaceChildren(pre);$('#browser-approve').disabled=false;$('#browser-submit').disabled=true;
  }else if(button.id==='browser-approve'){
   if(!browserPrepared)throw Error('Review the current payload first');
   browserApproval=await api('/api/browser/approve','POST',{run_id:browserRun,snapshot_ref:browserPrepared.snapshot_ref});$('#browser-submit').disabled=false;toast('Exact browser payload approved for 15 minutes');
  }else if(button.id==='browser-submit'){
   if(!browserApproval)throw Error('Approve the reviewed payload first');
   const result=await api('/api/browser/submit','POST',{...body,approval_id:browserApproval.approval_id});$('#browser-status').textContent=result.status;clearBrowserApproval();
  }else if(button.id==='browser-close'){
   await api('/api/browser/close','POST',body);browserSession=null;browserRun=null;clearBrowserApproval();$('#browser-fields').replaceChildren();$('#browser-status').textContent='Session closed';
  }
 }catch(error){toast(error.message);}finally{
  if(button.id==='browser-approve')button.disabled=!browserPrepared;
  else if(button.id==='browser-submit')button.disabled=!browserApproval;
  else button.disabled=false;
 }
});
