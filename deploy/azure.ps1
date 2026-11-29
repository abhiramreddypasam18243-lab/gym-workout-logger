<#
  Deploys Titan (FastAPI backend + built React bundle in backend/static) to Azure App Service
  (Linux, Python) with Azure Database for PostgreSQL Flexible Server. See deploy/AZURE.md.

  First time:  .\deploy\azure.ps1 -PgServer <server> -DatabaseUrl "postgresql://user:pass@<server>.postgres.database.azure.com:5432/gymlogger?sslmode=require"
               (add -Plan <App Service plan resource ID> to share an existing plan instead of creating a B1 plan)
  Redeploy:    .\deploy\azure.ps1          (reuses the saved app name, plan and database settings)

  Needs: Azure CLI (az) signed in with `az login`. Rebuild backend/static first if the frontend changed.
#>
param(
  [string]$Name = "",
  [string]$Group = "gym-logger-rg",
  [string]$Location = "indiasouthcentral",
  [string]$Plan = "",
  [string]$PgServer = "",
  [string]$DatabaseUrl = "",
  [ValidateSet("B1", "B2", "S1", "P0v3")][string]$Sku = "B1"
)
# "Continue": az writes warnings to stderr, which Windows PowerShell 5.1 would turn into fatal
# errors under "Stop". Failures are detected by exit code in Run() instead.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$stateFile = Join-Path $PSScriptRoot ".azure-app.json"

function Run([string]$what, [scriptblock]$cmd) {
  Write-Host "-> $what" -ForegroundColor Cyan
  & $cmd
  if ($LASTEXITCODE -ne 0) { throw "Failed: $what" }
}

# 1. Checks and saved state (app name, plan, Postgres server; never the password).
if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
  throw "Azure CLI not found. Install it with:  winget install -e --id Microsoft.AzureCLI   then run az login"
}
$account = az account show --query "{name:name, user:user.name}" -o tsv 2>$null
if ($LASTEXITCODE -ne 0) { throw "Not signed in. Run:  az login" }
Write-Host "Azure subscription: $account" -ForegroundColor Green

$state = if (Test-Path $stateFile) { Get-Content $stateFile -Raw | ConvertFrom-Json } else { $null }
if (-not $Name -and $state) { $Name = $state.name }
if (-not $Plan -and $state) { $Plan = $state.plan }
if (-not $PgServer -and $state) { $PgServer = $state.pgServer }
if ((-not $Name -or -not $PgServer) -and (az group exists --name $Group) -eq "true") {
  # No saved state (fresh clone): reuse the app and server already in the group instead of
  # creating new ones.
  $apps = @(az webapp list --resource-group $Group --query "[?starts_with(name, 'titan-gym-')].name" -o tsv)
  if (-not $Name -and $apps.Count -eq 1) { $Name = $apps[0] }
  $servers = @(az postgres flexible-server list --resource-group $Group --query "[].name" -o tsv)
  if (-not $PgServer -and $servers.Count -eq 1) { $PgServer = $servers[0] }
}
if (-not $Name) {
  $suffix = -join ((97..122) | Get-Random -Count 5 | ForEach-Object { [char]$_ })
  $Name = "titan-gym-$suffix"
}
if (-not $Plan) { $Plan = "$Name-plan" }
@{ name = $Name; plan = $Plan; pgServer = $PgServer } | ConvertTo-Json | Set-Content $stateFile -Encoding ascii
$url = "https://$Name.azurewebsites.net"

# 2. Package backend/ (code, migrations, built frontend) with a requirements.txt for Oryx.
$index = Join-Path $backend "static\index.html"
if (-not (Test-Path $index)) { throw "backend/static/index.html is missing: build the frontend and copy dist/ to backend/static first" }
$bundle = [regex]::Match((Get-Content $index -Raw), "assets/index-[^""]+\.js").Value

# Stage outside the repo: OneDrive briefly locks freshly built files while it syncs them.
$stage = Join-Path $env:TEMP "titan-deploy"
$zip = Join-Path $env:TEMP "titan-deploy.zip"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory $stage | Out-Null
foreach ($item in @("app", "alembic", "alembic.ini", "static")) {
  Copy-Item (Join-Path $backend $item) (Join-Path $stage $item) -Recurse -Force
}
Get-ChildItem $stage -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
# Runtime pins come from pyproject.toml's [project] dependencies, so there is one source of truth.
$pyproject = Get-Content (Join-Path $backend "pyproject.toml") -Raw
$deps = [regex]::Match($pyproject, "(?ms)^dependencies\s*=\s*\[(.*?)^\]").Groups[1].Value
$reqs = [regex]::Matches($deps, '"([^"]+)"') | ForEach-Object { $_.Groups[1].Value }
if (-not $reqs) { throw "Could not read dependencies from backend/pyproject.toml" }
Set-Content (Join-Path $stage "requirements.txt") ($reqs -join "`n") -Encoding ascii
if (Test-Path $zip) { Remove-Item $zip -Force }
# Windows' tar.exe writes forward-slash zip paths (PowerShell 5.1 Compress-Archive writes
# backslashes, which Linux App Service cannot unpack).
& "$env:SystemRoot\System32\tar.exe" -a -c -f $zip -C $stage app alembic alembic.ini static requirements.txt
if ($LASTEXITCODE -ne 0) { throw "tar exited with $LASTEXITCODE" }
Write-Host "Package: $([math]::Round((Get-Item $zip).Length / 1MB, 1)) MB, bundle $bundle"

