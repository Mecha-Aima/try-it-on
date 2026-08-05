import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Read frontend/.env
const envPath = path.resolve(__dirname, "../.env");
if (!fs.existsSync(envPath)) {
  console.error("❌ frontend/.env file does not exist!");
  process.exit(1);
}

const envContent = fs.readFileSync(envPath, "utf-8");
const envVars = {};
envContent.split("\n").forEach((line) => {
  const trimmed = line.trim();
  if (trimmed && !trimmed.startsWith("#") && trimmed.includes("=")) {
    const [k, ...v] = trimmed.split("=");
    envVars[k.trim()] = v.join("=").trim().replace(/^["']|["']$/g, "");
  }
});

const neonAuthUrl = envVars["VITE_NEON_AUTH_URL"];
const apiBaseUrl = envVars["VITE_API_BASE_URL"] || "http://localhost:8000";

console.log("🔍 Testing Frontend Environment Credentials...");
console.log(`- VITE_NEON_AUTH_URL: ${neonAuthUrl}`);
console.log(`- VITE_API_BASE_URL:  ${apiBaseUrl}`);

let errors = 0;

// Test 1: Neon Auth JWKS Endpoint
try {
  const jwksUrl = `${neonAuthUrl.replace(/\/$/, "")}/.well-known/jwks.json`;
  const res = await fetch(jwksUrl);
  if (res.ok) {
    const data = await res.json();
    if (data && data.keys) {
      console.log("✅ Neon Auth Connection: SUCCESS (JWKS returned valid keys)");
    } else {
      console.log("⚠️ Neon Auth Connection: WARNING (JWKS did not contain 'keys')");
    }
  } else {
    console.error(`❌ Neon Auth Connection: FAILED (HTTP ${res.status})`);
    errors++;
  }
} catch (e) {
  console.error(`❌ Neon Auth Connection: ERROR (${e.message})`);
  errors++;
}

// Test 2: Backend Health Endpoint
try {
  const healthUrl = `${apiBaseUrl.replace(/\/$/, "")}/health`;
  const res = await fetch(healthUrl);
  if (res.ok) {
    const data = await res.json();
    console.log(`✅ Backend API Connection: SUCCESS (${JSON.stringify(data)})`);
  } else {
    console.log(`⚠️ Backend API Connection: Server responded with HTTP ${res.status} (Backend dev server may not be running yet)`);
  }
} catch (e) {
  console.log(`ℹ️ Backend API Connection: Backend dev server is not running on ${apiBaseUrl} (Start with: cd backend && uvicorn app.main:app --reload)`);
}

if (errors > 0) {
  process.exit(1);
} else {
  console.log("\n🎉 All frontend credential checks passed!");
}
