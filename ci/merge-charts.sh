#!/usr/bin/env bash
# Merges Renovate's TrueCharts updates that are green and at least 3 days old.
# Renovate can't do this itself: it can't read release dates from this registry.
set -euo pipefail

registry=oci.trueforge.org/truecharts
# These have a database (Open Archiver uses app-template), so they're merged by hand
by_hand=" app-template blocky gatus grafana immich nextcloud paperless-ngx "
min_age=$((3 * 24 * 60 * 60))
pause=240 # seconds between merges, so apps don't all restart together

# Monday, Wednesday and Friday from 0:30 to 10:30, so it's done before the 11:05 database backups.
# Runs started by hand can merge at any time.
in_window() {
  [[ $GITHUB_EVENT_NAME == schedule ]] || return 0
  local day now
  read -r day now < <(TZ=Australia/Sydney date '+%u %H%M')
  [[ $day == [135] ]] && ((10#$now >= 30 && 10#$now < 1030))
}

if ! in_window; then
  echo "Outside the window, nothing to do" | tee -a "$GITHUB_STEP_SUMMARY"
  exit
fi

report() { echo "| $1 | #$2 | $3 |" | tee -a "$GITHUB_STEP_SUMMARY"; }

chart_at() { # path, commit
  gh api -H 'Accept: application/vnd.github.raw' "repos/$GITHUB_REPOSITORY/contents/$1?ref=$2" |
    yq '.spec.chart.spec | .sourceRef.name + " " + .chart + " " + .version'
}

release_date() { # chart, version
  for _ in 1 2 3; do
    timeout 60 docker buildx imagetools inspect --raw "$registry/$1:$2" |
      jq -er '.annotations["org.opencontainers.image.created"]' && return
    sleep 5
  done
  return 1
}

printf '| Update | PR | Result |\n| --- | --- | --- |\n' >> "$GITHUB_STEP_SUMMARY"
ready=$RUNNER_TEMP/ready
: > "$ready"

prs=$(gh pr list --base main --author app/renovate --limit 200 \
  --json number,headRefName,headRefOid,isDraft,isCrossRepository,files,statusCheckRollup \
  --jq '.[]
    | select((.isDraft or .isCrossRepository) | not)
    | select(.headRefName | startswith("renovate/flux-"))
    | select((.files | length) == 1 and .files[0].additions == 1 and .files[0].deletions == 1)
    | [.number, .headRefOid, .files[0].path,
       ([.statusCheckRollup[] | select(.name == "Render and validate") | .conclusion] | last // "missing")]
    | @tsv')

while IFS=$'\t' read -r number commit path check; do
  [[ $path == kubernetes/*/helm-release.yaml ]] || continue
  read -r source chart new < <(chart_at "$path" "$commit")
  read -r _ old_chart old < <(chart_at "$path" main)
  [[ $source == truecharts ]] || continue
  update="$chart $old → $new"
  if [[ $chart != "$old_chart" || ${new%%.*} != "${old%%.*}" || $new == "$old" ]]; then
    report "$update" "$number" "skipped: not a minor or patch update"
  elif [[ $by_hand == *" $chart "* ]]; then
    report "$update" "$number" "skipped: merged by hand"
  elif [[ $check != SUCCESS ]]; then
    report "$update" "$number" "skipped: its check isn't green"
  elif ! date=$(release_date "$chart" "$new") || ! released=$(date -d "$date" +%s); then
    report "$update" "$number" "skipped: no release date found"
  elif (($(date +%s) - released < min_age)); then
    report "$update" "$number" "skipped: too new, released $date"
  else
    echo "$chart $new $number $commit $date $old" >> "$ready"
  fi
done <<< "$prs"

last_chart=
merged=0
while read -r chart new number commit date old <&3; do
  update="$chart $old → $new"
  if [[ $chart == "$last_chart" ]]; then
    report "$update" "$number" "skipped: a newer version is ready"
    continue
  fi
  last_chart=$chart
  if [[ $DRY_RUN == true ]]; then
    report "$update" "$number" "would merge, released $date"
    continue
  fi
  ((merged == 0)) || sleep "$pause"
  if ! in_window; then
    report "$update" "$number" "skipped: the window has closed, tries again next time"
  elif gh pr merge "$number" --squash --match-head-commit "$commit"; then
    report "$update" "$number" "merged, released $date"
    merged=$((merged + 1))
  else
    report "$update" "$number" "skipped: GitHub refused the merge"
  fi
done 3< <(sort -k1,1 -k2,2Vr "$ready")
