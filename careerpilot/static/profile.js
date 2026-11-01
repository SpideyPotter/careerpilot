// Profile presentation and edit state. Personal drafts are not copied into browser storage.
const profileForm=$('#profile-form');
let profileDirty=false;
const profileStatus=document.createElement('div');profileStatus.id='profile-status';profileStatus.className='profile-status';profileStatus.setAttribute('role','status');profileStatus.setAttribute('aria-live','polite');
profileForm.before(profileStatus);
const groups=[['1','Your details','Check the facts extracted from your resume.',['name','email','skills','experience_years']],['2','Experience and projects','Describe what you built and the work you actually did.',['project_notes','education_notes','experience_notes']],['3','Job preferences','These guide background collection. They are not inferred from your resume.',['role','locations','search_term','search_location','search_site']],['4','Application information','Optional. Use one question: answer per line. Unknown answers can be supplied later.',['confirmed_answers']]];
for(const [number,title,description,names] of groups){
 const section=document.createElement('fieldset');section.className='profile-section';
 const legend=document.createElement('legend');legend.textContent=number+' · '+title;section.append(legend);
 const note=document.createElement('p');note.className='muted';note.textContent=description;section.append(note);
 for(const name of names){const control=profileForm.elements[name];if(!control)continue;const label=control.closest('label');section.append(label);}
 profileForm.insertBefore(section,profileForm.querySelector('.checkbox'));
}
// Remove layout wrappers emptied when fields move into onboarding sections.
for(const row of profileForm.querySelectorAll('.two-col'))if(!row.querySelector('input,select'))row.remove();
profileForm.elements.experience_years.step='any';profileForm.elements.experience_years.placeholder='Confirm your experience duration';
const confirmation=profileForm.elements.verified.closest('label');confirmation.querySelector('span').textContent='I reviewed the extracted details and confirm that the facts and answers above are accurate.';
const submit=profileForm.querySelector('[type=submit]');submit.textContent='Save profile & enable collection';submit.classList.add('profile-save');
function updateProfileStatus(message){
 const required=['name','email','role','skills','experience_years','locations'];
 const missing=required.filter(name=>!profileForm.elements[name].value.trim());
 profileStatus.textContent=message||(missing.length?'Complete '+missing.map(n=>n.replaceAll('_',' ')).join(', ')+', then review and confirm.':profileDirty?'Unsaved changes · Review your details and confirm before saving.':'Your profile is ready to review.');
}
profileForm.addEventListener('input',()=>{profileDirty=true;workspaceHydrated=true;updateProfileStatus();});
window.addEventListener('beforeunload',event=>{if(profileDirty){event.preventDefault();event.returnValue='';}});
profileForm.addEventListener('invalid',()=>updateProfileStatus('Check the highlighted field before saving.'),true);
$('#resume-file').addEventListener('change',()=>{if($('#resume-file').files.length){profileForm.setAttribute('aria-busy','true');submit.disabled=true;profileStatus.textContent='Reading your resume… Your details will appear below for review.';}});
updateProfileStatus();
