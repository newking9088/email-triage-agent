# Security policy

## Report a vulnerability

Do not open a public issue. On GitHub, open the **Security** tab of this repository and select **Report a vulnerability**. The report stays private.

Include the version, the steps to reproduce the problem, and what an attacker could do with it. Use fictional email in examples.

This project is a reference system maintained on a best-effort basis, with no promised response time.

## Checks

Every pull request is [scanned](.github/workflows/scan.yml) for committed secrets, and a weekly run scans the whole history. The same workflow reports high and critical vulnerabilities in the locked dependencies, without blocking a merge.

## Supported versions

Only the latest release receives fixes.

## Known limits

There is no login, so the app is for local use. [Risks and controls](docs/architecture.md#11-risks-and-controls) lists what is and is not covered.
