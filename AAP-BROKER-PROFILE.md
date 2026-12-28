# Agent Authorization Protocol, Broker & Resolution Layer

## Resolving Agent Trust Into Resource Access Without Exposing Credentials

**Version:** 0.5.0-draft plus unreleased changes (see [Unreleased] in [CHANGELOG.md](./CHANGELOG.md))
**Authors:** OpenA2A
**Date:** October 2026
**Status:** Draft companion to [`AAP-SPEC.md`](./AAP-SPEC.md). Intended for the IETF Internet-Draft.

> **This is the resolution/enforcement layer of AAP.** The AAP token model, Agent Identity
> Token (AIT), Capability Grant Token (CGT), Delegation Assertion (DA), Behavioral Attestation
> Claim (BAC), federation, and revocation propagation, is defined in [`AAP-SPEC.md`](./AAP-SPEC.md).
> This document defines how an agent *obtains and exercises* those tokens without the credential
> value ever entering its reasoning context. Concept mapping is in §0.

---

## 0. Relationship to the AAP token model

This profile introduces no parallel credential format; it consumes the AAP tokens defined in
[`AAP-SPEC.md`](./AAP-SPEC.md). The vocabulary maps as follows:

| This document | AAP-SPEC.md token model |
|---|---|
| The presented ATX (subject claim) | the credential the **Agent Identity Token (AIT)** references |
| The **broker assertion** the broker mints from the ATX | a **Capability Grant Token (CGT)** / **Delegation Assertion (DA)** |
| **Exchange** mode (RFC 8693 token exchange) | a realization of the **Delegation Assertion (DA)** ("analogous to RFC 8693") |
| Revocation via the cached, federated CRL | the **Revocation Propagation Protocol** (AAP-SPEC §7.2) |
| The local **grant revocation list** (Section 6.9) | AAP-SPEC §7.3, keyed by `jti` and `sub`, cascading through DA chains |
| The **presentation binding** step (Section 6.8) | the `cnf` claim of the CGT/DA (AAP-SPEC §4.6) |
| The **effective grant** the broker enforces | the `authorization_details` claim (AAP-SPEC §4.4) |
| The **session label** the broker maintains (Section 6.10) | the `session_label` claim of the L3 BAC (AAP-SPEC §6.4) |
| Trust level / scan summary / issuer chain used in policy | claims carried by the AIT/ATX |

Where this document says "broker assertion," read "the CGT/DA the broker mints." Where it says
"ATX," read "the credential the AIT references." The broker is the component that mints, exchanges,
and enforces the AAP tokens.

---

## Abstract

The Agent Trust Protocol (ATP) answers *who an agent is* and *what it is trusted to be*. The Agent
Trust eXtension (ATX) is the signed credential that carries that trust. This **broker & resolution
layer of AAP** resolves an agent's trust into concrete, scoped access to a real downstream resource,
**without the credential value ever entering the agent's reasoning context, and therefore without it
ever reaching a language model provider.**

AAP separates two things that are routinely and dangerously conflated. The *policy decision*,
whether an agent holding a given trust class may use a resource, is expressed against the portable,
signed ATX. The *policy enforcement*, turning that decision into a usable credential for a specific
backend, is performed locally by a **broker** that the resource operator controls. An agent emits
only an abstract **grant reference** of the form `grant://name`. The broker verifies the agent's
ATX, evaluates local policy, obtains a scoped credential through one of three credential-provider
modes, performs the requested operation, and returns only the *result*. No secret, no temporary
credential, no backend address, and no vendor name is ever placed where the agent, or its model,
can read it.

This specification defines the grant reference, the Credential Provider Interface (CPI) and its
three modes (Retrieve, Assume, Exchange), the resolution flow (including, from 0.4, the presentation
binding step, the local grant revocation list, and the three data clearance rules), the
federation-aware policy grammar, and the future-proofing rules (version negotiation, cryptographic agility, extensible claims,
abstract identifiers, layer separation, and pluggable transport) that let AAP evolve for decades
without a credential redesign.

AAP is designed to complement, not replace, existing standards:

- **ATP / ATX**, AAP consumes the ATX as its subject claim. It does not redefine identity, trust
  scoring, revocation, or the transparency log; it reuses them.
- **OAuth 2.0 Token Exchange (RFC 8693)**, the Exchange mode is a profile of RFC 8693. The broker
  acts as an OAuth-style authorization-server client performing a token exchange for a scoped
  downstream token.
- **OAuth 2.0 / OpenID Connect**, in Exchange and Assume modes the broker acts as its own
  OIDC-style identity provider, minting short-lived assertions the downstream is configured to trust.
- **W3C DID Core**, agent and authority identifiers are `did:opena2a` DIDs.
- **AI Agent Threat Matrix**, AAP is a control against the credential-harvest and exfiltration
  attack classes (Section 12).

---

## Status of This Document

This is a working draft. OpenA2A authors AAP in the open and holds the pen until it is contributed
to the IETF as an Internet-Draft. The normative core (Sections 3–6, 9) is written to be stable; the
extensible edge (Sections 7–8, 10) is expected to evolve. Where this document and the OpenA2A
reference implementation in Secretless AI disagree, the disagreement is a bug in one of them and
MUST be reconciled, not silently resolved in either direction.

---

## 1. Terminology

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT",
"RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as described in
BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in all capitals.

- **Agent**, an autonomous software actor, typically driven by a language model, that takes
  actions on behalf of a principal. The agent's *reasoning context* is the set of tokens visible to
  its model, including everything an upstream model provider receives.
- **ATX (Agent Trust eXtension)**, the signed, portable credential defined by ATP that states what
  an agent *is*: its identity, issuer and issuer chain, trust level, scan summary, and capabilities
  expressed as trust classes. ATX is the *subject claim* in AAP. (ATX is the current name for the
  credential formerly called ATC; implementations may still reference the legacy `atc` name.)
- **Trust class**, a capability expressed in abstract trust terms, e.g. `db:read`, `acme.com/orders:read`.
  A trust class names *what an agent is trusted to do in the abstract*. It MUST NOT name a backend,
  a host, a path, a role, or a vendor.
- **Grant reference**, the abstract identifier an agent emits instead of a secret, of the form
  `grant://name` (Section 4). It names a logical resource the agent was granted. It MUST NOT encode
  a backend address, a credential, or a CPI mode.
- **Broker**, the AAP enforcement point. A local, operator-controlled process that verifies an
  ATX, evaluates resource policy, resolves a grant reference through a credential provider, performs
  the requested operation, and returns only the result.
- **Broker policy**, the local, operator-owned, deployment-specific ruleset that maps a trust
  class to a concrete resource and CPI mode (the *resource grant*). It is never part of the ATX.
- **Credential Provider Interface (CPI)**, the interface a backend implements to plug into the
  broker (Section 5). A provider declares which modes it supports. Providers are configuration,
  never protocol.
- **CPI mode**, one of Retrieve, Assume, Exchange (Section 5).
- **Broker assertion**, a short-lived token the broker mints from verified ATX claims, signed with
  the broker's own signing key, used as the subject token in Assume and Exchange modes.
- **ATP Trust Program**, the governance and conformance program under which participants operate
  conformant **Root Authorities** and cross-trust. A sovereign or hyperscaler operates a conformant
  Root Authority; it does not "join" OpenA2A.

---

## 2. Design Principles

