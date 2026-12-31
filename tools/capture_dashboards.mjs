// Capture the dashboards of a running Grafana: node tools/capture_dashboards.mjs [http://localhost:3000]
import { createRequire } from "module";
import { execSync } from "child_process";
const require = createRequire(execSync("npm root -g").toString().trim() + "/");
const { chromium } = require("playwright");
const base = process.argv[2] || "http://localhost:3000";
const pages = { "it-service-performance": 1360, "it-service-trust": 1800, "it-service-routing": 1130 };
const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
await Promise.all(Object.entries(pages).map(async ([uid, height]) => {
  const page = await browser.newPage({ viewport: { width: 1500, height } });
  await page.goto(`${base}/d/${uid}?kiosk&theme=light`);
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `grafana/captures/${uid}.png` });
}));
await browser.close();
