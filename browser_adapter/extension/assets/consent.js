chrome.runtime.sendMessage({action:"details"}).then(info=>{
  if (!info) return;
  const title=document.querySelector("#title");
  title.textContent="允许操作 "+info.domain+" 吗？";
  document.querySelector("#actions").hidden=false;
  for (const button of document.querySelectorAll("button")) {
    button.onclick=event=>{
      if (event.isTrusted) chrome.runtime.sendMessage({
        action:"choose", mode:button.dataset.mode, present:document.querySelector("#present").checked
      });
    };
  }
});