Every choice in AAP answers to one test: **does adopting it require any vendor, cloud, or government
to give up their own root, their own identity system, or their own trust authority?** If yes, it is
wrong. This is why DNS, TLS, OAuth, and OIDC became universal and proprietary trust centers did not.
OpenA2A owns the protocol and the vocabulary; it owns no one's trust.

A direct, settled consequence: the topology is a **trust program, not a single root**. OpenA2A
defines AAP, operates the default community Root Authority, and publishes conformance and peering
rules. Everyone else operates conformant Root Authorities and cross-trusts (Section 7).

The following principles are normative and are referenced by number throughout:

1. **Versioned and negotiated**, every protocol message, policy grammar, claim schema, and
   signature carries a version; two parties negotiate the highest version they share (Section 8.1).
2. **Cryptographically agile**, the signature suite is a named, swappable field, never a hardcoded
   assumption (Section 8.2).
3. **Extensible claims with safe ignore**, each claim is marked mandatory-to-understand or
   optional-to-ignore; unknown optional claims are ignored safely (Section 8.3).
4. **Abstract identifiers**, no vendor or product name appears in any protocol structure, ever.
   The wire carries a CPI mode and a grant reference; vendors are configuration (Section 8.4).
5. **The trust layer never embeds the resource layer**, the decision/enforcement split is a
   permanent invariant (Section 3).
6. **Pluggable transport and discovery**, how a broker fetches keys, revocation, or an ATX is a
   binding, not the trust core (Section 8.5).

---

## 3. Architecture: The Decision / Enforcement Split

This is the structural heart of AAP. The policy *decision* and the policy *enforcement* are kept
separate and MUST NOT merge.

### 3.1 The subject claim (ATX)

The ATX states, in abstract trust terms, what an agent **is**: its identity, its issuer and issuer
chain, its trust level, its scan summary, and its capabilities **as trust classes** such as
`db:read`, never as resource bindings. The ATX is signed, portable, and travels with the agent. It
is defined by ATP/ATX; AAP does not redefine it. A capability in an ATX MUST NOT name a backend, a
path, or a role.

### 3.2 The resource grant (broker policy)

The broker policy states what a given **resource** gives to an agent that holds a given capability.
It is local, operator-owned, and deployment-specific. It is the only place a trust class is mapped
to a concrete resource and CPI mode. The broker policy is never part of, and never travels with, the
ATX.

### 3.3 The broker as enforcement point

The broker is the enforcement point that **intersects** the subject claim and the resource grant and
resolves a grant reference to a concrete action. This split is what lets the resource world, clouds,
SaaS, databases, payment rails, evolve independently of the credential.

### 3.4 Trust is not authorization

> **Normative warning.** Trust is **not** authorization, and trust is **not** transitive. A valid,
> highly-trusted ATX is a statement about an agent's identity and posture; it is **not** permission
> to touch any specific resource. "Easy to establish verifiable trust" MUST NOT quietly become "any
> federated agent can read your database." Authorization exists only where a local broker policy
> explicitly grants it. A broker MUST default-deny: absent a matching policy clause, every grant
> resolution fails.

---

## 4. Grant References and Context Hygiene

### 4.1 The core invariant

An agent's reasoning context, and therefore anything that reaches a language-model provider, MAY
contain **only** a grant reference. It MUST NOT contain:

- a secret value;
- a temporary or scoped credential of any kind;
- a backend address, hostname, connection string, or path;
- a vendor or product name;
- any signal from which the resolving CPI mode (Retrieve vs Assume vs Exchange) can be inferred.

The agent emits `grant://name`; the broker does everything else. This is the invariant the entire
protocol exists to defend, and it is the property the conformance test in the reference
implementation verifies directly.

### 4.2 Syntax

```
grant-reference = "grant://" grant-name
grant-name      = 1*( unreserved )   ; per RFC 3986 unreserved
```

A grant reference is an opaque logical name. It is deliberately *less* expressive than schemes that
embed a backend and path (for example a `secret://backend/path` reference): embedding a backend
identifier would violate Principle 4 and leak resolution topology into the agent context. A grant
name carries no structure a model could use to learn what stands behind it.

Example: `grant://orders-db` names the logical "orders database" grant. Whether it resolves through
a secret store (Retrieve), a cloud STS role (Assume), or an OAuth token exchange (Exchange) is known
only to the broker.

### 4.3 Binding to a request

A grant reference is presented to the broker together with the agent's ATX (Section 6). The grant
reference travels on the broker-facing channel only. It MUST NOT be logged into, echoed into, or
returned to the agent context alongside any resolved material.

---

## 5. The Credential Provider Interface (CPI)

A backend plugs into the broker by implementing the CPI and declaring which modes it supports. The
three modes correspond to the only three things a credential authority can do. The set is
extensible by the versioning rule (Section 8.1) should the world invent a fourth.

### 5.1 Mode: Retrieve

The provider **holds a secret and returns its value.** The broker either proxies the downstream
operation itself so the value never leaves the broker, or injects the value into an ephemeral worker
(Section 6.5). Secret stores, OS keychains, and password/vault platforms are Retrieve providers.
*Dynamic secrets* (short-lived secrets minted on demand) fold in here with an ephemeral flag, they
are not a new mode.

> Scope note: most Retrieve work is roadmapped in the Secretless reference implementation
> (features 170–199). AAP defines the mode; implementations SHOULD reuse that work rather than
> rebuild it.

### 5.2 Mode: Assume

The provider **takes an identity proof and returns short-lived, role-scoped credentials.** There is
no standing secret. Cloud STS-style role assumption is Assume. The identity proof is the broker
assertion (Section 11).

### 5.3 Mode: Exchange

The provider **is an OAuth-style authorization server, and the broker performs a token exchange**
(RFC 8693) to obtain a scoped bearer token for a downstream API. There is no standing secret.
Enterprise IdPs are Exchange providers. This is the mode implemented in the v1 reference
implementation (Section 14).

### 5.4 The security property to lead with

In **Retrieve**, the broker must hold a root credential to every backend it talks to, so its own
secret surface grows with each backend. In **Assume** and **Exchange** the broker holds nothing but
**one rotating signing key**. The no-standing-secret modes shrink the broker's own attack surface to
a single key. Deployments SHOULD prefer Assume and Exchange wherever the backend supports them.

### 5.5 Interface shape (non-normative)

A CPI provider exposes, at minimum: the set of modes it supports; a `resolve` operation that takes a
verified-ATX-derived context plus a resource binding and returns either a proxied result or a
scoped, short-lived credential confined to an ephemeral worker; and a declaration of the scope it
will request downstream. The provider never sees the agent's reasoning context and never receives
the grant reference in a form it can echo back to the agent.

---

## 6. Resolution Flow

A broker MUST perform the following steps, in order, for every grant resolution. Any failure
produces a typed, opaque denial (Section 6.6).

1. **Receive** the request on the broker-facing channel: the presented ATX plus a grant reference,
   plus the presentation proof the binding requires (Section 6.8).
2. **Verify the ATX locally**, reusing the ATP/ATX verification path: signature(s), suite, validity
   window (issuedAt/expiresAt within the family clock-skew bound of ATP Section 10.2), and the
   cached, federated CRL, under the freshness bound of Section 6.12 for the grant's tier.
   Revoking an agent's ATX MUST remove its access within the existing CRL propagation window;
   Section 6.13 states what that covers once a resolution has passed this step.
   Agent revocation rides on the ATX and the federated CRL; grant revocation is the local list
   of step 5.
