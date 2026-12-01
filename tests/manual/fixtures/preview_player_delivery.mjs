// An isolated headless document controls decode completion and checks the pixels actually presented.
const results = [];
async function check(label, body) {
  try { await body(); results.push({label, pass: true}); }
  catch (err) { results.push({label, pass: false, error: err.message}); }
}
function require(value, message) { if (!value) throw new Error(message); }
async function settled() { await Promise.resolve(); await Promise.resolve(); }

await check("slow decoder shows progress and coalesces frames without displaying the retired window", async () => {
  let receive;
  const view = ComputerUsePreview.mount(document.body, {subscribe(fn) { receive = fn; return () => {}; }});
  const root = document.body.lastElementChild.shadowRoot;
  const panel = root.querySelector("section"), canvas = root.querySelector("canvas"), decodes = [];
  const nativeDecode = window.createImageBitmap;
  window.createImageBitmap = () => new Promise(resolve => decodes.push(color => {
    const image = document.createElement("canvas");
    image.width = image.height = 1;
    image.getContext("2d").fillStyle = color;
    image.getContext("2d").fillRect(0, 0, 1, 1);
    image.close = () => {};
    resolve(image);
  }));
  function frame(generation, name) { receive({generation, name, available:true, image:"eA=="}); }
  function pixel() { return [...canvas.getContext("2d").getImageData(0, 0, 1, 1).data].slice(0, 3).join(","); }
  try {
    frame(1, "A1"); frame(1, "A2"); frame(1, "A3");
    require(decodes.length === 1, "more than one JPEG decode started for a burst");
    decodes.shift()("red"); await settled();
    require(!panel.hidden && pixel() === "255,0,0", "still-active first frame was discarded");
    require(decodes.length === 1, "latest pending frame did not start");
    frame(2, "B");
    require(panel.hidden, "old window remained visible while new target was decoding");
    decodes.shift()("blue"); await settled();
    require(panel.hidden, "retired target repainted after the switch");
    decodes.shift()("lime"); await settled();
    require(pixel() === "0,255,0" && root.querySelector("span").textContent === "B", "B did not reach the canvas");
    receive({generation:2, available:false, image:null});
    require(panel.hidden && !root.querySelector("span").textContent, "disconnect retained pixels or title");
  } finally { window.createImageBitmap = nativeDecode; view.dispose(); }
});

await check("closing preview while floating permission is pending keeps restore control inline", async () => {
  let release, closed = false;
  const host = document.createElement("div"); document.body.append(host);
  const view = ComputerUsePreview.mount(host, {subscribe() { return () => {}; }});
  const root = host.firstElementChild.shadowRoot;
  const popup = {document: document.implementation.createHTMLDocument(), close() { closed = true; }, addEventListener() {}};
  Object.defineProperty(window, "documentPictureInPicture", {configurable:true, value:{
    requestWindow: () => new Promise(resolve => { release = resolve; })
  }});
  try {
    root.querySelector(".expand").click();
    root.querySelector(".close").click();
    release(popup); await settled();
    require(closed && host.firstElementChild, "late floating window removed the inline restore control");
  } finally { view.dispose(); host.remove(); }
});
document.body.replaceChildren();
const report = document.createElement("pre");
report.id = "preview-result"; report.textContent = JSON.stringify(results); document.body.append(report);
