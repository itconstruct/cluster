# AGENTS.md

Rules for AI agents and other automation working in this repository.
This is the **production** cluster. Try risky changes on the test cluster first
(`itconstruct/test-cluster`).

## Working rules

1. **Every change is a pull request** for the owner's review.
   One small step per PR. The owner merges; agents never merge or push to `main`.
   Only squash merges are allowed.
2. **No live cluster changes without a repo commit.** Git is the source of truth;
   Flux applies what is merged. If something can't be done through Git, give the
   owner the command instead of running it.
3. **Cluster access is read-only.** Allowed:
   - `kubectl get`, `kubectl describe`, `kubectl logs`, `kubectl events`
   - `flux get ...`
   - `talosctl health` and other read-only `talosctl` queries
   - `helm template`, `helm diff` (no install, upgrade or rollback)

   Not allowed: `apply`, `patch`, `edit`, `delete`, `scale`, `drain`, `cordon`,
   `exec`, `helm install/upgrade`, `talosctl apply-config/upgrade/reboot`.
4. **Don't run `flux reconcile` after a merge.** The GitHub webhook triggers it,
   and Flux also checks the repo once an hour.
   Watch progress with `flux get hr -A --watch` instead.
5. **This repository is public.** No real domains, addresses, names or secrets in
   files, docs, commit messages or PR text. Use `${DOMAIN_0}` and the other
   variables in manifests, and `example.com` or `192.0.2.10` in text.
   Secrets are SOPS-encrypted; never commit a decrypted file.
6. **Don't touch** `kubeconfig`, `talosconfig` or the SOPS age key, and don't
   print their contents.
7. **Don't repeat upstream defaults.** Only set a value when it differs from the
   chart's default or is required.

## Verifying a change

- Render Helm values with `helm template` before opening a PR, and say in the PR
  what was checked.
- Some chart values are passthrough, so a typo will not fail rendering. Check the
  rendered output itself.
- The "Render and validate" check sometimes fails with
  `cache: context deadline exceeded`. That is a slow download, not an error in
  the change: rerun it.
- After merge, watch `flux get hr -A --watch` and report the result.

## Environment

- Talos Linux on ESXi, set up with TrueForge ClusterTool 5; GitOps with Flux,
  which follows `main`.
- Three control-plane nodes that also run the apps.
- CNI is Cilium, which also replaces kube-proxy.
- Storage is Longhorn with three copies of each volume. Media, photos and
  documents are on a NAS over NFS and are not in the cluster's backups.
- Cluster CLI tools (`kubectl`, `flux`, `talosctl`, `helm`) run on the
  `devops-prod` host, which is managed with Ansible.

## Publishing an app

- `envoy-internal` serves the home network, `envoy-external` serves apps reached
  through the Cloudflare Tunnel. Don't expose an app externally unless asked.
- **Every address has its own certificate.** Add an HTTPS listener for the
  address to the Gateway in `networking/envoy-gateway/app/envoy.yaml`;
  cert-manager then requests it. Don't use a shared wildcard.
- Let's Encrypt allows 50 new certificates per domain per week.

## Backups and restores

- Volumes are backed up with VolSync and databases with CloudNativePG, both to
  Backblaze B2. Some volumes, such as caches, are left out on purpose.
- The restic password can't be changed in place: existing backups only open with
  the password they were made with.
- **Work in small groups.** Turning on backups or restoring many apps at once
  overloads the storage, and running apps restart or fail. Do a few at a time
  and wait until they finish.
- Changing a chart's values restarts that app, also when only backup settings
  change.
- After restoring a database, make a new full backup before relying on it.

## Repository layout

- `kubernetes/apps/` – Flux-managed apps, grouped by type (`documents`,
  `external-services`, `flux-system`, `home-automation`, `kube-system`, `media`,
  `networking`, `observability`, `other`, `system`). Put a new app in the group
  that fits. Each app has a `ks.yaml` and an `app/` folder.
- `kubernetes/apps/external-services/` – addresses for devices outside the
  cluster.
- `kubernetes/components/` – shared pieces apps include. A new app needs
  `discord-alerts` in the `kustomization.yaml` that holds its `namespace.yaml`.
- `kubernetes/config/` – `cluster-secrets`, the encrypted settings used as
  `${VARIABLE}` in the apps. A new variable also needs a dummy value in
  `ci/flate/inputs.yaml`.
- `kubernetes/flux-entry/` – where Flux starts, with the defaults shared by all
  Helm releases.
- `kubernetes/repositories/` – Flux Helm and OCI repository sources.
- `talos/` – Talos configuration for ClusterTool.
- `.github/renovate.json5` – Renovate config.