3. **Bind the presentation** (Section 6.8): prove that the presenter is the agent the ATX names,
   through the proof format of the binding in use. A presentation that fails to bind MUST be
   denied before any policy is evaluated. Where a CGT or DA is being presented rather than an ATX,
   the proof is verified against the token's `cnf` key (AAP-SPEC §4.6).
4. **Negotiate version** (Section 8.1) if not already established for the channel, including
   whether the counterparty understands `authorization_details` and `aap_crit`.
5. **Check the grant revocation list** (Section 6.9): a listed `jti`, a listed subject, or a
   delegator `jti` anywhere in the chain MUST produce the opaque denial of Section 6.6.
6. **Evaluate policy**: match the grant reference and the verified ATX's trust class against local
   broker policy, selecting a concrete CPI provider, mode, and downstream scope, and compile the
   effective grant into `authorization_details` (Section 7.3). Default-deny.
7. **Resolve** through the selected CPI provider:
   - **Retrieve**, proxy the operation in the broker, or inject the value into an ephemeral worker.
   - **Assume**, mint a broker assertion from ATX claims; obtain short-lived role-scoped credentials.
   - **Exchange**, mint a broker assertion; perform the RFC 8693 token exchange; obtain a scoped
     downstream token.
8. **Act** inside an ephemeral worker (Section 6.5) using the scoped credential, apply the data
   clearance rules of Section 6.10 to the result and to any egress, and return **only the result**
   of the operation to the agent.
9. **Audit** the verification, binding, decision, resolution, and result (success or denial)
   through the signed audit path (Section 6.7).

### 6.5 The ephemeral worker

Where a credential value or scoped token must exist to perform the operation, it MUST be confined to
an ephemeral worker that is isolated from the agent process and its memory. The temporary token MAY
exist briefly in that worker. It MUST NOT enter the agent process or the agent context. Only the
result of the operation returns to the agent.

### 6.6 Denials

A denial MUST be a typed error that reveals nothing sensitive about policy internals or backend
topology, no backend name, host, scope, provider, or reason that could be used to map the
deployment. The same opaque denial is returned whether the grant is unknown, the policy denies, the
ATX is untrusted, or the provider fails. Diagnostic detail goes to the audit log, not to the agent.

### 6.7 Audit

Every verification, decision, resolution, and denial MUST be written to a signed audit log. The
audit record MUST NOT contain any credential value or downstream token. Implementations SHOULD reuse
the existing signed-audit path of OpenA2A AIM (Agent Identity Management) rather than build a new
one.

### 6.8 Presentation binding

Presenting an ATX proves what was attested about a build, not that the presenter is that agent.
Before 0.4 the resolution flow verified the ATX and nothing about the presenter, so any party that
had seen an ATX (and the A2A agent card publishes it) could present it. From 0.4 a broker MUST bind
every presentation to the presenter before policy evaluation (step 3). The proof format is defined
per binding:

| Binding | Proof of presenter identity | What the broker checks |
|---|---|---|
| Local unix socket | **OS peer credentials** of the connecting process (`SO_PEERCRED` on Linux, `LOCAL_PEERCRED` or `getpeereid` on BSD derived systems). Mandatory: a broker MUST NOT accept a local socket presentation without them. | The peer uid and gid MUST match the process identity the operator registered for that agent DID in broker configuration; the pid MAY be checked where the deployment registers it. No key is involved; the operating system is the proof. |
| HTTP | An **RFC 9421 HTTP Message Signature** over the request, covering at least `@method`, `@target-uri`, `content-digest`, a `created` parameter inside the clock skew bound, and a `nonce` parameter the broker has not seen within the skew bound. The grant reference is covered through `content-digest` when it is in the body, or as a named covered header otherwise. | The signature verifies under the verification key below; `keyid` names that key; `created` is fresh; `nonce` is unseen. When the ATX presentation object is published, an HTTP presentation satisfying its RFC 9421 profile satisfies this row; this list is the broker's minimum. |
| A2A and MCP | A **signed challenge**: the broker issues a fresh random challenge (at least 16 bytes) bound to the channel; the presenter returns the challenge signed under its key. | The signature verifies under the verification key below; the challenge is the one issued on this channel and has not been answered before. |

The **verification key** for a network binding is the ATX subject key where the ATX carries one (a
later revision of ATX; the current ATX 1.1 format carries no subject key), otherwise the key
registered for the agent DID under AIP. A broker that can obtain neither MUST NOT accept a network
presentation. The bound key is the key the minted CGT or DA carries in `cnf` (AAP-SPEC §4.6); on the
local socket binding `cnf` MAY be omitted because the agent never holds the token.

A presentation that fails to bind produces the opaque denial of Section 6.6 and an audit record
naming the binding and the failure. The 0.3 flow had no binding step.

> **Implementation status (non-normative).** Sections 6.8 to 6.10 do not record which implementations
> provide the steps they define. For the reference implementation that record is Section 14 and its
> own repository.

### 6.9 Grant revocation list

A broker MUST maintain a local grant revocation list as defined in AAP-SPEC §7.3: entries keyed by
`jti` (one CGT or DA) and by `sub` (every grant minted for an agent DID by this broker, current and
future). A listed delegator `jti` revokes every DA delegated from it, transitively (cascade through
the `act` chain). The list MUST be consulted at every resolution (step 5), after the ATX and CRL
checks and before policy evaluation. The list is operator local: it is never fetched from a hosted
service and never leaves the operator, which is what keeps grant revocation inside Zero Failures
(Section 11). A listed token produces the opaque denial of Section 6.6; the reason goes to the audit
log.

An operator adds an entry when a grant is believed compromised, a delegation has leaked, or a policy
change makes an outstanding grant wrong; the ATX CRL stays the mechanism for revoking the agent
itself. The 0.3 text bound revocation "entirely" to the CRL; the implementation status note of
Section 6.8 says where support for this list is recorded.

### 6.10 Data clearance rules

Where the effective grant carries a `data` entry with a `labelCeiling`, or any entry with an
`egressCeiling` (AAP-SPEC §4.4.1), the broker is the enforcement point for data sensitivity. The
label terms (label, label set, ceiling, session label, egress ceiling) are defined in AAP-SPEC
§4.4.2. Three rules are normative:

**Rule 1, no read above ceiling.** A field whose label set is not a subset of the entry's
`labelCeiling` MUST NOT be returned to the agent. The broker applies **projection** (the field is
removed from the result) or **masking** (the field is replaced by a fixed mask value that carries
none of the original bytes) inside the broker, before the result crosses into the agent context
(Section 4.1). `fieldsAllowed` and `fieldsDenied` are applied the same way, and a field that is
both above ceiling and denied is simply absent. A result MUST NOT reach the agent and then be
redacted: the ephemeral worker (Section 6.5) returns the projected result only.

**Rule 2, session high water mark.** The broker MUST maintain, per session, the union of the label
sets of every field it has admitted into the agent context: the **session label**. It only grows
within a session. The broker MUST write it to the Agent Security Context (ASC) on every change and
MUST expose it as the `session_label` claim of any L3 BAC issued for the subject (AAP-SPEC §6.4).
The session is the agent's context at this broker (AAP-SPEC §4.4.2): the session label is keyed by
`sub` in ASC, carries across every CGT and DA minted for that `sub`, and is reset only by a
deployment defined context reset recorded in ASC. A deployment that issues data grants MUST define
that reset. A CGT lifetime is the minimum session, not its bound.

