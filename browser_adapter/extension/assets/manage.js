const call = action=>chrome.runtime.sendMessage({action});
const get = id=>document.getElementById(id);
async function show() {
  const s = await call("state");
  get("connection").textContent=s.connected?"本机助手已连接":"等待本机助手";
  get("info").textContent=s.site?"当前网站　"+s.site:"当前没有网页任务";
  get("control").hidden=s.connected&&!s.site;
  get("control").textContent=s.connected?"停止本次控制":"重新连接";
  get("control").onclick=async()=>{await call(s.connected?"stop":"connect"); setTimeout(show,400);};
  const {sites,all}=await chrome.storage.local.get({sites:{},all:false});
  get("list").textContent=all?"已允许所有网站":Object.keys(sites).length?"":"访问新网站时询问";
  for (const key of Object.keys(sites)) {
    const button = document.createElement("button");
    button.textContent=key+"　"+(sites[key]==="deny"?"解除拒绝":"撤销并拒绝");
    button.onclick=async()=>{
      if (sites[key]==="deny") delete sites[key]; else sites[key]="deny";
      await chrome.storage.local.set({sites});
      if (s.site===key) await call("stop");
      await show();
    };
    get("list").appendChild(button);
  }
}
get("clear").onclick=async()=>{await chrome.storage.local.clear();await call("stop");await show();};
show();
