#!/usr/bin/env bash
# Everything Terraform cannot do: secrets, the image, data, checks, teardown.
#
# The rule this project follows is that Terraform owns resources and this script
# owns everything that is not a resource — a build artefact, a secret value, a
# pipeline run. If you find yourself adding an `aws create-*` call to this file,
# it belongs in infra/ instead.
#
#   ./scripts/aws_deploy.sh preflight     # credentials, state, key present
#   ./scripts/aws_deploy.sh secret        # put the OpenRouter key where ECS reads it
#   ./scripts/aws_deploy.sh image         # build, push, verify digest in ECR
#   ./scripts/aws_deploy.sh deploy        # restart the service, wait for healthy
#   ./scripts/aws_deploy.sh data --yes    # load the mart into RDS (opens the DB temporarily)
#   ./scripts/aws_deploy.sh smoke         # end-to-end checks against the ALB
#   ./scripts/aws_deploy.sh destroy --yes # empty ECR, then terraform destroy
#   ./scripts/aws_deploy.sh all           # secret -> image -> deploy

set -euo pipefail
cd "$(dirname "$0")/.."

STAGE="${1:-all}"
CONFIRM="${2:-}"
REGION="${AWS_REGION:-us-east-1}"
ENVIRONMENT="${CRP_ENV:-pilot}"
# The image tag is the commit. "latest" cannot answer "what is deployed?".
TAG="${CRP_TAG:-$(git rev-parse --short HEAD)}"

CLUSTER="crp-${ENVIRONMENT}"
SERVICE="crp-${ENVIRONMENT}-api"
WORKER="crp-${ENVIRONMENT}-worker"

# Terraform state was written with these values; every command must match them
# or `apply` would change resources and `destroy` would take a snapshot.
TF_ARGS=(
  -var "region=${REGION}"
  -var "api_desired_count=1"
  -var "db_skip_final_snapshot=true"
  -var "bucket_force_destroy=true"
  # Every command agrees on the tag, so a bare `terraform apply` cannot quietly
  # put :latest back on the service.
  -var "image_tag=${TAG}"
)

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
warn() { printf '\033[33m%s\033[0m\n' "$*"; }
die() { printf '\033[31m%s\033[0m\n' "$*" >&2; exit 1; }
need_confirm() {
  [ "$CONFIRM" = "--yes" ] || die "$1 needs --yes: it spends money or destroys state."
}

tf() { terraform -chdir=infra "$@" "${TF_ARGS[@]}"; }
out() { terraform -chdir=infra output -raw "$1"; }

require_state() {
  [ -f infra/terraform.tfstate ] || die "no Terraform state; run terraform apply first"
  ECR="$(out ecr_repository)"
  API="$(out api_url)"
  BUCKET="$(out data_bucket)"
  SECRET_ARN="$(out openrouter_secret)"
  DB_SECRET_ARN="$(out database_url_secret)"
}

stage_preflight() {
  say "preflight"
  aws sts get-caller-identity --region "$REGION" --query Account --output text \
    | sed 's/^/  account : /'
  require_state
  printf '  region  : %s\n  api     : %s\n  ecr     : %s\n' "$REGION" "$API" "$ECR"
  grep -q '^OPENROUTER_API_KEY=.\+' .env || die "OPENROUTER_API_KEY is empty in .env"
  echo "  key     : present in .env"
  warn "  cost    : ~\$0.05/hour while the ALB and RDS exist. Destroy when finished."
}

stage_secret() {
  say "secret"
  local key
  key="$(grep '^OPENROUTER_API_KEY=' .env | cut -d= -f2-)"
  [ -n "$key" ] || die "OPENROUTER_API_KEY is empty in .env"
  aws secretsmanager put-secret-value \
    --region "$REGION" --secret-id "$SECRET_ARN" \
    --secret-string "$key" --query VersionId --output text \
    | sed 's/^/  version : /'
}

stage_image() {
  say "image"
  local repo="${ECR#*/}"
  docker build -t "${ECR}:${TAG}" . >/dev/null
  aws ecr get-login-password --region "$REGION" \
    | docker login --username AWS --password-stdin "${ECR%%/*}" >/dev/null
  docker push "${ECR}:${TAG}" 2>&1 | tail -1
  aws ecr describe-images --region "$REGION" --repository-name "${repo#*/}" \
    --image-ids imageTag="$TAG" --query 'imageDetails[0].imageDigest' --output text \
    | sed 's/^/  digest  : /'
}

stage_deploy() {
  say "deploy ${TAG}"
  # The task definition is a resource, so the tag goes through Terraform; a
  # force-new-deployment would keep running whatever the definition already said.
  tf apply -auto-approve >/dev/null
  echo "  task definition updated"
  echo "  waiting for stability (up to 10 minutes)"
  aws ecs wait services-stable --region "$REGION" --cluster "$CLUSTER" \
    --services "$SERVICE" || die "service did not stabilise; check the task events"
  for _ in $(seq 1 30); do
    if curl -sf "${API}/health" >/dev/null 2>&1; then
      echo "  health  : $(curl -s "${API}/health")"
      return
    fi
    sleep 5
  done
  die "service is stable but /health does not answer"
}

