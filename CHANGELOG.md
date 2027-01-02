## 0.3.2

No functional change. Reading a scan now costs 1 credit instead of 3, and the option says so.

## 0.3.1

No functional change. **Read Scanned Accounts** also works with the new Accounts plan, and the
option now says so.

## 0.3.0

- **Get Financials** has a new **Read Scanned Accounts** option, off by default. When on, the
  figures of a company that filed a scan are read with AI. It needs a trial, Pro or Enterprise key
  and costs 3 credits when a scan is read. Existing workflows send the same request as before.

## 0.2.3

- New keys now get 14 days or 500 calls of full access, whichever comes first, then stay free
  for light use. Keys created before 22 December 2026 keep the terms they started with.

## 0.2.1

No functional change. The tests no longer import `node:fs`/`node:path` or use `__dirname`
(they load files through Vite instead), because n8n's package scanner flags those even in test
files and ignores inline `eslint-disable` comments, which got 0.2.0 rejected.

## 0.2.0

- Credential: new **Email (14-day free trial)** access mode. The email is exchanged for a trial
  key in the background (n8n `preAuthentication`) and stored encrypted; it starts answering once
  the emailed link is clicked. Existing credentials stay on API Key mode. (vdmeu/CH-Api#153)
- Company Number field tells users (and AI agents) to use Search first when they only have a name.

## 0.1.1

No functional change. Published to verify that releases work through npm trusted
publishing (OIDC), with no npm token stored anywhere: the one used for the first
publish has been revoked and the repository secret deleted.

