# Deploy to a VM

Morning steps for a real VM. Each step is one command.

## What you need

- A VM: Ubuntu 24.04, 4 vCPU, 8 GB RAM, 30 GB disk. Not on a Tenderly account.
- SSH to the VM as a user with passwordless sudo. Cloud images have one (often `ubuntu`).
- Only port 22 open in the VM's firewall. Nucipal needs no open port: Slack uses an outgoing connection.
- On the laptop: `.env` filled in, and your work committed. Only `git HEAD` is deployed.

## Way 1: one command from the laptop

1. Add an SSH alias to `~/.ssh/config`:

   ```
   Host nucipal-vm
     HostName <VM IP address>
     User ubuntu
     IdentityFile ~/.ssh/<your key>
   ```

2. Check the alias: `ssh nucipal-vm true`
3. Deploy: `make deploy HOST=nucipal-vm`
   - It stops the laptop connector first.
   - It copies `git archive HEAD` to `~/nucipal` on the VM, and `.env` with mode 600.
   - It installs Docker, builds the images on the VM, starts everything and waits for health.
   - The last line says `ready`.
4. Test on the VM: `make e2e-remote HOST=nucipal-vm`
   - It runs the strict happy path there (real Claude, about 2 minutes).
   - Then it puts the VM back to the normal settings (test hooks off, you are invited).

Measured on the simulated VM (arm64, Docker Desktop, 29 Nov, last full test): a fresh VM
to `ready` in 128 s, the bundle path in 140 s, an update with no image change in 11 s, back
to healthy after a reboot in 14 s. A real amd64 VM builds its own images and downloads over 1 GB,
so the first deploy may take a few minutes more. An update that changes code rebuilds
only the changed images.

## Way 2: on the VM, with the bundle

1. On the laptop: `make bundle`. It writes `dist/nucipal-bundle.tar.gz` (the code, `DEPLOYED_COMMIT`, no `.env`).
2. Copy the bundle: `scp dist/nucipal-bundle.tar.gz nucipal-vm:`
3. Copy `.env`: `scp .env nucipal-vm:nucipal.env`
4. Stop the laptop connector: `docker compose stop connector`
5. Log in: `ssh nucipal-vm`
6. Unpack (it makes `~/nucipal`): `tar -xzf nucipal-bundle.tar.gz`
7. Put `.env` in place: `mv ~/nucipal.env ~/nucipal/.env`
8. Set up and start: `cd ~/nucipal && ./deploy/setup-vm.sh`. The last line says `ready`.

Use Way 1 for updates. Way 2 unpacks over old files and does not remove them.

## Updates

1. Commit your change on the laptop.
2. Run `make deploy HOST=nucipal-vm` again.
3. If the change touches the alert rules (`demo/grafana/`), restart Grafana: `ssh nucipal-vm 'cd ~/nucipal && docker compose restart lgtm'`. Grafana reads the rules only at start.

## Good to know

- Only one connector may run at a time. Two connectors both answer Slack. `make deploy` and `make e2e-remote` stop the laptop connector.
- All ports are on 127.0.0.1 only. To open Grafana from the laptop: `ssh -L 3000:127.0.0.1:3000 nucipal-vm`, then open http://localhost:3000.
- Do not change Grafana's admin password. The `lgtm` health check logs in with the default `admin`/`admin`; with another password, `lgtm` stays unhealthy.
- Status: `ssh nucipal-vm 'cd ~/nucipal && docker compose ps'`
- Connector logs: `ssh nucipal-vm 'cd ~/nucipal && docker compose logs --tail=100 connector'`
- A reboot is safe. Docker starts at boot, and every service has `restart: unless-stopped`.
- Test evidence stays on the VM in `~/nucipal/e2e/runs/`. To copy one run: `scp -r nucipal-vm:nucipal/e2e/runs/<folder> e2e/runs/`
- The images are pinned: base images and `grafana/otel-lgtm` by digest, Claude Code by version (`agent/Dockerfile`). The pins are multi-arch, so amd64 and arm64 both work.

## Go back to the laptop

1. Stop the VM connector: `ssh nucipal-vm 'cd ~/nucipal && docker compose stop connector'`
2. Start the laptop: `make up`
3. Check: `curl -s localhost:8070/healthz` shows `"socket_mode":"connected"`.

## If something fails

- `cannot SSH`: check the alias with `ssh nucipal-vm true`.
- `bootstrap failed`: the SSH user needs passwordless sudo.
- A failed deploy leaves the laptop connector stopped. Run `make up` on the laptop to start it again.
- `not healthy after 5 min`: look at `docker compose ps` and the connector logs on the VM.