stage_data() {
  need_confirm "data"
  require_state
  local my_ip db_url
  my_ip="$(curl -s https://checkip.amazonaws.com | tr -d '\n')"
  save="false"
  restore() {
    if [ "$save" = "true" ]; then
      say "closing the database"
      tf apply -auto-approve -var "db_publicly_accessible=false" \
        -var 'db_ingress_cidrs=[]' >/dev/null
    fi
  }
  trap restore EXIT INT TERM

  say "opening the database to ${my_ip}/32"
  tf apply -auto-approve -var "db_publicly_accessible=true" \
    -var "db_ingress_cidrs=[\"${my_ip}/32\"]" >/dev/null
  save="true"

  db_url="$(aws secretsmanager get-secret-value --region "$REGION" \
    --secret-id "$DB_SECRET_ARN" --query SecretString --output text)"
  echo "  waiting for the endpoint"
  for _ in $(seq 1 30); do
    CRP_DATABASE_URL="$db_url" uv run python -c "
import os
from sqlalchemy import create_engine, text
engine = create_engine(os.environ['CRP_DATABASE_URL'], connect_args={'connect_timeout': 3})
with engine.connect() as connection:
    connection.execute(text('select 1'))
" >/dev/null 2>&1 && break
    sleep 5
  done

  say "loading the mart (10 stages, several minutes)"
  for stage in wards climate mart precip precipitation exposure flood flood-exposure fire-density trends; do
    printf '  %-16s' "$stage"
    CRP_DATABASE_URL="$db_url" CRP_DOCUMENTS_DSN="$db_url" \
      uv run climate-resilience "$stage" >/dev/null
    echo "done"
  done
  printf '  %-16s' "documents"
  CRP_DOCUMENTS_DSN="$db_url" uv run climate-resilience documents --rebuild >/dev/null
  echo "done"
}

stage_smoke() {
  say "smoke"
  require_state
  API_KEY="$(aws secretsmanager get-secret-value --region "$REGION" \
    --secret-id "$(out api_key_secret)" --query SecretString --output text)"
  local health
  health="$(curl -s "${API}/health")"
  echo "  health   : $health"
  echo "$health" | grep -q '"mart_rows":0' && die "the mart is empty; run the data stage"

  local remote local_value
  remote="$(curl -s -H "x-api-key: ${API_KEY}" \
    "${API}/indicators/population_count_worldpop?scope_id=place:umlazi" \
    | uv run python -c 'import json,sys; print(round(json.load(sys.stdin)["envelopes"][0]["value"]))')"
  local_value="$(uv run python -c '
from climate_resilience.config import get_settings
from climate_resilience.store import repository
from climate_resilience.tools import get_indicator
e = repository.make_engine(get_settings().database_url)
print(round(get_indicator(e, indicator_id="population_count_worldpop", scope_id="place:umlazi").envelopes[0].value))
')"
  printf '  umlazi   : cloud %s, local %s\n' "$remote" "$local_value"
  [ "$remote" = "$local_value" ] || die "cloud and local disagree"

  say "assistant"
  curl -s -X POST "${API}/ask" -H "x-api-key: ${API_KEY}" -H 'content-type: application/json' \
    -d '{"question":"How many people live in Umlazi?"}' \
    | uv run python -c 'import json,sys; d=json.load(sys.stdin); print("  answer   :", d["answer"]["text"][:90], "\n  seconds  :", round(d["seconds"],2))'

  say "report"
  local job
  job="$(curl -s -X POST "${API}/reports" -H "x-api-key: ${API_KEY}" -H 'content-type: application/json' \
    -d '{"scope_id":"ethekwini","process_now":true}')"
  echo "$job" | sed 's/^/  /'
  local id
  id="$(echo "$job" | uv run python -c 'import json,sys; print(json.load(sys.stdin)["job_id"])')"
  curl -sL -H "x-api-key: ${API_KEY}" "${API}/reports/${id}/file" --output /tmp/smoke.pdf
  head -c 4 /tmp/smoke.pdf | grep -q '%PDF' \
    && echo "  pdf      : ok ($(wc -c < /tmp/smoke.pdf) bytes)" \
    || die "report is not a PDF"
}

stage_destroy() {
  need_confirm "destroy"
  require_state
  say "emptying ECR (a repository with images refuses to delete)"
  local repo
  repo="$(echo "${ECR}" | cut -d/ -f2)"
  aws ecr delete-repository --region "$REGION" --repository-name "$repo" \
    --force --query 'repository.repositoryName' --output text 2>/dev/null || true
  # Terraform will now fail to find it, which is what we want: nothing left to
  # bill for. The state entry is removed on the next apply."

  say "terraform destroy"
  tf destroy -auto-approve
}

case "$STAGE" in
  preflight) stage_preflight ;;
  secret)    require_state; stage_secret ;;
  image)     require_state; stage_image ;;
  deploy)    require_state; stage_deploy ;;
  data)      stage_data ;;
  smoke)     stage_smoke ;;
  destroy)   stage_destroy ;;
  all)
    stage_preflight
    stage_secret
    stage_image
    stage_deploy
    ;;
  *)
    die "unknown stage: $STAGE (preflight|secret|image|deploy|data|smoke|destroy|all)"
    ;;
esac