**Rule 3, no write down.** Data MUST NOT leave the session through an entry whose `egressCeiling`
does not contain the session label as a subset. Every entry that can carry data out (`mcp_tool`,
`peer_agent`, `model`, `network`, and `data` with a write action) is checked against the session
label at the moment of egress, per entry, and the default ceiling is the empty set: **deny by
default**. A denied egress produces the opaque denial of Section 6.6. A broker MAY expose an
**escalation hook**: a deployment defined callback that receives the denied egress (entry, session
label, ceiling) and MAY return an approval from a mechanism the deployment operates. The hook is
optional, this profile assumes no approval mechanism exists, and in the absence of a hook, or when
the hook does not return an approval, the egress stays denied. An approval MUST be recorded in the
audit log with the approving principal.

The three rules together give the confinement of Section 4 a general form: credential confinement
is the case where the label is "secret" and the ceiling of every entry is empty.

### 6.11 Unlabeled field policy

A field that carries no label is outside the rules of Section 6.10 unless the deployment says
otherwise. How unlabeled fields are treated is a **deployment setting** with this default, so
existing deployments keep working:

- **No label manifest configured** for the location: unlabeled fields are **allowed** (returned
  and eligible for egress; they add nothing to the session label).
- **A label manifest configured** for the location: unlabeled fields are **denied** (projected
  out under Rule 1), because a manifest that omits a field is a labeling gap, not a clearance.

A deployment MAY set the policy to deny in both cases. The setting MUST be recorded in the audit
log of every resolution it affects. The manifest format is the label registry's, out of scope for
this profile.

### 6.12 CRL freshness by tier

The ATX verification path allows a request to proceed on a cached CRL that is stale by up to a
bounded interval (the stale CRL allowance of the ATX specification, `core.md` §1.3 step 6 and §13
"Revocation staleness"; its value is defined there and not restated here). That allowance is fail
open for every decision. From 0.4 the broker MUST apply a
**CRL freshness policy hook by tier** (AAP-SPEC §4.3):

| Grant tier | CRL freshness requirement |
|---|---|
| STANDARD | The ATX default allowance applies. |
| PRIVILEGED | The cached CRL MUST be no older than a configured bound, which MUST NOT exceed the ATX default allowance; a CRL older than the bound fails **closed** (opaque denial). |
| SUPER_PRIVILEGED | As PRIVILEGED, with a separately configured bound that MUST NOT exceed the PRIVILEGED bound; a broker SHOULD refresh the CRL synchronously before resolving. |

The bounds are deployment settings; this profile fixes only the ordering (SUPER_PRIVILEGED at most
as old as PRIVILEGED, at most as old as the default) and the fail closed behavior.

### 6.13 Revocation after resolution

The checks of steps 2 and 5 run before the downstream credential exists, and a revocation can
become visible to the broker after they pass. A revocation applies to every downstream operation
the broker has not issued when the revocation becomes visible to it, including the operations of a
resolution that has already passed step 5.

