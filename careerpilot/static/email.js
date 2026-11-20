const emailStatus=document.querySelector('#email-connection-status');
const emailConnect=document.querySelector('#email-connect');
const emailDisconnect=document.querySelector('#email-disconnect');
const emailRetry=document.createElement('button');
emailRetry.type='button';emailRetry.className='text-button';emailRetry.textContent='Retry connection check';
emailRetry.hidden=true;emailStatus.after(emailRetry);
let emailRefreshing=false;
async function refreshEmailConnection(){
 if(emailRefreshing)return;
 emailRefreshing=true;
 try{
  const data=await api('/api/email/google/status');
  emailStatus.textContent=data.connected?'Connected to '+data.email:'Connect Gmail for employer verification messages and application receipts.';
  emailConnect.hidden=data.connected;emailDisconnect.hidden=!data.connected;
  emailRetry.hidden=true;
 }catch(error){
  emailStatus.textContent=error.status===401?'Sign in to CareerPilot to connect Gmail.':
   'Could not reach CareerPilot to check Gmail. Reconnecting…';
  emailRetry.hidden=error.status===401;
 }finally{emailRefreshing=false;}
}
emailRetry.onclick=refreshEmailConnection;
window.addEventListener('online',refreshEmailConnection);
setInterval(()=>{if(!emailRetry.hidden)refreshEmailConnection();},15000);
emailConnect.onclick=async()=>{
 emailConnect.disabled=true;
 try{const result=await api('/api/email/google/connect','POST',{});location.assign(result.url);}
 catch(error){
  emailStatus.textContent=error instanceof TypeError?'Could not reach CareerPilot. Retry Connect Gmail once the connection is restored.':error.message;
  emailConnect.disabled=false;emailRetry.hidden=false;
 }
};
emailDisconnect.onclick=async()=>{
 emailDisconnect.disabled=true;
 try{await api('/api/email/google/disconnect','POST',{});await refreshEmailConnection();}
 catch(error){emailStatus.textContent=error.message;}
 finally{emailDisconnect.disabled=false;}
};
refreshEmailConnection();
