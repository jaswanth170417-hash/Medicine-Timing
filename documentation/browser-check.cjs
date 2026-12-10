const assert = require("node:assert/strict");
const path = require("node:path");
const { spawn } = require("node:child_process");
const readline = require("node:readline");
const { createRequire } = require("node:module");
const { chromium } = process.env.RUNTIME_NODE_MODULES
  ? createRequire(path.join(process.env.RUNTIME_NODE_MODULES, "package.json"))("playwright")
  : require("playwright");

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
        if (file && process.env.CAPTURE_SCREENSHOTS === "1") await page.screenshot({path:"documentation/screenshots/" + file + ".png"});
      };
      await capture("/",mobile ? "mobile-home" : "home");
      await page.keyboard.press("Tab");
      assert.equal(await page.evaluate(() => document.activeElement.className),"skip");
      await page.getByRole("link", {name:"Privacy Policy", exact:true}).click();
      await capture("/privacy/");
      await page.getByRole("heading", {name:"Privacy Policy", exact:true}).waitFor();
      await page.locator("main").getByRole("link", {name:"Terms and Conditions"}).click();
      await capture("/terms/");
      await page.getByRole("heading", {name:"Terms and Conditions", exact:true}).waitFor();
      await page.locator("main").getByRole("link", {name:"support form"}).click();
      await page.waitForURL("**/#contact");
      assert.equal(await page.locator("#contact").count(), 1);
      await capture("/parent/sign-in/");
      await page.getByRole("heading", {name:"Parent sign-in", exact:true}).waitFor();
      await page.getByRole("link", {name:"Child", exact:true}).click();
      await page.waitForURL("**/child/sign-in/");
      await page.getByLabel("Child username").waitFor();
      await capture("/child/sign-in/");
      await capture("/admin/sign-in/");
      await page.getByRole("heading", {name:"Administrator sign-in", exact:true}).waitFor();
      await page.getByRole("link", {name:"Member", exact:true}).click();
      await page.waitForURL("**/login/");
      await capture("/login/",mobile ? null : "login");
      await page.getByRole("button", {name:"Show password", exact:true}).click();
      assert.equal(await page.locator("#password").getAttribute("type"), "text");
      await page.getByRole("button", {name:"Hide password", exact:true}).click();
      assert.equal(await page.locator("#password").getAttribute("type"), "password");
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
      if (!mobile && process.env.CAPTURE_SCREENSHOTS === "1") await page.screenshot({path:"documentation/screenshots/dark-dashboard.png"});
      for (const [route,file] of [["/medicines/","medicines"],["/appointments/","appointments"],
                                 ["/calendar/","calendar"],["/reports/","reports"],
                                 ["/inventory/","inventory"],["/notifications/","notifications"],["/profile/",null],["/privacy/",null],["/terms/",null]]) {
        await capture(route,mobile ? null : file);
      }
      assert.deepEqual(errors,[]);
      console.log(name + " passed navigation, rendering, chart, focus, theme and overflow checks.");
    } finally { bridge.stdin.end(); await browser.close(); }
  }
})().catch(error => {console.error(error);process.exitCode=1;});
