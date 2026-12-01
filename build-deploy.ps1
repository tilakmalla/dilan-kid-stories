[CmdletBinding()]
param(
  [ValidateSet("build", "deploy", "all")]
  [string]$Mode = "all"
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Invoke-Build {
  Write-Host "Building Dilan Stories..."
  python scripts/build.py
}

function Assert-AzureLogin {
  if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
    throw "Azure CLI is required. Install 'az' and run 'az login'."
  }

  az account show --output none
  if ($LASTEXITCODE -ne 0) {
    throw "No active Azure CLI session was found. Run 'az login' and retry."
  }
}

function Invoke-Deploy {
  Assert-AzureLogin

  $location = (Get-Content infra/main.parameters.json -Raw | ConvertFrom-Json).parameters.location.value
  if (-not $location) {
    throw "infra/main.parameters.json must define a location."
  }

  Write-Host "Provisioning dilan-stories-rg in $location with the current Azure CLI session..."
  $deployment = az deployment sub create `
    --location $location `
    --name "dilan-stories-deploy-$location" `
    --template-file infra/main.bicep `
    --parameters '@infra/main.parameters.json' `
    --output json | ConvertFrom-Json
  if ($LASTEXITCODE -ne 0) {
    throw "Bicep provisioning failed."
  }

  $webAppName = $deployment.properties.outputs.SERVICE_WEB_NAME.value
  $webAppUri = $deployment.properties.outputs.SERVICE_WEB_URI.value
  $resourceGroup = $deployment.properties.outputs.RESOURCE_GROUP_NAME.value
  if (-not $webAppName -or -not $webAppUri -or -not $resourceGroup) {
    throw "The deployment did not return the resource group, web app name, and URI."
  }

  if (-not (Test-Path dist/index.html)) {
    throw "dist/index.html is missing. Run with -Mode build or -Mode all first."
  }
  if (-not (Test-Path api/reactions_core.py)) {
    throw "api/reactions_core.py is missing; the managed API cannot be deployed."
  }

  $packages = "api/.python_packages/lib/site-packages"
  if (Test-Path api/.python_packages) {
    Remove-Item api/.python_packages -Recurse -Force
  }
  New-Item -ItemType Directory -Path $packages -Force | Out-Null
  python -m pip install --no-compile --upgrade `
    --only-binary=:all: `
    --platform manylinux2014_x86_64 `
    --python-version 3.11 `
    --implementation cp `
    --target $packages `
    "azure-cosmos==4.14.0"
  if ($LASTEXITCODE -ne 0) {
    throw "Could not package the Python API dependencies."
  }

  $deploymentToken = az staticwebapp secrets list `
    --resource-group $resourceGroup `
    --name $webAppName `
    --query "properties.apiKey" `
    --output tsv
  if (-not $deploymentToken) {
    throw "Azure did not return a Static Web Apps deployment token."
  }

  Write-Host "Deploying frontend and managed API..."
  npx --yes @azure/static-web-apps-cli deploy `
    dist `
    --api-location api `
    --api-language python `
    --api-version 3.11 `
    --env production `
    --deployment-token $deploymentToken
  if ($LASTEXITCODE -ne 0) {
    throw "Static Web Apps deployment failed."
  }

  Write-Host "Deployment complete: $webAppUri"
}

if ($Mode -in @("build", "all")) {
  Invoke-Build
}
if ($Mode -in @("deploy", "all")) {
  Invoke-Deploy
}