Before each downstream operation of step 8, the broker MUST repeat, for the grant being exercised,
the following checks, whose outcome can change after a resolution has passed them: from step 2, the
validity window of the ATX and the cached CRL, under the freshness bound of Section 6.12; from step
5, the grant revocation list, with the cascade of Section 6.9; and the expiry of the grant itself
(its `exp`, within the clock-skew bound of step 2). A DA expires no later than its delegator's
grant (AAP-SPEC §5.3), so the expiry of the grant itself covers every grant in its `act` chain.
The list is closed: this section requires no other check to be repeated. The signature(s) and
suite verified at step 2 do not change and need not be repeated. The proof of step 3 belongs to
one presentation: the `created` and `nonce` parameters of the HTTP binding and the challenge of
the A2A and MCP bindings (Section 6.8) are checked once, since a nonce or a challenge the broker
has accepted is no longer unseen, and checking it again would fail every operation after the
first. Policy (step 6) is not evaluated again: a policy change that makes an outstanding grant
wrong reaches it through the grant revocation list (Section 6.9). The repeated checks read local
state and the clock, so repeating them adds no network dependency. If any repeated check fails
(the agent's ATX is on the CRL, the cached CRL is older than the Section 6.12 bound for the
grant's tier, the grant is revoked, or the ATX or the grant has expired), the broker MUST NOT
issue the operation, MUST end the ephemeral worker, where one exists, and discard the downstream
credential, and MUST return the opaque denial of Section 6.6, with the reason in the audit log.
An approval returned by the escalation hook of Section 6.10, a place in a queue, and a deferred
start do not carry authorization across a revocation or an expiry: the repeated checks apply when
the operation resumes.

Because the expiry of the grant is among the repeated checks, a downstream credential is not used
for an operation issued after the grant it was obtained under has expired, whatever lifetime the
downstream issuer gave it. Where the downstream issuer supports token revocation (RFC 7009), a
broker SHOULD revoke an outstanding downstream credential when the grant it was obtained under is
revoked. An operator SHOULD configure the downstream issuer so that the credentials it issues to
the broker live no longer than the TTL of the grant tier (AAP-SPEC §4.3).

Outside the revocation and expiry guarantees of AAP: a downstream operation already issued when
the revocation becomes visible to the broker or when the grant expires, and the validity, at a
downstream authorization server or resource server, of a credential the broker cannot revoke. The
grant revocation list never leaves the operator (Section 6.9), so no downstream sees it.

---

## 7. Federation-Aware Policy Grammar

The v1 reference implementation is single-org, but the policy grammar is defined so federation lights
up later **with no grammar change.** A policy clause MUST be able to match not only a local agent
identity but also the federation attributes of the presented ATX: the **issuer**, the **issuer
chain**, the **trust level**, the **scan summary**, and a **jurisdiction** claim (Section 9).

### 7.1 Canonical federation clause

The grammar MUST be able to express the following clause, even though a single-org v1 broker need
not evaluate the issuer-chain and jurisdiction predicates (a clause carrying a predicate the broker
does not evaluate is refused at load; see below):

> *Any agent whose issuer chain includes a node in my trusted-partners set, at OASB level L2 or
> higher, holding capability `acme.com/orders:read`, is granted the named resource `grant://orders-db`,
> scoped to read-only, for a short fixed window.*

Expressed in the (non-normative) policy grammar:

```yaml
- grant: grant://orders-db
  match:
    issuerChainIncludes: { partnersSet: trusted-partners }   # federation attribute
    oasbLevel: ">=L2"                                         # from ATX scanSummary
    trustClass: acme.com/orders:read                          # ATX capability
    jurisdiction: { in: [us, eu] }                            # Section 9 (refused at load by a broker that does not evaluate it)
  resolve:
    mode: exchange
    provider: orders-idp           # configuration; never on the wire (reference loader: providerId)
    scope: orders.read
    audience: https://api.orders.internal
    ttl: 300s                      # reference loader: ttlSeconds: 300
```

A v1 broker MUST parse the full clause (including `issuerChainIncludes` and `jurisdiction`). A
broker MUST NOT treat a predicate as satisfied without evaluating it, and a predicate over a claim
the presented ATX does not carry is not satisfied. A broker that does not evaluate a predicate
present in a clause MUST refuse to load that clause, naming the predicate in the load error; a
clause is enforced whole or not loaded. `trustClass`, `oasbLevel`, `mode`, `scope` and `ttl` are
evaluated at every conformance level; `issuerChainIncludes` and `jurisdiction` are required to be
evaluated only at Level 3 (Section 13), so a broker below Level 3 that does not evaluate them
refuses a clause carrying either, and a broker that evaluates one of them below Level 3 says so
where its implementation status is recorded (Section 14 for the reference implementation). A load
error is an operator-facing message, not a denial of Section 6.6.

> **Reference spelling (non-normative).** At commit `660af0d` the policy loader of the reference
> implementation accepts `mode`, `providerId`, `scope`, `audience` and `ttlSeconds` in a `resolve`
> clause and refuses any other key. For the `provider` of this grammar it takes `providerId`, and
> for the duration-valued `ttl` it takes `ttlSeconds` with a number of seconds (`ttlSeconds: 300`
> for `ttl: 300s`). The keys a given release accepts are the ones `src/broker/grant-policy.ts`
> reads in the repository of the reference implementation.

### 7.2 The Trust Program and Root Authorities

Participants operate **Root Authorities** under the ATP Trust Program. A sovereign or hyperscaler
operates a conformant Root Authority and cross-trusts peers via the ATP federation model (issuer
chains, trust lists, cross-border cosigning). AAP adds no new federation transport: it consumes the
issuer-chain and trust-level attributes that ATX already carries. v2 lights up cross-broker
verification on the **same broker assertion** a broker already mints for its own agents (Section 11);
v3 adds sovereign Root Authorities and jurisdiction *enforcement*. Both are governance and peering
plumbing, not a credential redesign.

### 7.3 Governance policies compile to grants

Two authorization models existed side by side: governance policies (the AIP-SPEC §7.2 Policy
Actions `allow`, `deny`, `require_approval`, `rate_limit`, `audit`, `notify`, and the machine
readable governance block of the agent governance standard) enforced by an identity provider, and grants
that the broker enforces. From 0.4 there is one enforcement semantics. A policy is the operator's
input; the broker **compiles** it into the `authorization_details` of the grant it mints, under this
rule:

| Policy action | Compiles to |
|---|---|
| `allow` | An entry of the matching type (Section 4.4.1 of AAP-SPEC), narrowed to what the clause allows. |
| `deny` | No entry (default deny), or a `fieldsDenied` member or a removed destination inside an otherwise allowed entry. |
| `require_approval` | The matching entry with `requiresApproval: true` (AAP-SPEC §4.4.1); the broker admits such an entry only through the escalation hook of Section 6.10 and denies it where no hook exists. |
| `rate_limit` | A `budget` entry (`rate`, `maxUses`, `concurrency`). |
| `audit` | Not compiled: it sets the broker's audit detail for the resolution, a deployment setting recorded in the audit log (Section 6.7 already records every resolution). |
| `notify` | Not compiled: notification is an identity provider side effect, not a constraint on the grant. |

**The grant, not the policy, is what the broker enforces.** A policy that cannot be expressed as
`authorization_details` is outside what the broker enforces and MUST NOT be described as enforced. The
compile step happens at policy evaluation (Section 6, step 6), and the compiled grant is what the
audit record carries.

> **Implementation status (non-normative).** This section does not record which implementations
> perform the compile step. For the reference implementation that record is Section 14 and its own
> repository.

---

## 8. Future-Proofing (Normative)

These are requirements, built into the protocol structure from the first version.

### 8.1 Versioning and negotiation

Every AAP protocol message and the policy grammar carry an explicit version; claim schemas and
signatures are versioned through the rules below (a claim schema is itself versioned, and v1 tokens
carry the version member only per the token rule in this section). Two parties negotiate the
**highest version they both support**.

- A broker advertises a set of supported AAP versions in its discovery document (Section 8.5).
- A client selects the highest version in the intersection and stamps it on the request.
- If the intersection is empty, the broker returns a typed `version-unsupported` denial naming the
  set it supports (this is the one denial that MAY reveal supported versions, because versions are
  not sensitive topology).
- ATX already carries a version field; AAP follows that lead and additionally defines the *active
  negotiation handshake* that ATP/ATX/AIP leave implicit.
- For AAP **tokens**, the version is carried by the claim schema: the `aap_ver` claim
  (AAP-SPEC §9.6), OPTIONAL in v1 and REQUIRED from the first federated version (Level 3),
  where a peer broker must select a claim schema without a shared negotiation channel.
  Protocol messages carry the negotiated version explicitly.

### 8.2 Cryptographic agility

The signature suite is a **named, swappable field** — the JOSE `alg` of each signature's protected
header (AAP-SPEC §9) — never a hardcoded assumption. The v1 suite registry (AAP-SPEC §9.5) contains
two active suites, `EdDSA` (Ed25519) and `ML-DSA-65` (FIPS 204; JOSE registration RFC 9964). The
post-quantum profile is **hybrid Ed25519 + ML-DSA-65** via the multi-signature form
(AAP-SPEC §9.4), matching ATX's per-signature `algorithm` model — the RECOMMENDED form wherever
both ends implement AAP, and minted by the reference broker alongside the compact forms: a
credential carrying an ML-DSA-65 signature requires at least one ML-DSA-65 signature **and** at
least one Ed25519 signature to verify. Adding or retiring a suite is a suite-identifier change and a negotiation (Section 8.1),
never a new credential format. A verifier MUST reject a credential whose declared suite it does not
support rather than silently downgrade.

### 8.3 Extensible claims with safe ignore

Each claim is marked **mandatory-to-understand** or **optional-to-ignore**. A verifier that
encounters an unknown *optional* claim MUST ignore it safely and still accept the credential. A
verifier that encounters an unknown *mandatory-to-understand* claim MUST reject. This lets new claim
types, attributes, jurisdictions, and vendor-specific fields be added indefinitely without
invalidating agents already in the field. In an AAP token the marking is carried by the `aap_crit`
claim (AAP-SPEC §4.5): a claim named there is mandatory-to-understand, every other claim is
optional-to-ignore. `authorization_details` and `cnf` are always named when present. The deprecated
`fga_constraints` claim stays optional-to-ignore.

### 8.4 Abstract identifiers

No vendor or product name appears in any protocol structure, ever. The wire carries a CPI **mode**
and a **grant reference**. Backend identity, provider selection, hostnames, and scopes live only in
broker configuration. A reference implementation that leaks a vendor name (for example "Okta") into
the broker core rather than confining it to a thin provider adapter has a **bug against Principle 4**.

### 8.5 Pluggable transport and discovery

How a broker finds a peer's keys, fetches a CRL, or receives an ATX, over an HTTP header, an A2A
agent card, or an MCP manifest, is a **binding**, not the trust core. AAP defines the bindings
separately from the core so new transports get new bindings while the core is untouched. The
initial bindings are:

- **HTTP**, ATX presented in an `Agent-Trust-Credential` header
  (the ATX specification, `core.md` §1.2 and §3.2).
- **A2A agent card**, ATX carried in the `atx` field of the agent card at
  `/.well-known/agent.json` (the ATX specification, `core.md` §3.2). The `atp` object of the
  same card (ATP Section 3.4) carries the agent's DID and trust proof, not the ATX.
- **MCP manifest**, ATX referenced from the server manifest.

A broker publishes a discovery document (supported AAP versions, supported suites, the set of
`authorization_details` entry types it understands, with the semantics of RFC 9396 §10
`authorization_details_types_supported`, the presentation bindings it accepts, and static public
key material for its broker-assertion signing key) at `/.well-known/aap` on the **operator's own
origin** (Section 8.5.1). The member that carries the entry type set is named by the discovery
document's own schema, `schemas/discovery-v1.schema.json`: it is `authorizationDetailsTypes`. A
producer MUST NOT emit `authorization_details` toward a counterparty whose discovery
document does not advertise every entry type the token carries (AAP-SPEC §4.4, producer rule). OpenA2A is never in
the hot path of a resolution.

#### 8.5.1 The discovery document

An operator serves the discovery document, a JSON object (RFC 8259), at the path
`/.well-known/aap` (RFC 8615) of its own origin: for the origin `https://bank.example` the
document is `https://bank.example/.well-known/aap`. The document's schema is
`schemas/discovery-v1.schema.json`, which names these members:

| Member | Present | Value |
|---|---|---|
| `aapVersions` | when the operator runs a broker | the AAP protocol versions the broker supports (Section 8.1), as integers; v1 is `1` |
| `signatureSuites` | when the operator runs a broker | the JOSE `alg` of each suite the broker supports, from the registry of AAP-SPEC §9.5 |
| `authorizationDetailsTypes` | when the operator runs a broker | the `authorization_details` entry types the broker understands, as the registry URIs of AAP-SPEC §4.4.1; an empty array when it understands none |
| `presentationBindings` | when the operator runs a broker | the bindings of Section 8.5 the broker accepts: `http`, `a2a-agent-card`, `mcp-manifest` |
| `jwks` | when the operator runs a broker | a JWK Set (RFC 7517) with the public key of the broker-assertion signing key, under the `kid` a broker assertion names (AAP-SPEC §9.2); a key that carries a private member is invalid |
| `acceptedIssuers` | optional | the DIDs of the credential issuers whose credentials the operator, as relying party, accepts; DIDs only, never a web address or a name |
| `delegationPath` | optional | the path on the operator's origin where an agent obtains delegated authority from the operator, in place of acting in a customer's signed-in session (Section 8.5.2) |
| `browserSession` | optional | the browser session member (Section 8.5.2) |

The five broker members are present together or not at all: an operator that runs a broker
publishes all five, and an operator that runs none publishes none of them. A document that holds
only `browserSession` is valid. `acceptedIssuers` and `delegationPath` sit at the top level of the
document because a counterparty of the broker and a browser-side consumer both read them. A reader
ignores a member it does not know, as a verifier ignores an unknown optional claim (Section 8.3),
and a value it does not know in `signatureSuites` or `presentationBindings`. No member carries
text for a reader to display. This example, the schema's first, is the document of an operator
that runs a broker and publishes the browser session member; its paths are illustrative, and its
key is `broker-key-1` of `examples/tokens/test-keys.json`, the key that signs the compact EdDSA
CGT and DA fixtures there:

```json
{
  "aapVersions": [1],
  "signatureSuites": ["EdDSA"],
  "authorizationDetailsTypes": [
    "https://specs.opena2a.org/aap/types/data",
    "https://specs.opena2a.org/aap/types/budget"
  ],
  "presentationBindings": ["http"],
  "jwks": {
    "keys": [
      {
        "kty": "OKP",
        "crv": "Ed25519",
        "x": "ebVWLo_mVPlAeLES6KmLp5AfhTrmlb7X4OORC60ElmQ",
        "kid": "broker-key-1",
        "use": "sig",
        "alg": "EdDSA"
      }
    ]
  },
  "acceptedIssuers": ["did:opena2a:authority:opena2a.org"],
  "delegationPath": "/agents/delegate",
  "browserSession": {
    "profile": "1",
    "protectedRequests": [
      { "method": "POST", "pathPrefix": "/api/session", "category": "sign-in" },
      { "method": "POST", "pathPrefix": "/api/transfers", "category": "payment" },
      { "method": "PUT", "pathPrefix": "/api/payees/", "category": "payee" },
      { "method": "PATCH", "pathPrefix": "/api/profile/contact", "category": "contact" },
      { "method": "DELETE", "pathPrefix": "/api/security/devices/", "category": "security-setting" }
    ]
  }
}
```

#### 8.5.2 The browser session member

The `browserSession` member lets an operator, such as a bank, name the requests to its origin that
a browser-side consumer holds when an agent makes them in a customer's signed-in session. A
*consumer* is a component of the customer's browser, such as an extension, that sees the requests
an agent makes in that session and can hold them. To *hold* a request is to keep it from being
sent on the agent's action alone: the consumer sends it only after the customer confirms it in the
consumer's own interface, and otherwise cancels it. How a consumer tells an agent's request from
the customer's own, and how it asks the customer, are outside this profile.

The member holds `profile`, the string `"1"` for this profile, and `protectedRequests`, 1 to 64
entries of three members each:

- `method`: `POST`, `PUT`, `PATCH` or `DELETE`;
- `pathPrefix`: a literal path that starts with `/`, at most 255 characters, holding none of `*`,
  `^`, `|`, `?`, `#` and `\`, and no space or control character;
- `category`: `sign-in`, `payment`, `payee`, `contact` or `security-setting`, the kind of request
  the entry holds.

No member of the entry is free text. A `profile` other than `"1"` fails validation, so a consumer
that knows only this version reads a later one as a member that fails validation (rule 6).

A consumer that reads the member follows these rules:

1. **The member only restricts.** A consumer holds each request an entry matches, in addition to
   any request its own configuration holds. It MUST NOT hold fewer requests, or let a held request
   go, because of the member or of any other member of the document.
2. **The scope is the exact origin.** An entry applies only to requests to the origin (scheme,
   host and port, RFC 6454) that served the document. It never applies to a subdomain of that
   host, to the same host under another scheme or port, or to another origin. An operator whose
   requests go to more than one origin publishes a document on each.
3. **Matching.** A request matches an entry when its method is the entry's `method` and the path
   of its URL, as the URL Standard serializes it, starts with the entry's `pathPrefix` after the
   consumer percent-encodes the prefix with the path percent-encode set of the URL Standard. The
   consumer compares ASCII letters without regard to case. It MAY hold a request that no entry
   matches.
4. **Fetch.** A consumer fetches the document with a GET request to `/.well-known/aap` on the
   origin, over HTTPS only. It follows no redirect: a 3xx response is a failed fetch. It sends no
   cookie and no other credential (the credentials mode `omit` of the Fetch Standard). It reads at
   most 65,536 bytes of the body, and a longer body is a failed fetch. It accepts only a 200
   response whose media type is `application/json`. A 404 or 410 response means that the origin
   publishes no document.
5. **The delegation path stays on the origin.** A consumer resolves `delegationPath` against the
   document's origin, with the URL parser it uses to open the result, and drops the value unless
   the result's origin equals the document's origin. It opens no value it dropped, and opening the
   delegation path never lets a held request go.
6. **A member that fails validation yields the floor.** For an origin that the consumer's own
   configuration lists, a `browserSession` member that fails validation against its subschema in
   `schemas/discovery-v1.schema.json` yields the floor of this profile: the consumer holds every
   POST, PUT, PATCH and DELETE request to that origin. A fetch that fails under rule 4, other than
   a 404 or 410 response, and a body that is not a JSON object yield the floor too. A consumer
   never applies an absent or looser policy in their place. A member of the document that the
   consumer does not read does not change how it reads `browserSession`.
7. **No text from the document.** A consumer MUST NOT show the customer text taken from the
   document. It describes a held request in its own words, from the entry's `category`.

Section 12.5 gives the security reasons for these rules.

---

## 9. Jurisdiction and Residency

ATX as currently specified carries no jurisdiction claim. AAP reserves the claim slot and the
grammar slot now so cross-country enforcement in a later version needs no redesign.

- **ATX claim slot (proposed extension):** an optional, optional-to-ignore `jurisdiction` claim
  naming the region(s) in which the agent is authorized to operate (for example ISO 3166-1 codes or
  a named region set). Marked optional-to-ignore so v1 verifiers accept ATXs that omit it.
- **Policy grammar slot:** a `jurisdiction` predicate (Section 7.1) able to constrain a grant, for
  example, "data may not be accessed by an agent operating outside the `eu` region."

A v1 broker MUST parse the `jurisdiction` predicate. A broker that does not evaluate it
MUST refuse to load a clause that carries it (Section 7.1); the predicate is never loaded and
ignored. Enforcement is a v3 concern under sovereign Root Authorities.

The claim slot is retained in 0.4 with two cross references. The ATX side is out of scope here.
The enforcement side is the **residency label family** (`residency:<region>`,
AAP-SPEC §4.4.2): a field labeled `residency:eu` is governed by the three rules of Section 6.10
exactly as a health record class is, so data that may not leave a region needs no second mechanism.
When an ATX revision carries a jurisdiction claim, a `jurisdiction` predicate compiles
(Section 7.3) to a `labelCeiling` and an `egressCeiling` over the residency family.

---

## 10. Two-Tier Conformance

AAP is **strict about a tiny core and liberal about everything else.** This is the governance answer
to universal adoption: a conservative core and a permissive edge keep the standard both universal and
coherent.

- **Mandatory core (slow-changing), policed by the conformance program:**
  - the grant-reference syntax and the context-hygiene invariant (Section 4);
  - the decision/enforcement split and default-deny (Section 3);
  - the resolution-flow ordering and the ephemeral-worker confinement (Section 6);
  - version negotiation (8.1), cryptographic agility (8.2), and safe-ignore claim handling (8.3);
  - the meaning of the base trust-class and federation attributes consumed from the ATX.
- **Extensible edge (fast-changing), out of conformance scope:** CPI provider implementations,
  policy-grammar vendor extensions, optional claims, additional transports and bindings,
  deployment-specific scopes, and the location of the discovery document (`/.well-known/aap`,
  Section 8.5.1) with its `browserSession` member (Section 8.5.2).

The conformance program polices the core and stays out of the edge.

---

## 11. The Broker as Its Own Identity Provider

For Exchange and Assume, the broker acts as its **own OIDC-style identity provider.** It mints a
short-lived **broker assertion** — the CGT/DA of the token model, in the normative token form of
AAP-SPEC §9 (a compact EdDSA JWT whose claim set is pinned by AAP-SPEC §4.2) — whose claims derive
from the verified ATX (subject, trust class, trust level, and a bounded validity window), signed
with the broker's signing key. The downstream
authorization server (Exchange) or STS (Assume) is configured **once** to trust the broker's IdP,
the same way keyless CI authentication configures a downstream to trust a federated issuer.

- The broker's IdP signing key is the existing short-lived **delegated signing key** (30-day default)
  and it **rotates**.
- The only thing the downstream must reach is **static public key material**, publishable on the
  operator's own domain.
- The **same** assertion a broker mints for its own agents is what a peer broker will verify for a
  foreign agent in v2 federation. The federation-aware grammar (Section 7) and issuer-chain matching
  exist for exactly this reason. v2 is the identical primitive applied across an org boundary.

This is consistent with **Zero Failures**: OpenA2A operates the default community Root Authority but
sits outside every resolution hot path.

---

## 12. Security Considerations

### 12.1 Threat model and taxonomy mapping

AAP is a control against the **credential-harvest** and **exfiltration** attack classes of the AI
Agent Threat Matrix (https://threats.opena2a.org). By construction, no credential value enters the
agent context, which removes the substrate those techniques operate on. AAP references the following
technique IDs (resolve the canonical titles from the live taxonomy):

- **T-3002, Environment Variable Leakage.** AAP keeps secrets out of the agent's environment;
  there is no env var for an agent or a compromised tool to read.
- **T-3003, Tool Response Credential Capture.** The broker returns only operation results, never a
  credential, so there is nothing to capture in a tool response that crosses the context.
- **T-3006, Context Window Credential Leak.** The context-hygiene invariant (Section 4) guarantees
  no credential ever entered the window, so none can leak from it.
- **T-8002, HTTP Callback (and the broader T-8xxx exfiltration class).** Even a fully compromised
  agent can exfiltrate only grant references and operation results, not reusable credentials.

A HackMyAgent check that verifies a deployment conforms to AAP SHOULD cite these IDs in `T-NNNN`
form so AAP stays inside the four-layer research architecture rather than orphaned beside it.

### 12.2 Trust is not authorization

Restating Section 3.4 as a security property: a valid ATX is necessary but not sufficient for
access. The broker's default-deny policy is the authorization boundary. Federation widens *who can
present a verifiable identity*; it MUST NOT widen *what any identity may touch*.

### 12.3 Broker key compromise

In Assume/Exchange the broker holds one signing key. Its compromise is serious but bounded: the key
rotates (30-day default), the downstream trusts only the current published public key, and revoking
the key at the downstream severs all minted assertions at once. This is a far smaller blast radius
than Retrieve's per-backend root credentials, which is why the no-standing-secret modes are
preferred (Section 5.4).

### 12.4 Denial opacity

Opaque denials (Section 6.6) prevent an adversary from mapping a deployment's backends, providers,
or policy by probing grant references. The audit log retains full diagnostic detail for operators.

### 12.5 The browser session member

The rules of Section 8.5.2 are written for a discovery document that is wrong or that an attacker
controls.

- **Restricting only.** A document can add requests that a consumer holds and can remove none, so
  an altered document can delay the requests it names and cannot release a request the consumer's
  own configuration holds.
- **The exact origin.** A page on a subdomain or on another origin cannot publish a member that
  governs the operator's requests, and the operator's member governs requests to no other origin.
- **The delegation path.** A URL parser reads a backslash as `/` and removes a tab or a line
  break, so a value that starts with `/` can still name another origin. Rule 5 compares origins
  after resolution, so it does not depend on the form of the value.
- **The fetch.** A consumer follows no redirect, so the document cannot come from another origin,
  and it sends no cookie, so the response cannot depend on the customer's session.
- **No text.** A consumer that showed text from the document would show its author's words in an
  interface the customer trusts. Its own words for each `category` keep a phishing message out of
  that interface.
- **What a prefix covers.** A server can route a path that a consumer reads as different (a
  percent-encoded unreserved character, a repeated slash, a parameter after a semicolon) to the
  handler an entry holds. An entry holds only the paths its prefix matches, so an operator lists
  the shortest prefix that covers each handler; the prefix `/` covers every path of the origin.

---

## 13. Conformance Levels

| Level | Name | Requirements |
|-------|------|--------------|
| **1** | Context Hygiene | Grant-reference syntax; the context-hygiene invariant (Section 4); decision/enforcement split with default-deny (Section 3); ATX verification + CRL before resolution (Section 6); presentation binding (Section 6.8); the grant revocation list (Section 6.9); revocation after resolution (Section 6.13); the data clearance rules where a data grant is in effect (Section 6.10); ephemeral-worker confinement; opaque denials; signed audit. At least one CPI mode implemented. |
| **2** | Agile + Negotiated | Level 1 + version negotiation (8.1) + cryptographic agility under the AAP-SPEC §9.5 suite registry (8.2) + safe-ignore claim handling (8.3) + the published discovery document (8.5). |
| **3** | Federated | Level 2 + full federation-aware policy evaluation (issuer chain, trust level, scan summary) + cross-broker verification of peer broker assertions + jurisdiction enforcement (Section 9). |

The v1 reference implementation (Section 14) targets **Level 1** with the **Exchange** mode and the
structural slots for Levels 2–3 in place.

---

## 14. Reference Implementation (Informative)

The OpenA2A reference implementation lives in Secretless AI, as a library within the existing
Secretless broker (a local daemon reachable over a Unix socket). This section describes the
implemented library surface and its in-repo conformance test, not an operator-reachable endpoint:
a daemon that does not construct the grant resolver from operator configuration returns 404 on
`POST /grant`, and [`docs/reference-implementation.md`](./docs/reference-implementation.md#status-of-the-daemon)
says, for a named release and commit, whether the daemon constructs it. The library provides:

- the `grant://` scheme;
- the CPI abstraction with all three modes declared and **Exchange** implemented;
- an ATX verification step before resolution, reusing the AIM/ATP verification + CRL path;
- an RFC 8693 Exchange provider in which the broker mints a broker assertion from ATX claims and
  exchanges it for a scoped downstream token, behind a thin provider adapter that keeps the vendor
  name out of the broker core. The conformance test drives that adapter through an injected fake
  transport; the provider has not been exercised against a live identity-provider tenant;
- an ephemeral worker that performs the downstream operation and returns only the result.

**Implementation status.** The list above is the whole of the surface this section describes. Outside
that list are: the presentation binding step of Section 6.8 (a `cnf` member in the minted claim
set); the grant revocation list of Section 6.9; the data clearance rules of Section 6.10 (reading a
data sensitivity label, and projecting or masking a result by label); the revocation after
resolution rules of Section 6.13; `authorization_details` and `aap_crit` in the minted claim set;
the signature on audit records of Section 6.7; the refusal at load of Section 7.1 (a clause that
carries a predicate the broker does not evaluate); and the policy compile step of Section 7.3.
Whether a given release of the reference implementation provides any of them is recorded in its
own repository, where each is checkable in the `src/broker` and `src/grant` directories and in the
changelog.

The developer surface is the existing AIM `@agent.perform_action` decorator: an agent references a
grant, the SDK talks to the broker daemon, the broker does the rest.

Deliverable 3 is a conformance test that proves the Section 4 invariant directly: an agent obtains
and uses a scoped downstream token through a grant reference, and at no point does any credential
value or backend identifier appear in the agent context.

---

## 15. IANA / Registry Considerations

A future Internet-Draft will request registries for: AAP protocol versions; CPI mode identifiers;
signature suite identifiers (coordinated with the ATX suite registry); and the `grant` URI scheme.
Until then, identifiers are managed in this specification. AAP-SPEC Section 10 requests the `aap`
suffix in the Well-Known URIs registry (RFC 8615) for the location of the discovery document
(Section 8.5.1).

---

## 16. References

### Normative

- **RFC 2119 / RFC 8174**, Key words for requirement levels.
- **RFC 3986**, Uniform Resource Identifier (URI): Generic Syntax.
- **RFC 6454**, The Web Origin Concept (the origin of Section 8.5.2).
- **RFC 7517**, JSON Web Key (JWK) (the `jwks` member of Section 8.5.1).
- **RFC 8259**, The JavaScript Object Notation (JSON) Data Interchange Format (the discovery
  document of Section 8.5.1).
- **RFC 8615**, Well-Known Uniform Resource Identifiers (URIs) (the location of Section 8.5.1).
- **URL Standard**, WHATWG, https://url.spec.whatwg.org/ (the path serialization and the path
  percent-encode set of Section 8.5.2).
