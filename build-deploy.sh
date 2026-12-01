#!/usr/bin/env sh
set -eu

mode="all"
mode_selected=0

usage() {
  cat <<'EOF'
Usage: ./build-deploy.sh [--build | --deploy | --all] [options]

Options:
  --build                 Build the static app only.
  --deploy                Provision and deploy the existing build.
  --all                   Build, provision, and deploy (default).
  --help                  Show this help.
EOF
}

set_mode() {
  if [ "$mode_selected" -eq 1 ]; then
    echo "Choose only one of --build, --deploy, or --all." >&2
    exit 2
  fi
  mode="$1"
  mode_selected=1
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --build|--deploy|--all)
      set_mode "${1#--}"
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

cd "$(dirname "$0")"

run_build() {
  echo "Building Dilan Stories..."
  if command -v python3 >/dev/null 2>&1 && python3 --version >/dev/null 2>&1; then
    python3 scripts/build.py
  elif command -v python >/dev/null 2>&1 && python --version >/dev/null 2>&1; then
    python scripts/build.py
  elif command -v py >/dev/null 2>&1 && py -3 --version >/dev/null 2>&1; then
    py -3 scripts/build.py
  else
    echo "Python 3 is required for the build." >&2
    exit 1
  fi
}

assert_azure_login() {
  if ! command -v az >/dev/null 2>&1; then
    echo "Azure CLI is required. Install 'az' and run 'az login'." >&2
    exit 1
  fi
  if ! az account show --output none; then
    echo "No active Azure CLI session was found. Run 'az login' and retry." >&2
    exit 1
  fi
}

run_deploy() {
  assert_azure_login

  location="$(grep -A2 '"location"' infra/main.parameters.json | \
    sed -n 's/.*"value"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
  if [ -z "$location" ]; then
    echo "infra/main.parameters.json must define a location." >&2
    exit 1
  fi

  echo "Provisioning dilan-stories-rg in $location with the current Azure CLI session..."

  deployment_outputs="$(az deployment sub create \
    --location "$location" \
    --name "dilan-stories-deploy-$location" \
    --template-file infra/main.bicep \
    --parameters @infra/main.parameters.json \
    --query "[properties.outputs.RESOURCE_GROUP_NAME.value,properties.outputs.SERVICE_WEB_NAME.value,properties.outputs.SERVICE_WEB_URI.value]" \
    --output tsv)"
  resource_group="$(printf '%s\n' "$deployment_outputs" | sed -n '1p')"
  web_app_name="$(printf '%s\n' "$deployment_outputs" | sed -n '2p')"
  web_app_uri="$(printf '%s\n' "$deployment_outputs" | sed -n '3p')"

  if [ -z "$resource_group" ] || [ -z "$web_app_name" ] || [ -z "$web_app_uri" ]; then
    echo "Bicep provisioning did not return the expected deployment outputs." >&2
    exit 1
  fi
  if [ ! -f dist/index.html ]; then
    echo "dist/index.html is missing. Run with --build or --all first." >&2
    exit 1
  fi
  if [ ! -f api/reactions_core.py ]; then
    echo "api/reactions_core.py is missing; the managed API cannot be deployed." >&2
    exit 1
  fi

  rm -rf api/.python_packages
  if command -v python3 >/dev/null 2>&1 && python3 --version >/dev/null 2>&1; then
    python3 -m pip install --no-compile --upgrade \
      --only-binary=:all: \
      --platform manylinux2014_x86_64 \
      --python-version 3.11 \
      --implementation cp \
      --target api/.python_packages/lib/site-packages \
      "azure-cosmos==4.14.0"
  elif command -v python >/dev/null 2>&1 && python --version >/dev/null 2>&1; then
    python -m pip install --no-compile --upgrade \
      --only-binary=:all: \
      --platform manylinux2014_x86_64 \
      --python-version 3.11 \
      --implementation cp \
      --target api/.python_packages/lib/site-packages \
      "azure-cosmos==4.14.0"
  elif command -v py >/dev/null 2>&1 && py -3 --version >/dev/null 2>&1; then
    py -3 -m pip install --no-compile --upgrade \
      --only-binary=:all: \
      --platform manylinux2014_x86_64 \
      --python-version 3.11 \
      --implementation cp \
      --target api/.python_packages/lib/site-packages \
      "azure-cosmos==4.14.0"
  else
    echo "Python 3 is required to package API dependencies." >&2
    exit 1
  fi

  deployment_token="$(az staticwebapp secrets list \
    --resource-group "$resource_group" \
    --name "$web_app_name" \
    --query properties.apiKey \
    --output tsv)"
  if [ -z "$deployment_token" ]; then
    echo "Azure did not return a Static Web Apps deployment token." >&2
    exit 1
  fi

  echo "Deploying frontend and managed API..."
  npx --yes @azure/static-web-apps-cli deploy \
    dist \
    --api-location api \
    --api-language python \
    --api-version 3.11 \
    --env production \
    --deployment-token "$deployment_token"

  if [ -n "$web_app_uri" ]; then
    echo "Deployment complete: $web_app_uri"
  else
    echo "Deployment complete for $web_app_name."
  fi
}

case "$mode" in
  build) run_build ;;
  deploy) run_deploy ;;
  all) run_build; run_deploy ;;
esac
