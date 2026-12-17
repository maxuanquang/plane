# Plane behind App Gateway

Use the matching App Gateway release and its Plane operations guide. This overlay is for the CE self-hosted Compose bundle with an existing instance. The gateway is the only public entry point. Only its Nginx and Plane's proxy join the private ingress network. Keep the Plane application network isolated from other applications.

1. Build the API, Web, Admin, Live and proxy images at the same revision. Tag them `local/plane-<service>:$PLANE_RELEASE`. Use Compose with `!reset` support. Keep secrets out of Git.
2. Set `PLANE_RELEASE`, `APP_DOMAIN`, `COMPANY_EMAIL_DOMAIN`, `ENTRA_TENANT_ID`, `PLANE_GATEWAY_IP` and `PLANE_CADDY_IP` in a protected copy of the CE environment. The two IPs must be distinct reserved addresses on the internal ingress network. Use the default uploads bucket unless the gateway routing has also been adapted.
3. Restrict access during cutover. Verify the administrator identity and password, existing assignments and pending invitations. Resolve legacy invitations before migration. Stop application writers. Back up the environment, old override, database and invitation table. Verify restoration on an isolated copy.
4. Replace the old override with `compose.gateway.yml` as `docker-compose.override.yml`. Run `docker compose config --quiet`. Confirm that the CE stack publishes no ports. Run `docker compose run --rm --no-deps api python manage.py migrate company_sso 0002 --noinput`. Invalidate pre-cutover Plane sessions.
5. Recreate only the Plane application services. Start the gateway on the loopback port used by the tunnel. Verify anonymous denial, Microsoft login, existing workspaces, a waiting account, invitation acceptance and logout before widening access. Gateway tickets expire after 24 hours. Changes to Entra assignments can take effect on the next authentication.

## Rollback

Restrict ingress first. Stop gateway traffic and Plane writers. With the new API image, migrate `company_sso` back to `0001`. This recreates the old table without historical rows. Restore any archived invitation data from the verified backup if needed. Restore the old environment and override, invalidate sessions, then restart the previous release behind its original access policy. Check identity and workspace counts before opening traffic. Do not overwrite new work with a full database restore.
