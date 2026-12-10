const assert = require("node:assert/strict");
const path = require("node:path");
const { spawn } = require("node:child_process");
const readline = require("node:readline");
const { createRequire } = require("node:module");
const { chromium } = createRequire(path.join(process.env.RUNTIME_NODE_MODULES || "C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1208-852-0_26.1208.852.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules", "package.json"))("playwright");

(async () => {
  const baseURL = "http://localhost";
  for (const [name, executablePath, mobile] of [
    ["Chrome", "C:/Program Files/Google/Chrome/Application/chrome.exe", false],
    ["Edge", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", true],
  ]) {
    const browser = await chromium.launch({executablePath, headless:true, args:["--disable-gpu","--no-sandbox"]});
    const bridge = spawn("python", ["documentation/browser_bridge.py"], {stdio:["pipe","pipe","inherit"]});
    const pending = [];
    readline.createInterface({input:bridge.stdout}).on("line", line => pending.shift()?.(JSON.parse(line)));
    try {
      const page = await browser.newPage({baseURL, viewport:mobile ? {width:390,height:844} : {width:1440,height:940}, deviceScaleFactor:1});
      await page.route("**/*", async route => {
        const request = route.request();
        const url = new URL(request.url());
        if (url.origin !== baseURL) return route.abort();
        const data = {path:url.pathname+url.search, method:request.method(),
                      body:(request.postDataBuffer() || Buffer.alloc(0)).toString("base64"),
                      contentType:request.headers()["content-type"]};
        const reply = await new Promise(resolve => {
          pending.push(resolve);
          bridge.stdin.write(JSON.stringify(data)+"\n");
        });
        if (reply.error) return route.fulfill({status:500,body:reply.error});
        return route.fulfill({status:reply.status,headers:reply.headers,body:Buffer.from(reply.body,"base64")});
      });
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      const capture = async (route, file) => {
        const response = await page.goto(route,{waitUntil:"networkidle"});
        assert.equal(response.status(),200,route);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true,route + " overflow");
        if (file) await page.screenshot({path:"documentation/screenshots/" + file + ".png"});
      };
      await capture("/",mobile ? "mobile-home" : "home");
      await page.keyboard.press("Tab");
      assert.equal(await page.evaluate(() => document.activeElement.className),"skip");
      await capture("/login/",mobile ? null : "login");
      await page.getByLabel("Email address").fill("preview@example.test");
      await page.getByLabel("Password",{exact:true}).fill("Synthetic-preview-1345!");
      await page.getByRole("button",{name:"Sign in"}).click();
      await page.waitForURL("**/dashboard/");
      await capture("/dashboard/",mobile ? "mobile-dashboard" : "dashboard");
      assert.equal(await page.locator("canvas#weekly-chart").count(),1);
      assert.ok(await page.evaluate(() => window.Chart.getChart("weekly-chart")));
      if (mobile) {
        const menu = page.getByRole("button",{name:"Toggle navigation"});
        await menu.click();
        assert.equal(await menu.getAttribute("aria-expanded"),"true");
        await page.keyboard.press("Escape");
        assert.equal(await menu.getAttribute("aria-expanded"),"false");
      }
      await page.getByRole("button",{name:"Toggle theme"}).click();
      assert.equal(await page.locator("html").getAttribute("data-theme"),"dark");
      if (!mobile) await page.screenshot({path:"documentation/screenshots/dark-dashboard.png"});
      for (const [route,file] of [["/medicines/","medicines"],["/appointments/","appointments"],
                                 ["/calendar/","calendar"],["/reports/","reports"],
                                 ["/inventory/","inventory"],["/notifications/","notifications"]]) {
        await capture(route,mobile ? null : file);
      }
      assert.deepEqual(errors,[]);
      console.log(name + " passed navigation, rendering, chart, focus, theme and overflow checks.");
    } finally { bridge.stdin.end(); await browser.close(); }
  }
})().catch(error => {console.error(error);process.exitCode=1;});
