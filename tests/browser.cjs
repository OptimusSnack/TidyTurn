// Optional integration suite. Uses a disposable server and never connects to
// the household instance. Requires Playwright and a matching browser.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");

async function run() {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "tt-browser-"));
  // The app compares Host to its configured port, so pass a concrete one.
  const probe = require("node:net").createServer();
  probe.listen(0, "127.0.0.1");
  await once(probe,"listening");
  const port = String(probe.address().port);
  probe.close();
  await once(probe,"close");
  const server = spawn("python3", ["-m","tidyturn.server","--no-browser","--port",port,"--data-dir",folder],
    {cwd:path.join(__dirname,".."), stdio:["ignore","pipe","inherit"]});
  let browser;
  try {
    const [line] = await once(server.stdout,"data", {signal:AbortSignal.timeout(10000)});
    const url = String(line).match(/http:\/\/127\.0\.0\.1:\d+\//)[0];
    browser = await chromium.launch({channel:process.env.CHROME_CHANNEL || undefined});
    const page = await browser.newPage({viewport:{width:1280,height:860}});
    page.setDefaultTimeout(4500);
    const errors = [];
    page.on("pageerror", err => errors.push(String(err)));
    const click = async selector => {
      await page.locator(selector).first().click();
      await page.waitForSelector("body:not(.busy)");
    };
    const visible = selector => page.locator(selector).first().isVisible();
    const checkWidth = async () => {
      const overflow = await page.evaluate(() => [...document.querySelectorAll("html,dialog[open],.card,.catalog-row,.toolbar,.top .wrap")]
        .filter(el => el.scrollWidth > el.clientWidth + 1).map(el => el.className || el.tagName));
      assert.deepEqual(overflow, [], "Overflow at " + page.viewportSize().width + ": " + overflow);
    };
    const audit = async name => {
      if (!process.env.AXE_PATH) return;
      await page.waitForTimeout(300);
      await page.addScriptTag({path:process.env.AXE_PATH});
      const issues = await page.evaluate(async () => (await axe.run()).violations.map(v => [
        v.id, v.nodes[0].target, v.nodes[0].failureSummary
      ]));
      if (issues.length) errors.push([name,issues]);
      if (issues.length) console.log(name,issues);
    };
    await page.goto(url);
    await page.waitForSelector(".chore, #error:not([hidden])");
    assert.equal(await visible("#error"),false, await page.innerText("body"));
    await audit("weekend");
    assert.equal(await page.locator(".card").count(), 2);
    await click(".how");
    await click(".chore input");
    assert(await visible(".done .instructions"));
    assert(await page.locator(".done input").evaluate(el => document.activeElement === el));
    await page.keyboard.press("Space");
    await page.waitForSelector(".chore.done",{state:"detached"});
    await click('[data-who="1"]');
    await page.reload();
    await page.waitForSelector(".lists.single .person-1");
    await click('[data-who="both"]');
    await click("#next");
    await click("#add");
    await audit("add chore");
    await page.fill("#task-name","Clean <tiles> & grout");
    await page.selectOption("#owner","0");
    await click("#apply");
    const one = page.locator(".person-0 .chore").filter({hasText:"Clean <tiles> & grout"});
    await one.waitFor();
    await one.locator(".how").click();
    await click("[data-edit-once]");
    assert.equal(await page.inputValue("#type"),"once");
    await page.fill("#minutes","42");
    await click("#apply");
    assert.match(await one.innerText(), /42 min/);
    await click("#next");
    assert.equal(await one.count(),0);
    await click("#prev");
    await one.locator("input").check();
    await page.waitForSelector(".done");
    await page.selectOption("#filter","todo");
    assert.equal(await one.count(),0);
    await page.selectOption("#filter","done");
    assert.equal(await one.count(),1);
    await click("#today");
    await page.selectOption("#filter","all");
    await click("#catalog-btn");
    await audit("catalog");
    await page.fill("#query","<tiles>");
    assert.equal(await page.locator(".edit-row").count(),1);
    await click(".delete");
    await click("#confirm-action");
    await page.waitForSelector("#catalog-cancel");
    await click("#catalog-cancel");
    await click("#confirm-action");
    await click("#catalog-btn");
    await page.selectOption("#category","once");
    assert.equal(await page.locator(".edit-row").count(),1);
    await page.selectOption("#category","repeat");
    await page.selectOption("#sort","minutes");
    await click(".edit-row");
    await page.selectOption("#priority","optional");
    await page.selectOption("#type","every_n_weeks");
    await page.fill("#weeks","3");
    await page.fill("#phase","2");
    await click("#apply");
    const index = await page.locator(".edit-row:focus").getAttribute("data-edit");
    await page.route("**/api/catalog",route => route.fulfill({status:400,json:{error:"Test validation error"}}),{times:1});
    await click("#catalog-save");
    assert(await visible("#catalog-error:focus"));
    await click("#catalog-save");
    await click('[data-edit="'+index+'"]');
    for (const [id, value] of Object.entries({priority:"optional",type:"every_n_weeks",weeks:"3",phase:"2"}))
      assert.equal(await page.inputValue("#"+id),value);
    await page.keyboard.press("Escape");
    await click("#catalog-json");
    await page.fill("#catalog-text","[");
    await click("#json-form .primary");
    assert(await visible("#json-error"));
    await page.fill("#catalog-text",'[{"name":"bad"}]');
    await click("#json-form .primary");
    await click("#confirm-action");
    await page.waitForSelector("#json-error");
    await page.keyboard.press("Escape");
    await click("#catalog-reset");
    await click("#confirm-action");
    await page.waitForSelector(".catalog-row:nth-child(24)", {state:"detached"});
    await click("#settings-btn");
    await page.fill("#color-0","#44aaff");
    await click('.symbols label:has([value="cat"])');
    await audit("settings");
    await page.fill("#name-a","X".repeat(30));
    await page.fill("#name-b","x".repeat(30));
    await click("#settings-form .primary");
    assert(await visible("#settings-error"));
    await page.fill("#name-b","Y".repeat(30));
    await page.fill("#budget-max","60");
    await click("#settings-form .primary");
    await page.reload();
    await click("#settings-btn");
    assert.equal(await page.inputValue("#color-0"), "#44aaff");
    assert(await page.isChecked('[name="icon-0"][value="cat"]'));
    await page.keyboard.press("Escape");
    await page.emulateMedia({reducedMotion:"reduce",colorScheme:"dark"});
    for (const width of [320,375,390,640,641,768,880,1024,1440]) {
      await page.setViewportSize({width,height:760});
      await checkWidth();
      await click("#settings-btn");
      await checkWidth();
      await page.keyboard.press("Escape");
      await click("#home");
      await checkWidth();
      await click("#add");
      await checkWidth();
      if (width === 390) await audit("mobile dark editor");
      await page.keyboard.press("Escape");
      await click("#catalog-btn");
    }
    await click("#home");
    await page.setViewportSize({width:390,height:844});
    await audit("mobile dark weekend");
    assert.deepEqual(errors, []);
    console.log("Passed weekend, one-time, history, catalog, JSON, settings, focus and layout checks.");
  } finally {
    if (browser) await browser.close();
    server.kill();
    fs.rmSync(folder, {recursive:true,force:true});
  }
}
run().catch(error => {console.error(error); process.exitCode = 1;});
