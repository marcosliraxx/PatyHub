"use strict";
document.querySelectorAll(".photo-picker input[type=file]").forEach(input=>{
  input.addEventListener("change",()=>{if(input.files?.length)input.form?.requestSubmit();});
});
