// Account metadata only. Credentials and private profile archives stay in the bridge.
const accountButton=document.querySelector('#accounts-open'),accountPanel=document.querySelector('#accounts-panel');
const accountSelect=document.querySelector('#account-select'),accountName=document.querySelector('#account-name');
const accountMessage=document.querySelector('#account-message');
let accountsLoaded=false,accountsLoading=false,accountsLastJob=null,accountsSnapshot=null;
async function accountApi(action,values={}){
 if(mcpMode){const names={list:'android_accounts',create:'android_account_create',switch:'android_account_switch',logout:'android_account_logout'};return JSON.parse((await tool(names[action],values)).content[0].text)}
 const send=()=>fetch('/api/accounts',{method:'POST',headers:{'Content-Type':'application/json','X-Lab-Token':token},body:JSON.stringify({action,...values})});
 let reply=await send();if(reply.status===403){await session();reply=await send()}
 const result=await reply.json();if(!reply.ok)throw Error(result.error||'Account operation failed');return result;
}
function renderAccounts(result){
 accountsSnapshot=result;accountSelect.replaceChildren();
 for(const account of result.accounts){const option=document.createElement('option');option.value=account.id;
  option.textContent=account.name+(account.registered?' · Level '+account.level+' · '+account.clearedStages+' stages':' · Registration pending');accountSelect.append(option)}
 if(result.activeAccountId)accountSelect.value=result.activeAccountId;
 if(!result.accounts.length){const option=document.createElement('option');option.textContent='No saved accounts';option.value='';accountSelect.append(option)}
 document.querySelector('#account-switch').disabled=result.busy||!accountSelect.value;
 document.querySelector('#account-create').disabled=result.busy;
 document.querySelector('#account-logout').disabled=result.busy||!result.activeAccountId;
 accountSelect.disabled=result.busy;accountName.disabled=result.busy;
 const active=result.accounts.find(a=>a.id===result.activeAccountId);
 accountButton.textContent='Accounts · '+(result.busy?'Switching…':active?.name||'Signed out');
 if(result.operation?.state==='failed')accountMessage.textContent=result.operation.error;
 else if(result.busy)accountMessage.textContent='Saving account and reloading the game…';
 else accountMessage.textContent=active?'Current account: '+active.name+'. Each account keeps its own progress.':'Signed out. Switch to a saved account or create a new one.';
}
async function loadAccounts(){
 if(accountsLoading)return;accountsLoading=true;
 try{const result=await accountApi('list');accountsLoaded=true;renderAccounts(result)}
 catch(error){accountMessage.textContent=error.message;accountsLoaded=false}
 finally{accountsLoading=false}
}
async function changeAccount(action,values={}){
 accountMessage.textContent='Preparing account…';
 for(const id of ['#account-create','#account-switch','#account-logout'])document.querySelector(id).disabled=true;
 try{const job=await accountApi(action,values);accountsLastJob=job.id;if(action==='create')accountName.value='';await loadAccounts()}
 catch(error){await loadAccounts();accountMessage.textContent=error.message}
}
function refreshAccountsBar(current){
 accountButton.hidden=!current.accountManager;
 if(!current.accountManager)return;
 const info=current.accountManager;
 accountButton.disabled=!current.ready;
 accountButton.textContent='Accounts · '+(info.busy?'Switching…':info.active?.name||'Signed out');
 if(!accountsLoaded||info.busy||info.operation?.id!==accountsLastJob){accountsLastJob=info.operation?.id||null;loadAccounts()}
 const blocked=!!info.busy;
 for(const surface of [screen,canvas])surface.style.pointerEvents=blocked?'none':'auto';
 if(blocked){document.querySelector('#launch').disabled=true;document.querySelectorAll('[data-key]').forEach(b=>b.disabled=true)}
 if(accountsSnapshot?.busy&&!blocked)loadAccounts();
}
accountButton.onclick=()=>{accountPanel.showModal();loadAccounts()};
document.querySelector('#accounts-close').onclick=()=>accountPanel.close();
document.querySelector('#account-switch').onclick=()=>changeAccount('switch',{account_id:accountSelect.value});
document.querySelector('#account-create-form').onsubmit=event=>{event.preventDefault();changeAccount('create',{name:accountName.value})};
document.querySelector('#account-logout').onclick=()=>changeAccount('logout');
