# Proposal

**Plan Item:** none — sign-in settings
**Features:** `F01`, `F22`
**ADRs:** `ADR-030`

## Why

A person who sets a password in Macy sees one clear rule, and the server applies the same rule everywhere.

## What Changes

- A new password has 12 to 256 characters. There are no rules about character types.
- First-boot setup, invites for new accounts and `macy init` use the same rule.
- Studio shows the rule next to the field and explains a refusal in English and Portuguese.

## Out of Scope

- Accounts that have a password: it keeps working for sign-in and for invites.

## Capabilities

### Modified Capabilities
- `access`: length of a new password.
