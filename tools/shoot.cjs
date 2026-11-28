// node tools/shoot.cjs <url> <out.png> [width] [height] [scale] [clickSelector]
// Screenshot after the graph is ready (#app visible). Uses the playwright copy in agentprize/node_modules.
const path = require("path");
const { chromium } = require(path.resolve(__dirname, "../../../../node_modules/playwright"));
(async () => {
  const [url, out, w = "1280", h = "1000", s = "1", click = ""] = process.argv.slice(2);
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: +w, height: +h }, deviceScaleFactor: +s });
  const logs = [];
  p.on("console", (m) => logs.push(`${m.type()}: ${m.text()}`));
  p.on("pageerror", (e) => logs.push(`pageerror: ${e.message}`));
  await p.goto(url, { waitUntil: "load", timeout: 90000 });
  await p.waitForSelector("#app:not([hidden])", { timeout: 120000 }).catch(() => logs.push("app never became visible"));
  if (click) { await p.click(click).catch((e) => logs.push("click failed: " + e.message)); }
  await p.waitForTimeout(+(process.env.WAIT_MS || 2500));
  await p.screenshot({ path: out, fullPage: true });
  console.log(await p.evaluate(() => document.querySelector("#engine")?.textContent || ""));
  for (const l of logs.filter((l) => !l.startsWith("debug"))) console.log(l);
  await b.close();
})().catch((e) => { console.error(e); process.exit(1); });
