# Security policy

Do not publish vulnerability details in public issues. If private vulnerability reporting is enabled
for this repository, use GitHub Security Advisories:
<https://github.com/orbit-projects/orbit-cloud-ibm/security/advisories/new>. If that private channel
is unavailable, contact maintainers privately through GitHub. No repository setting is implied by
this document.

Include the affected package version or commit, component, impact, safe reproduction, and any
mitigation identified. Redact API keys, access tokens, account IDs, CRNs, personal data, and
production endpoints. Do not attach production records.

This alpha package has no stable support SLA. The adapter handles account identifiers, IAM API keys,
bearer tokens, and resource CRNs. Keep
credentials in a secret manager or workload environment, grant only Global Search read access,
retain HTTPS certificate verification, and avoid logging scopes, CRNs, cursors, tokens, or raw
provider responses. No memory-zeroization guarantee is made for Python secret strings.
