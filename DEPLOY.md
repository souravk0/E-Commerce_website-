# Baycart · Azure student preview

Public, noncommercial portfolio preview. The catalog and registration work. Checkout is disabled. There are no preset users, sample orders, payment secrets or administrator passwords. Use a new database. Local fixtures stay local.

## 1. Confirm eligibility and cost before provisioning

- Check [Azure for Students](https://azure.microsoft.com/en-in/free/students) and [offer terms](https://azure.microsoft.com/en-in/pricing/offers/ms-azr-0170p/). The offer lists USD 100 credit for the first 12 months without a card, subject to student verification. Keep the spending limit enabled. Never upgrade to pay-as-you-go for this demo.
- Confirm the subscription's remaining allowance, region and quotas in the portal. Look for the 12-month monthly MySQL Flexible Server allowance (750 B1ms hours, 32 GB storage and 32 GB backup) and eligible Linux VM hours, e.g. B1s. Check disk, DNS, public IP, backup, logging and traffic costs separately. Skip paid add-ons, HA and replicas. Stop if any item risks out-of-pocket charges. Configure budget alerts and an expiry reminder. Alerts alone do not cap costs.
- Only proceed after authorization. Use one dedicated resource group. Delete unused resources after the demo following a backup and approval. A stopped VM can still incur storage and IP costs.

## 2. Private network and database

1. Use one small Linux VM with Docker Engine 28+ and Compose v2, plus Caddy on the host. Restrict administrative access to a trusted management path. Allow public web access on TCP 80/443 only. Point an existing DNS hostname at the VM. Avoid a stale AAAA record.
2. Create MySQL Flexible Server in a separate delegated subnet of the same VNet, with private DNS linked, public access disabled and secure transport required. Allow 3306 only from the application subnet. Use the server's original MySQL FQDN for certificate verification. From the VM confirm it resolves to a private address.
3. Via a private TLS-verified administration session create an empty utf8mb4 database named market. Provision a dedicated password-authenticated user with schema-only privileges for Django migrations and CRUD. Do not pass the server administrator login to the app. Back up before subsequent migrations. This image migrates at startup, so use a single replica.
4. Follow [Microsoft's TLS guidance](https://learn.microsoft.com/en-us/azure/mysql/flexible-server/security-tls-how-to-connect). Combine the current official PEM roots (DigiCert Global Root G2 and Microsoft RSA Root Certificate Authority 2017 for Azure public cloud) into /etc/baycart/azure-roots.pem. Verify their fingerprints against the publishers, keep the file readable by container UID 10001 and monitor rotations. Never disable hostname validation.

## 3. Start privately

From the checked-out upgrade/blue-market branch, use a private environment file outside the checkout. The following creates a new one without overwriting an existing file.

```sh
umask 077
ENV_FILE="$HOME/.baycart-production"
(set -C; printf 'SECRET_KEY=%s\nDB_CA_FILE=/etc/baycart/azure-roots.pem\n' "$(openssl rand -hex 48)" > "$ENV_FILE")
```

Use a private editor to add HOST (lowercase public DNS name only), DB_HOST (server FQDN), DB_USER and DB_PASSWORD as Compose key=value entries. Use single quotes for literal values containing dollar signs. Keep mode 600. Avoid shell history, logs and chat for secrets. Limit Docker access to trusted operators. Use a clean shell without conflicting exported variables.

```sh
baycart_compose() {
  docker compose --env-file "$ENV_FILE" -f compose.azure.yaml "$@"
}
baycart_compose config --quiet
baycart_compose up -d --build
baycart_compose logs --tail 25 web
baycart_compose exec web python manage.py check --deploy
baycart_compose exec web python verify_public.py
```

Wait for Gunicorn before the checks. The standalone file starts one worker, binds only 127.0.0.1:8000 and mounts the CA read-only. No database container or database port is published. The preflight expects zero users and orders and checks database encryption, 140 products, secure cookie settings, HTTPS redirection and staff-only reporting. Run once before opening the site. HSTS covers this host only. The subdomain and preload warnings remain intentional unless the whole domain is ready.

## 4. Publish and verify

Set only HOST in Caddy's service environment, matching Django. Install the repository Caddyfile as /etc/caddy/Caddyfile on the dedicated VM. Validate with the same HOST environment and reload Caddy. Caddy terminates HTTPS, sets forwarded protocol and overwrites the client IP header. Never expose Gunicorn directly.

```sh
curl -I "http://$HOST/"
curl -fsSI "https://$HOST/"
curl -fsS "https://$HOST/api/state" | python3 -c 'import json,sys; s=json.load(sys.stdin); assert len(s["products"])==140 and s["mode"]=="Unavailable"'
```

Set HOST in the verification shell to the public hostname first. Check the redirect, trusted certificate, HSTS and Secure CSRF cookie. Confirm externally that 3306 and 8000 are inaccessible. Leave staff accounts unprovisioned unless needed. If verification fails, close ingress, inspect private logs and use baycart_compose down. This leaves managed MySQL intact.

If Azure eligibility or limits fail, defer deployment. An [Oracle Always Free VM](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) with the bundled MySQL stack is a separate fallback subject to capacity, card verification and explicit approval.