- **Fetch Standard**, WHATWG, https://fetch.spec.whatwg.org/ (the credentials mode of
  Section 8.5.2).
- **RFC 8693**, OAuth 2.0 Token Exchange.
- **RFC 7009**, OAuth 2.0 Token Revocation (the downstream credential revocation of Section 6.13).
- **RFC 9396**, OAuth 2.0 Rich Authorization Requests (the `authorization_details` claim).
- **RFC 7800**, Proof-of-Possession Key Semantics for JSON Web Tokens (the `cnf` claim).
- **RFC 9421**, HTTP Message Signatures (the HTTP presentation proof, Section 6.8).
- **ATP**, Agent Trust Protocol specification (OpenA2A; `ATP-SPEC.md`).
- **ATX**, Agent Trust eXtension credential format (OpenA2A; see `atx-spec/core.md`).
- **AIP**, Agent Identity Protocol (OpenA2A; `AIP-SPEC.md`), §7.2 policy actions, and the registered
  agent key used as a verification key in Section 6.8.
- **FIPS 204**, Module-Lattice-Based Digital Signature Standard (ML-DSA).
- **RFC 9964**, ML-DSA for JOSE and COSE (the `ML-DSA-65` `alg` and `AKP` key type).
- **RFC 8032**, Edwards-Curve Digital Signature Algorithm (EdDSA / Ed25519).

