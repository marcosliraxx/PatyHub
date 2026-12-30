"use strict";
if("serviceWorker" in navigator&&location.protocol==="https:")navigator.serviceWorker.register("/portal-sw.js").catch(()=>{});
