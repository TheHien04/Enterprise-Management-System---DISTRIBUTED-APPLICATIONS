# VNPT eContract integration status

The project has an `ESIGN_PROVIDER` switch and a fail-closed VNPT adapter boundary. The default `mock` provider is for isolated demonstrations and requires `DEMO_MODE=true`. `ESIGN_PROVIDER=vnpt` never returns a simulated successful signature; at this stage it returns a clear service-unavailable response until the registered tenant's API workflow is configured and validated.

## What is needed to finish the live adapter

VNPT's official integration guide requires a developer account, registration of the integrating system, and issuance of test `Client_Id`/`Client_Secret` credentials to the administrator email. The test user must also activate eContract in the demo app. VNPT's documented flow then requires testing against the registered tenant and completion of user acceptance before production onboarding. See the official [integration account steps](https://doitac-smartca.vnpt.vn/help/docs/tich-hop/tich-hop-ky-econtract/hop-dong-dien-tu/tao-tai-khoan-tich-hop/) and [eContract integration guide](https://doitac-smartca.vnpt.vn/tich-hop-econtract).

After the test account is issued, confirm with VNPT the API version, test base URL, account/tenant identifiers, supported signing modes, required contract metadata, file transfer requirements, callback authentication, and production cutover process. The integration API material is account/vendor documentation; do not commit its confidential PDF or copy secrets into source control.

## Configuration names

Set these values in a managed secret store or protected deployment environment, never in Git:

- `ESIGN_PROVIDER=vnpt`
- `VNPT_ECONTRACT_BASE_URL`
- `VNPT_CLIENT_ID`
- `VNPT_CLIENT_SECRET`
- `VNPT_CUSTOMER_ACCOUNT_ID`
- `VNPT_CALLBACK_KEY`
- `VNPT_CALLBACK_SECRET`

The values are not enabled as a live connector merely by filling these settings. The adapter remains disabled until the account-specific API flow, document access path, and authenticated callback are implemented and verified in VNPT's test environment. The only completion endpoint in the app is the demo mock endpoint; it is disabled when `ESIGN_PROVIDER=vnpt`.

## Current verification boundary

Unit tests verify missing-configuration behavior, secret-safe error text, and that the adapter does not report readiness without tenant workflow verification. They do not call VNPT. No test account or credentials are present, so live sign-in, contract creation, signing, callback delivery, signed-file retrieval, legal validity, vendor SLA behavior, and production acceptance remain unverified.
