// Keep edits in the page, not browser storage. Saved data is hydrated only once.
const profileForm=$('#profile-form');
let profileDirty=false;
const profileStatus=node('div','profile-status');profileStatus.id='profile-status';profileStatus.setAttribute('role','status');profileStatus.setAttribute('aria-live','polite');profileForm.before(profileStatus);
const sourceOptions=$('#source-options');
for(const group of ['India job search','Additional feeds']){
 const wrapper=node('div','source-group');wrapper.append(node('h3','',group));
 for(const source of JOB_SOURCES.filter(s=>s.group===group)){
  const label=node('label','source-option'),input=document.createElement('input');input.type='checkbox';input.name='search_site';input.value=source.id;input.checked=source.default||false;
  const text=node('span','source-option-text');text.append(node('strong','',source.name),node('small','',source.description));label.append(input,text);wrapper.append(label);
 }
 sourceOptions.append(wrapper);
}
function updateSourceCount(){const count=profileForm.querySelectorAll('[name="search_site"]:checked').length;$('#source-count').textContent=count+' selected';}
sourceOptions.addEventListener('change',updateSourceCount);updateSourceCount();
const groups=[
 ['Your details','Only facts you can verify.',['name','email','skills','experience_years'],false],
 ['Job preferences','Choose the roles and locations you want.',['role','locations'],false],
 ['Experience & projects','Optional, but useful for a more grounded fit assessment.',['project_notes','education_notes','experience_notes'],true],
 ['Reusable application answers','Optional. Missing answers can be supplied when an employer asks.',['confirmed_answers'],true]
];
for(const [title,description,names,optional] of groups){
 const section=document.createElement(optional?'details':'fieldset');section.className='profile-section'+(optional?' profile-optional':'');
 const heading=document.createElement(optional?'summary':'legend');heading.textContent=title;section.append(heading,node('p','muted',description));
 for(const name of names){const control=name==='search_site'?profileForm.querySelector('.source-picker'):profileForm.elements[name]?.closest('label');if(control)section.append(control);}
 profileForm.insertBefore(section,profileForm.querySelector('.profile-save-area'));
}
const submit=profileForm.querySelector('[type=submit]');submit.classList.add('profile-save');
function updateProfileStatus(message){
 const labels={name:'name',email:'email',role:'target role',skills:'skills',experience_years:'experience',locations:'preferred locations'};
 const missing=Object.keys(labels).filter(name=>!profileForm.elements[name].value.trim());
 profileStatus.textContent=message||(missing.length?'Add your '+missing.map(n=>labels[n]).join(', ')+'.':profileDirty?'Unsaved changes. Review your facts and confirm before saving.':'Review your details, then confirm and save.');
 profileStatus.dataset.state=profileDirty?'unsaved':'saved';
}
profileForm.addEventListener('input',()=>{profileDirty=true;workspaceHydrated=true;$('#profile-save-error').hidden=true;updateProfileStatus();});
window.addEventListener('beforeunload',event=>{if(profileDirty){event.preventDefault();event.returnValue='';}});
profileForm.addEventListener('invalid',()=>updateProfileStatus('Check the highlighted field before saving.'),true);
$('#resume-file').addEventListener('change',()=>{if($('#resume-file').files.length){profileForm.setAttribute('aria-busy','true');submit.disabled=true;updateProfileStatus('Reading your resume… Review the imported fields before saving.');}});
updateProfileStatus();


async function loadLearnedQuestions() {
 if(!signedIn) return;
 try {
  const {questions} = await api('/api/workspace/form-questions');
  const fields = $('#learned-question-fields');
  if(fields.querySelector(':focus') || fields.dataset.edited) return;
  fields.replaceChildren();
  for(const question of questions){
   const label = node('label','',question.label);
   const input = document.createElement(question.field_type === 'select' ? 'select' : 'input');
   input.dataset.learnedQuestion = question.id;
   if(question.field_type === 'select'){
    for(const option of ['', ...question.options]){
     const choice = node('option','',option || 'Skip');
     choice.value = option;input.append(choice);
    }
   }else{
    input.type = question.field_type;
    input.maxLength = 500;
   }
   input.value = question.answer;
   input.addEventListener('input',()=>{fields.dataset.edited = 'true';});
   label.append(input);fields.append(label);
  }
  $('#learned-form-questions').hidden = !questions.length;
 }catch(error){if(error.status !== 401)toast(error.message);}
}
window.addEventListener('workspace-unlocked',loadLearnedQuestions);
document.addEventListener('click',event=>{
 if(event.target.closest('[data-tab="profile"],#new-search'))loadLearnedQuestions();
});
