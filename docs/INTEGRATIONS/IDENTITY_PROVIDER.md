# OpenID Connect identity integration

The gateway supports a standards-based OIDC access-token mode. The course demo keeps its isolated password login; shared deployments must use OIDC with demo login disabled. The browser uses Authorization Code with PKCE and a public client. Do not create or ship a browser client secret.

## Required configuration

Set the gateway environment and the matching frontend runtime configuration:

```dotenv
DEMO_MODE=false
AUTH_MODE=oidc
OIDC_ISSUER_URL=https://sso.example.com/realms/logistics
OIDC_AUDIENCE=udpt-api
OIDC_CLIENT_ID=udpt-portal
OIDC_ROLES_CLAIM=realm_access.roles
OIDC_ROLE_MAP_JSON={"logistics-sales":"SALES_STAFF","logistics-manager":"SALES_MANAGER","logistics-legal":"LEGAL","logistics-accounting":"ACCOUNTING","logistics-operations":"OPERATIONS","logistics-director":"DIRECTOR","logistics-admin":"ADMIN"}
OIDC_USER_ID_CLAIM=sub
OIDC_ALLOW_INSECURE_HTTP=false
OIDC_REDIRECT_URI=https://portal.example.com/auth/callback
OIDC_SCOPE=openid profile email
```

The role-map JSON values must be one of the application's seven known roles. `OIDC_USER_ID_CLAIM` must be a stable, signed claim. The default `sub` is recommended; use the same claim value for workflow assignee IDs. The gateway rejects non-RS256 tokens, wrong issuer/audience, expired tokens, unknown signing keys, and identities without a mapped application role. Discovery/JWKS requests use HTTPS, short timeouts, no redirects, and bounded in-memory caches. Insecure HTTP is accepted only for explicitly enabled local hostnames.

Register the SPA as a public client at the identity provider with:

- Authorization Code flow enabled and PKCE method `S256` required.
- The exact redirect URI `https://portal.example.com/auth/callback` and post-logout URI `https://portal.example.com/login`.
- Exact trusted web origins for the deployed frontend.
- An access-token audience mapper that includes `udpt-api`.
- The configured role claim in the **access token**. Map provider groups/roles explicitly; do not put arbitrary groups directly into UDPT's role claim.

The gateway validates signed access tokens server side and returns its trusted display name and mapped roles from `/api/v1/auth/session`. Frontend authorization is only presentation; every protected API operation remains role-checked by the gateway and owning service. The browser keeps access/refresh tokens in memory only. OIDC request state and PKCE verifier use tab-scoped `sessionStorage`; they are not bearer tokens.

## Workflow assignee configuration

OIDC subjects are not the demo usernames (`manager01`, `legal01`, etc.). Configure each approver ID using the same claim selected by `OIDC_USER_ID_CLAIM`:

```dotenv
WORKFLOW_ROLE_ASSIGNEES_JSON={"SALES_MANAGER":"<manager-sub>","LEGAL":"<legal-sub>","ACCOUNTING":"<accounting-sub>","DIRECTOR":"<director-sub>","OPERATIONS":"<operations-sub>","ADMIN":"<admin-sub>"}
WORKFLOW_SALES_REVIEWER_IDS=<sales-reviewer-sub-1>,<sales-reviewer-sub-2>
```

The workflow service fails closed if a role has no mapped user or fewer than two independent sales reviewers are configured. Treat these identifiers as governed identity configuration and review them when staff change roles.

For Kubernetes, set the public OIDC and workflow mapping values in `gateway-config`. The base gateway intentionally fails startup until a valid HTTPS issuer, client ID, role map, and audience are configured. Provision the remaining service and database secrets through the deployment's secret manager. The `course-demo` overlay switches back to `AUTH_MODE=demo` and must stay isolated from the public internet.

## Verification scope

Unit tests generate signed RSA tokens and verify good claims, role mapping, invalid audience, invalid signature, unsupported algorithm, and unmapped identities without contacting a real IdP. This confirms the gateway's validation logic; it does not verify the organisation's issuer, MFA policy, group sync, user lifecycle, or production browser redirect allowlists. Those require the actual tenant and its operator.