# 3. Create the resources once.
if ((az group exists --name $Group) -ne "true") {
  Run "resource group $Group in $Location" { az group create --name $Group --location $Location -o none }
}
$exists = az webapp list --resource-group $Group --query "[?name=='$Name'].name" -o tsv
if (-not $exists) {
  if (-not $Plan.StartsWith("/subscriptions/")) {
    $hasPlan = az appservice plan list --resource-group $Group --query "[?name=='$Plan'].name" -o tsv
    if (-not $hasPlan) {
      Run "App Service plan $Plan ($Sku, Linux)" {
        az appservice plan create --name $Plan --resource-group $Group --location $Location --is-linux --sku $Sku -o none
      }
    }
  }
  Run "web app $Name (Python 3.12)" { az webapp create --name $Name --resource-group $Group --plan $Plan --runtime "PYTHON:3.12" -o none }
}
else {
  Write-Host "Web app $Name already exists: redeploying." -ForegroundColor Green
}

# 4. Settings. Same start sequence as backend/entrypoint.sh: migrations + seed, then uvicorn.
$startup = "python -m app.init_db && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1"
Run "startup, Always On, health check" {
  az webapp config set --name $Name --resource-group $Group --startup-file $startup --always-on true `
    --http20-enabled true --min-tls-version 1.2 --ftps-state Disabled -o none
}
Run "health check path" {
  az webapp update --name $Name --resource-group $Group --https-only true --set siteConfig.healthCheckPath=/api/health -o none
}

$current = az webapp config appsettings list --name $Name --resource-group $Group --query "[].name" -o tsv
$settings = @(
  "ENVIRONMENT=production",
  # The frontend is served by the same app, so the only browser origin is the app URL.
  "ALLOWED_ORIGIN=$url",
  # App Service's front end is the only ingress; it terminates TLS and sets X-Forwarded-For.
  "TRUSTED_PROXY_IP=*",
  "DEMO_MODE=true",
  "SCM_DO_BUILD_DURING_DEPLOYMENT=true",
  "WEBSITES_CONTAINER_START_TIME_LIMIT=600"
)
# Generate the session secret once; rotating it on every deploy would sign everyone out.
if ($current -notcontains "SESSION_SECRET") {
  $bytes = New-Object byte[] 48
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $settings += "SESSION_SECRET=$([Convert]::ToBase64String($bytes))"
}
if ($DatabaseUrl) { $settings += "DATABASE_URL=$DatabaseUrl" }
elseif ($current -notcontains "DATABASE_URL") { throw "First deploy needs -DatabaseUrl (see deploy/AZURE.md)" }
# Write through a temp JSON file so secrets never appear on a command line.
$settingsFile = Join-Path $env:TEMP "titan-settings.json"
$settings | ForEach-Object { $k, $v = $_ -split "=", 2; @{ name = $k; value = $v; slotSetting = $false } } |
  ConvertTo-Json | Set-Content $settingsFile -Encoding ascii
Run "app settings" { az webapp config appsettings set --name $Name --resource-group $Group --settings "@$settingsFile" -o none }
Remove-Item $settingsFile -Force

# 5. Postgres firewall: allow only this app's outbound addresses (they can change if the plan is
#    scaled to another tier, so every deploy re-syncs them).
if ($PgServer) {
  # Firewall rules need public network access; with no rules every address is still refused.
  $access = az postgres flexible-server show --resource-group $Group --name $PgServer --query "network.publicNetworkAccess" -o tsv
  if ($access -ne "Enabled") {
    Run "Postgres public access (firewall-restricted)" {
      az postgres flexible-server update --resource-group $Group --name $PgServer --public-access Enabled -o none
    }
  }
  $ips = (az webapp show --name $Name --resource-group $Group --query possibleOutboundIpAddresses -o tsv) -split ","
  $rules = az postgres flexible-server firewall-rule list --resource-group $Group --server-name $PgServer --query "[].name" -o tsv
  foreach ($ip in $ips) {
    $rule = "app-" + ($ip -replace "\.", "-")
    if ($rules -notcontains $rule) {
      Run "Postgres firewall $ip" {
        az postgres flexible-server firewall-rule create --resource-group $Group --server-name $PgServer --name $rule `
          --start-ip-address $ip --end-ip-address $ip -o none
      }
    }
  }
}

# 6. Upload (Oryx installs requirements.txt), then wait for the new bundle and a healthy database.
Run "deploy $zip" { az webapp deploy --name $Name --resource-group $Group --src-path $zip --type zip --track-status false -o none }

function Wait-Live([int]$tries) {
  for ($i = 0; $i -lt $tries; $i++) {
    try {
      $page = Invoke-WebRequest -Uri "$url/?v=$i" -UseBasicParsing -TimeoutSec 20
      $health = Invoke-RestMethod -Uri "$url/api/health?v=$i" -TimeoutSec 20
      if ($page.Content.Contains($bundle) -and $health.database -eq "healthy") { return $true }
    } catch { }
    Start-Sleep -Seconds 10
  }
  return $false
}

Write-Host "Waiting for $url (first deploy installs packages, a few minutes) ..."
if (-not (Wait-Live 60)) {
  Write-Host "Still serving the old build: stopping and starting the app." -ForegroundColor Yellow
  Run "stop" { az webapp stop --name $Name --resource-group $Group -o none }
  Start-Sleep -Seconds 5
  Run "start" { az webapp start --name $Name --resource-group $Group -o none }
  if (-not (Wait-Live 30)) {
    Write-Host "Deployed, but the app is not healthy yet. Logs:  az webapp log tail --name $Name --resource-group $Group" -ForegroundColor Yellow
    exit 1
  }
}
Write-Host "Live: $url" -ForegroundColor Green