### Informative

- **RFC 6749 / RFC 6750**, OAuth 2.0 and Bearer Token Usage.
- **OpenID Connect Core 1.0.**
- **W3C DID Core 1.0** and the `did:opena2a` method.
- **AI Agent Threat Matrix**, https://threats.opena2a.org (techniques T-3002, T-3003, T-3006, T-8002).
- **OASB**, Open Agent Security Benchmark (levels L1–L3).
- **DAAP**, OAuth Profile for Delegated AI Agent Authorization, draft-mishra-oauth-agent-grants-02
  (IETF Internet-Draft, 30 August 2026).

---

## 17. Related work (informative)

The closest work is DAAP, the OAuth Profile for Delegated AI Agent Authorization
(draft-mishra-oauth-agent-grants), which profiles OAuth 2.0 for agent client instances:
authenticated user consent, resource-bound and sender-constrained access tokens, and attenuation
through OAuth Token Exchange. Its revision -01 (March 2026) carried budget controls, a policy
engine, cascade revocation, and a credential vault; revision -02 (August 2026) moves budgets, policy
languages, and credential vaults outside its interoperable core (its abstract and section 1.1) and
retains one policy statement: an automated policy decision may deny, narrow, or require escalation
of a request (its section 2). This profile carries budgets as the `budget` entry type of
`authorization_details` (AAP-SPEC §4.4.1) and escalation as the hook of Section 6.10, both enforced
by a local broker rather than by the authorization server that issued the token. The two differ in
where enforcement sits (broker versus token holder and resource server) and in credential
confinement (Section 4), which DAAP -02 lists among the facilities it does not standardize. This
document makes no claim about whether DAAP or other agent authorization drafts define a data
sensitivity clearance.