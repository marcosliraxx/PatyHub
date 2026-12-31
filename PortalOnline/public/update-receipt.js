"use strict";
(()=>{
  const closed=new Set(),scheduled=new WeakSet();
  function dismiss(receipt){
    if(!receipt)return;
    const key=receipt.dataset.updateReceipt;
    if(key)closed.add(key);
    const details=receipt.closest("details");
    if(details){const inside=details.contains(document.activeElement);details.open=false;if(inside)details.querySelector("summary")?.focus({preventScroll:true});}
    const mobile=document.querySelector("#mobile-chat");
    const dialog=receipt.closest("dialog");
    // A drawer that was opened specifically to follow an update may dismiss
    // itself after success; manually opened conversation history stays open.
    if(dialog?.open&&mobile?.dataset.openUpdates==="1"){mobile.dataset.openUpdates="0";dialog.close();}
  }
  function scan(){
    for(const receipt of document.querySelectorAll("[data-update-receipt]")){
      const key=receipt.dataset.updateReceipt,details=receipt.closest("details");
      if(closed.has(key)){if(details?.open)details.open=false;continue;}
      if(receipt.dataset.updateOutcome==="success"&&details?.open&&!scheduled.has(receipt)){
        scheduled.add(receipt);
        setTimeout(()=>{if(receipt.isConnected&&receipt.dataset.updateOutcome==="success"&&details.open)dismiss(receipt)},4000);
      }
    }
  }
  document.addEventListener("click",event=>{const button=event.target.closest?.("[data-dismiss-update]");if(button)dismiss(button.closest("[data-update-receipt]"));});
  document.addEventListener("keydown",event=>{if(event.key==="Escape"){const receipt=document.activeElement?.closest?.("[data-update-receipt]");if(receipt?.dataset.updateOutcome==="error")dismiss(receipt)}});
  document.addEventListener("portal:live-updated",scan);
  if(document.body){new MutationObserver(scan).observe(document.body,{childList:true,subtree:true});scan();}
})();
